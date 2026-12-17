"""sv1_D training manifest (CPU). 2026-11-10.

    .venv\\Scripts\\python.exe scripts\\data\\build_sv1_D_data.py

Mix (rule fixed before training; seeded):
  Kanglish  = Q4 clips verified by sv1_A (data/work/manifests/q4/verified_train_tel.jsonl; spk03/spk04 never) +
              the existing script labels (auto_v2/train_script_tel.jsonl, sv1_A2's data). Clips over 8 s and repeats
              over 3 per sentence are dropped here exactly as finetune_nemo.py would, so the shares below are real.
  noise augmentation: AUG_SHARE of the Kanglish clips replaced by a noisy copy (pink or IndicVoices babble, SNR
              uniform 5-15 dB); label unchanged. Babble speakers: IndicVoices train speakers (never dev_natural_kn's).
  IndicVoices Kannada: IV_SHARE of total hours, speaker-spread sample (max 20 clips per speaker) of the train file
              without validation speakers, clips <= 8 s.
  empty-label clips: EMPTY_SHARE of total hours, label "" (source noise_empty): synthetic hold music (arpeggios with
              harmonics, NOT the gate's sine-chord generator), brown/white noise, mains hum + hiss, ring-back / busy
              tones, near-silence with clicks. 3-8 s, 8 kHz band. The gate's own hallucination clips are synthetic
              too (other generators and seeds): its hold-music result is a weak check of this training.
Writes data/work/manifests/auto_v3/train_tel.jsonl + experiments/<date>_sv1_D_data/composition.json.
"""
import hashlib
import json
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
for _d in ("run", "bench", "data", "train", "ops", "tools"):   # scripts import each other across folders
    sys.path.insert(0, str(ROOT / "scripts" / _d))
sys.path.insert(0, str(ROOT / "src"))

from kanglish_stt.audio import load_mono, resample, to_tel8k_16k  # noqa: E402
from kanglish_stt.dryrun import Out  # noqa: E402
from kanglish_stt.manifest import read_manifest  # noqa: E402
from kanglish_stt.split_guard import load_locks  # noqa: E402

SEED = 20261110
AUG_SHARE, IV_SHARE, EMPTY_SHARE = 0.30, 0.25, 0.025
MAX_S, CAP = 8.0, 3
OUT = ROOT / "data/work/manifests/auto_v3"
AUG_DIR = ROOT / "data/work/audio/sv1_D_aug"
EMPTY_DIR = ROOT / "data/work/audio/sv1_D_empty"
EXP = ROOT / "experiments" / f"{date.today().isoformat()}_sv1_D_data"


def pink(n, rng):
    f = np.fft.rfft(rng.standard_normal(n))
    f /= np.maximum(1, np.sqrt(np.arange(len(f))))
    x = np.fft.irfft(f, n)
    return x / (np.abs(x).max() + 1e-9)


def mix(x, nz, snr):
    px, pn = np.mean(x ** 2) + 1e-12, np.mean(nz ** 2) + 1e-12
    return (x + nz * np.sqrt(px / (pn * 10 ** (snr / 10)))).astype(np.float32)


def empty_clip(kind, n, sr, rng):
    t = np.arange(n) / sr
    if kind == "hold_music":
        x, step = np.zeros(n), rng.uniform(0.15, 0.4)
        scale = [0, 2, 4, 5, 7, 9, 11, 12]
        base = 196 * 2 ** (rng.integers(0, 12) / 12)
        for k in range(int(n / sr / step) + 1):
            f0 = base * 2 ** (scale[rng.integers(0, len(scale))] / 12)
            seg = (t >= k * step) & (t < (k + 1) * step)
            env = np.exp(-(t[seg] - k * step) * rng.uniform(3, 8))
            for h, a in ((1, 1.0), (2, 0.5), (3, 0.25), (4, 0.12)):
                x[seg] += a * env * np.sin(2 * np.pi * f0 * h * t[seg])
        x = x / (np.abs(x).max() + 1e-9) * rng.uniform(0.05, 0.3)
    elif kind == "brown_noise":
        x = np.cumsum(rng.standard_normal(n))
        x -= np.convolve(x, np.ones(400) / 400, mode="same")
        x = x / (np.abs(x).max() + 1e-9) * rng.uniform(0.01, 0.1)
    elif kind == "white_noise":
        x = rng.standard_normal(n) * rng.uniform(0.003, 0.03)
    elif kind == "hum_hiss":
        f = rng.choice([50.0, 60.0])
        x = sum(a * np.sin(2 * np.pi * f * h * t) for h, a in ((1, 1), (3, 0.4), (5, 0.2))) * rng.uniform(0.005, 0.05)
        x = x + rng.standard_normal(n) * rng.uniform(0.001, 0.01)
    elif kind == "line_tones":  # ring-back (400+450 Hz, 0.4 on 0.2 off 0.4 on 2 off) or busy (400 Hz 0.75/0.75)
        if rng.random() < 0.5:
            on = (t % 3.0 < 0.4) | ((t % 3.0 > 0.6) & (t % 3.0 < 1.0))
            x = on * (np.sin(2 * np.pi * 400 * t) + np.sin(2 * np.pi * 450 * t)) / 2
        else:
            x = (t % 1.5 < 0.75) * np.sin(2 * np.pi * 400 * t)
        x = x * rng.uniform(0.05, 0.3)
    else:  # near-silence with clicks
        x = rng.standard_normal(n) * 1e-4
        for _ in range(rng.integers(1, 6)):
            i = rng.integers(0, n - 40)
            x[i:i + 40] += rng.uniform(-0.3, 0.3) * np.hanning(40)
    return x.astype(np.float32)


def main() -> int:
    import argparse

    from kanglish_stt.dryrun import Out
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    Out.add_flag(ap)
    out = Out(ap.parse_args().write)
    from finetune_nemo import cap_copies
    rng = np.random.default_rng(SEED)
    locked = set()
    for lk in load_locks().values():
        locked |= set(lk["conversations"])
    heldout_spk = {s for lk in load_locks().values() for s in lk.get("speakers", [])} | {"spk03", "spk04"}
    q4 = [r for r in read_manifest(ROOT / "data/work/manifests/q4/verified_train_tel.jsonl")
          if r["conversation"] not in locked and r["speaker"] not in heldout_spk]
    # digits -> the sv1_A draft's spoken number words of the same value (as scripts/data/recover_labels.py step 2a; the
    # tokenizer can't write digits); a clip whose number is not found in its draft is dropped
    from kanglish_stt.numbers import recover_digits
    drafts = {json.loads(l)["id"]: json.loads(l)["text"]
              for l in open(ROOT / "data/work/manifests/q4/drafts_sv1_A.jsonl", encoding="utf-8")}
    digit_stats = Counter()
    q4_ok = []
    for r in q4:
        if any(ch.isdigit() for ch in r["text"]):
            text, rec, unres = recover_digits(r["text"], drafts.get(r["id"], ""))
            if unres or any(ch.isdigit() for ch in text):
                digit_stats["dropped_unresolved"] += 1
                continue
            r = {**r, "text": text, "digits_recovered": rec}
            digit_stats["recovered"] += 1
        q4_ok.append(r)
    q4 = q4_ok
    script = read_manifest(ROOT / "data/work/manifests/auto_v2/train_script_tel.jsonl")
    kang = [r for r in q4 + script if 0.3 <= r["duration"] <= MAX_S and r["text"].strip()]
    kang = cap_copies(kang, CAP, SEED)
    k_h = sum(r["duration"] for r in kang) / 3600

    # noise augmentation (in place: the noisy copy replaces the clean one for these clips)
    pool = read_manifest(ROOT / "data/work/manifests/external/indicvoices_kn_train_nodevspk_tel.jsonl")
    order = rng.permutation(len(kang))
    aug_ids = {kang[i]["id"] for i in order[: int(AUG_SHARE * len(kang))]}
    out.mkdir(AUG_DIR)
    aug_kinds = Counter()
    for r in kang:
        if r["id"] not in aug_ids:
            continue
        kind, snr = ("pink" if rng.random() < 0.5 else "babble"), float(rng.uniform(5, 15))
        dst = AUG_DIR / f"{r['id']}.wav"
        if not dst.exists():
            x, sr = load_mono(ROOT / r["audio_filepath"])
            if kind == "pink":
                nz = pink(len(x), rng)
            else:
                nz = np.zeros(len(x))
                for j in rng.choice(len(pool), 4, replace=False):
                    s, ssr = load_mono(ROOT / pool[j]["audio_filepath"])
                    s = resample(s, ssr, sr)
                    nz += np.resize(s, len(x)) / (np.abs(s).max() + 1e-9)
            out.wav(dst, mix(x, nz, snr), sr)
        r.update(audio_filepath=dst.relative_to(ROOT).as_posix(), augment=f"{kind}_{snr:.0f}db")
        aug_kinds[kind] += 1

    # IndicVoices share
    total_h = k_h / (1 - IV_SHARE - EMPTY_SHARE)
    iv_target = IV_SHARE * total_h
    by_spk = defaultdict(list)
    for r in pool:
        if 0.3 <= r["duration"] <= MAX_S:
            by_spk[r.get("speaker")].append(r)
    for v in by_spk.values():
        rng.shuffle(v)
    iv, h, rnd = [], 0.0, 0
    spk = list(by_spk)
    rng.shuffle(spk)
    while h < iv_target * 3600 and rnd < 20:
        for s in spk:
            if rnd < len(by_spk[s]) and h < iv_target * 3600:
                iv.append(by_spk[s][rnd])
                h += by_spk[s][rnd]["duration"]
        rnd += 1

    # empty-label clips
    out.mkdir(EMPTY_DIR)
    kinds = ["hold_music", "hold_music", "brown_noise", "white_noise", "hum_hiss", "line_tones", "clicks"]
    empty, eh, i = [], 0.0, 0
    while eh < EMPTY_SHARE * total_h * 3600:
        kind = kinds[i % len(kinds)]
        dur = float(rng.uniform(3, 8))
        x8 = empty_clip(kind, int(dur * 8000), 8000, rng)
        x = to_tel8k_16k(x8, 8000)
        dst = EMPTY_DIR / f"empty_{i:04d}.wav"
        out.wav(dst, x)
        q = np.clip(x, -1, 1)
        empty.append({"id": f"sv1D_empty_{i:04d}", "audio_filepath": dst.relative_to(ROOT).as_posix(),
                      "duration": round(dur, 3), "text": "", "label_source": "noise_empty", "noise_kind": kind,
                      "source_file": f"synthetic/sv1_D/empty_{i:04d}",
                      "audio_sha256": hashlib.sha256(q.tobytes()).hexdigest(), "speaker": "synthetic"})
        eh += dur
        i += 1

    for r in kang:
        r.setdefault("label_source", "script")
    rows = kang + [{**r, "label_source": "indicvoices_kn"} for r in iv] + empty
    out.manifest(OUT / "train_tel.jsonl", rows)

    def hrs(rs):
        return round(sum(r["duration"] for r in rs) / 3600, 3)
    comp = {"rule": {"aug_share": AUG_SHARE, "iv_share": IV_SHARE, "empty_share": EMPTY_SHARE, "max_s": MAX_S,
                     "cap_per_sentence": CAP, "seed": SEED},
            "hours": {"q4_verified": hrs([r for r in kang if r["id"].startswith("q4_")]),
                      "script_labels": hrs([r for r in kang if not r["id"].startswith("q4_")]),
                      "indicvoices_kn": hrs(iv), "noise_empty": hrs(empty), "total": hrs(rows)},
            "clips": {"kanglish": len(kang), "indicvoices_kn": len(iv), "noise_empty": len(empty)},
            "q4_hours_by_speaker": {s: hrs([r for r in kang if r.get("speaker") == s])
                                    for s in sorted({r.get("speaker") for r in kang if r["id"].startswith("q4_")})},
            "augmented": {"clips": len(aug_ids), "by_kind": dict(aug_kinds), "snr_db": [5, 15]},
            "empty_by_kind": dict(Counter(r["noise_kind"] for r in empty)),
            "iv_speakers": len({r.get("speaker") for r in iv}), "q4_digit_labels": dict(digit_stats)}
    out.mkdir(EXP)
    out.text(EXP / "composition.json", json.dumps(comp, indent=1))
    print(json.dumps(comp, indent=1))
    out.done()
    return 0


if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]):   # answer --help without doing any work (tests/unit/test_script_help_safety.py)
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
