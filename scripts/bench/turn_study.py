"""Fast end of turn, stage 1 (GPU): every pause inside every turn, with the text so far, real decode time and audio cues.

    .venv\\Scripts\\python.exe -X utf8 scripts\\bench\\turn_study.py collect      # then: scripts\\bench\\turn_study.py analyse (CPU)

Each clip is ONE real turn (one side saying one thing), fed at 8 kHz in 10 ms steps through the service endpointer
(configs/service.yaml, min_silence set out of reach so it never closes inside a clip) with 0.5 s of the clip's own
line noise before and 1.5 s after (as scripts/bench/endpointer_sweep.py, but at its 1st-percentile level). Every silence run inside the open utterance is a
"pause"; the last one (into the padding) is the true end of the turn, every other one is a pause INSIDE the turn.
At each pause of >= 50 ms the audio so far is decoded with STT v1 (sv1_D, fp32, CUDA-graph decoder: what the service
would do speculatively at pause onset) and post-processed; the decode time is measured (GPU, warm, one stream).
Audio cues at pause onset: energy fall (last 200 ms of speech vs the utterance's median speech level) and pitch fall
(median f0 of the last 300 ms vs the utterance, semitones; autocorrelation pitch).
Sets: train (600 clean training clips: fit), dev_conversations (auto_v2 dev_script: choose), test_new_speakers (report).
Records with text -> data/work/turns/pauses_<set>.jsonl (git-ignored); stage 2 (analyse) writes numbers only.
"""
import json
import random
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from kanglish_stt.audio import load_mono, resample, to_clean16k  # noqa: E402
from kanglish_stt.service.endpointer import Endpointer  # noqa: E402
from kanglish_stt.service.pipeline import Postprocessor, ServiceConfig  # noqa: E402

OUT = ROOT / "data/work/turns"
SETS = {"dev_conversations": "data/work/manifests/auto_v2/dev_script_tel.jsonl",
        "test_new_speakers": "data/work/manifests/new_speakers/test_tel.jsonl"}
MIN_PAUSE_FRAMES = 5  # 50 ms: shorter gaps can never become a candidate (smallest tested silence: 80 ms)
SR = 8000


def line_noise(x, n, rng):
    f = len(x) // 200 * 200
    rms = np.sqrt(np.mean(x[:f].reshape(-1, 200).astype(np.float64) ** 2, axis=1)) if f else np.array([3e-4])
    # 1st percentile of the clip's 25 ms frame level (2026-11-13): at the 10th percentile, clips with near-silent
    # stretches pulled the noise floor below the padding, which then read as speech (turn end seen in 716 of 1051
    # test clips; at the 1st percentile in 1026)
    return (max(float(np.percentile(rms, 1)), 1e-5) * rng.standard_normal(int(n))).astype(np.float32)


def f0_track(x, sr=SR, win=0.04, hop=0.01):
    """Autocorrelation pitch per frame (Hz, 0 = unvoiced), 70-400 Hz."""
    n, h = int(win * sr), int(hop * sr)
    lo, hi = int(sr / 400), int(sr / 70)
    out = []
    for i in range(0, max(0, len(x) - n), h):
        f = x[i:i + n] - np.mean(x[i:i + n])
        e = float(np.dot(f, f))
        if e < 1e-6:
            out.append(0.0)
            continue
        ac = np.correlate(f, f, "full")[n - 1:]
        k = lo + int(np.argmax(ac[lo:hi]))
        out.append(sr / k if ac[k] / e > 0.35 else 0.0)
    return np.array(out)


def cues(prefix8k, utt_db, speech_db_floor):
    db = np.asarray(utt_db, dtype=float)
    sp = db[db > speech_db_floor] if np.any(db > speech_db_floor) else db
    energy_drop = float(np.mean(db[-20:]) - np.median(sp)) if len(db) else 0.0
    f0 = f0_track(prefix8k[-int(2.0 * SR):])
    voiced = f0[f0 > 0]
    tail = f0[-30:][f0[-30:] > 0]
    pitch_drop = float(12 * np.log2(np.median(tail) / np.median(voiced))) if len(tail) >= 3 and len(voiced) >= 5 else 0.0
    return round(energy_drop, 2), round(pitch_drop, 2)


def train_rows(n=600, seed=20261113):
    rows = [json.loads(l) for l in open(ROOT / "data/work/manifests/auto_v6/train_tel.jsonl", encoding="utf-8")]
    rows = [r for r in rows if r.get("label_source") in ("q4_verified", "q4_unlocked", "script_q1q3")
            and not r.get("augment")]
    seen, uniq = set(), []
    for r in rows:
        if r["id"] not in seen:
            seen.add(r["id"])
            uniq.append(r)
    random.Random(seed).shuffle(uniq)
    return uniq[:n]


def collect() -> int:
    from kanglish_stt.service.recognizers import load_recognizer
    cfg = ServiceConfig.load(ROOT / "configs/service.yaml")
    ep_cfg = type(cfg.endpointer)(**{**cfg.endpointer.__dict__, "min_silence": 60.0, "max_utterance": 60.0})
    rec = load_recognizer(cfg.model, cfg.dtype)
    post = Postprocessor(True, rec.writes_latin_english)
    for s in cfg.warmup_seconds:
        rec.transcribe((0.01 * np.random.default_rng(0).standard_normal(int(16000 * s))).astype(np.float32))
    post("warm up")
    OUT.mkdir(parents=True, exist_ok=True)
    sets = {"train": train_rows(), **{k: [json.loads(l) for l in open(ROOT / v, encoding="utf-8")] for k, v in SETS.items()}}
    rng = np.random.default_rng(0)
    for name, rows in sets.items():
        n_p = 0
        with open(OUT / f"pauses_{name}.jsonl", "w", encoding="utf-8", newline="\n") as f:
            for r in rows:
                s, sr = load_mono(ROOT / r["audio_filepath"])
                x = resample(s, sr, SR).astype(np.float32)
                x = np.concatenate([line_noise(x, 4000, rng), x, line_noise(x, 12000, rng)])
                ep = Endpointer(SR, ep_cfg)
                pauses, cur = [], None
                for i in range(0, len(x), ep.hop):
                    ep.feed(x[i:i + ep.hop])
                    if not ep.in_speech:
                        continue
                    if ep.silence == 1 and cur is None:  # pause onset: first silent frame after speech
                        audio = ep.active_audio
                        cur = {"onset_s": round(ep.pos / SR, 3), "prefix": audio[:len(audio) - ep.hop].copy(),
                               "utt_db": list(ep.utt_db[:-1]), "floor": ep.floor}
                    elif ep.silence == 0 and cur is not None:  # speech resumed
                        cur["frames"] = cur.get("frames", 0)
                        pauses.append((cur, False))
                        cur = None
                    if cur is not None and ep.silence > 0:
                        cur["frames"] = ep.silence
                if cur is not None:
                    pauses.append((cur, True))  # the pause that runs into the padding: the true end of the turn
                for k, (p, final) in enumerate(pauses):
                    if p.get("frames", 0) < MIN_PAUSE_FRAMES and not final:
                        continue
                    t0 = time.perf_counter()
                    raw, conf = rec.transcribe(to_clean16k(p["prefix"], SR).astype(np.float32))
                    dec = 1000 * (time.perf_counter() - t0)
                    e_drop, p_drop = cues(p["prefix"], p["utt_db"], p["floor"] + cfg.endpointer.min_rise_db)
                    f.write(json.dumps({"id": r["id"], "pause": k, "final": final,
                                        "pause_ms": 10 * p.get("frames", 0) if not final else None,
                                        "prefix_s": round(len(p["prefix"]) / SR, 2), "decode_ms": round(dec, 1),
                                        "text": post(raw), "raw": raw,
                                        "conf": round(sum(conf) / len(conf), 3) if conf else None,
                                        "energy_drop": e_drop, "pitch_drop": p_drop, "ref": r["text"]},
                                       ensure_ascii=False) + "\n")
                    n_p += 1
        print(f"{name}: {len(rows)} clips, {n_p} pauses", flush=True)
    return 0


if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]):   # answer --help without doing any work (tests/unit/test_script_help_safety.py)
        print(__doc__)
        sys.exit(0)
    if sys.argv[1:2] == ["collect"]:
        sys.exit(collect())
    print(__doc__)
