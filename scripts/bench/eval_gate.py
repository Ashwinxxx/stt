"""Permanent evaluation gate: every model, the whole STT pipeline, one verdict (rules: configs/eval_gate.yaml).

    .venv\\Scripts\\python.exe scripts\\bench\\eval_gate.py --model sravaani1                      # untouched SraVaani-1.0
    .venv\\Scripts\\python.exe scripts\\bench\\eval_gate.py --model models/finetuned/sv1_C1.nemo
    .venv\\Scripts\\python.exe scripts\\bench\\eval_gate.py --prepare-benchmarks                    # CPU: extract Kannada parts
    .venv\\Scripts\\python.exe scripts\\bench\\eval_gate.py --model fake --dry-run                  # CPU plumbing check
    .venv\\Scripts\\python.exe scripts\\bench\\eval_gate.py --promote sv1_C1                        # main model, PASS rows only

Pipeline = kanglish_stt.service (streaming endpointer cut at 8 s -> model -> place names -> back-translit; the
natural-Kannada guard for models that write English in Latin), exactly what the service runs. Sections:
  A  public benchmarks (Kathbath test-known / test-unknown, FLEURS; others when available) at 16 kHz and 8 kHz:
     WER with the paper's normalisation (kanglish_stt.benchmarks). For the untouched model also RAW (no endpointer,
     no post-processing): that is what the model card reports, so it validates the scorer.
  B  locked test sets (test_v2_meta, test_v2_script, real_speech and negation when locked): slot accuracy (amount,
     loan type, yes/no, ಬೇಕು/ಬೇಡ, place, phone digits), names, MER, CER names-either, English-in-Latin, Kannada kept /
     exact, seen vs never-seen, by sentence type; dev_natural_kn (natural Kannada CER).
  C  hallucination on silence / noise / hold music; noise at 10 and 5 dB SNR (pink noise, babble from IndicVoices
     train clips); per speaker and gender; confidence calibration; latency with 1 and 2 real-time streams (first
     run and warm, p50/p90/p99).
Verdict: launch targets + no benchmark > 2 WER worse than untouched + no our-set metric worse than the main model
beyond its 95% paired interval. One row per run in experiments/eval_history.csv (date, data mix by source, every
metric, verdict); details in experiments/<date>_gate_<model>.json (no text); per-clip outputs in data/work/eval/gate/
(git-ignored) for the paired comparison. Locked test sets are checked against their locks first.
"""
import argparse
import csv
import json
import random
import re
import sys
import threading
import time
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _d in ("run", "bench", "data", "train", "ops", "tools"):   # scripts import each other across folders
    sys.path.insert(0, str(ROOT / "scripts" / _d))
sys.path.insert(0, str(ROOT / "src"))
import network_audit  # noqa: E402,F401

import numpy as np  # noqa: E402
import yaml  # noqa: E402

from kanglish_stt.audio import load_mono, resample, to_clean16k, to_tel8k_16k  # noqa: E402
from kanglish_stt.benchmarks import BENCH, BENCHMARKS, normalise_official, wer  # noqa: E402
from kanglish_stt.manifest import read_manifest  # noqa: E402
from kanglish_stt.scoring import aggregate, normalise, score_pair  # noqa: E402
from kanglish_stt.service.pipeline import Postprocessor, ServiceConfig, StreamSession  # noqa: E402
from kanglish_stt.slots import SLOTS, loan_purpose, loan_type, slot_hits  # noqa: E402
from kanglish_stt.split_guard import load_locks, manifest_digest  # noqa: E402
from kanglish_stt.unitfix import fix_units  # noqa: E402

CFG = yaml.safe_load((ROOT / "configs/eval_gate.yaml").read_text(encoding="utf-8"))
HISTORY = ROOT / "experiments/eval_history.csv"
CACHE = ROOT / "data/work/eval/gate"
NATURAL = ROOT / "data/work/manifests/external/dev_natural_kn_tel.jsonl"


# ---------------------------------------------------------------- pipeline
class Pipeline:
    def __init__(self, model: str, dry_run: bool):
        from kanglish_stt.service.recognizers import load_recognizer
        self.cfg = ServiceConfig(model=model, partial_interval=0.0, join_window=0.0)  # gate v2: no joined finals
        self.rec = load_recognizer("fake" if dry_run else model, self.cfg.dtype)
        self.device = getattr(self.rec, "device", "cpu")
        if not dry_run and self.device != "cuda":  # decision 2026-11-06: every real gate run on the GPU
            raise SystemExit(f"REFUSED: model on {self.device}; the gate runs real models on cuda only")
        self.post = Postprocessor(True, self.rec.writes_latin_english)
        from kanglish_stt.backtranslit import NATURAL_KANNADA  # gate v2: the larger protected Kannada list must be ON
        self.natural_guard = bool(self.rec.writes_latin_english and NATURAL_KANNADA.exists())
        if self.rec.writes_latin_english and not dry_run and not NATURAL_KANNADA.exists():
            raise SystemExit(f"REFUSED: {NATURAL_KANNADA} missing: the natural-Kannada guard would silently be off")
        print(f"natural-Kannada protected list (IndicVoices): {'ON' if self.natural_guard else 'off (model writes English in Kannada script)'}", flush=True)
        self.lock = threading.Lock()
        for s in self.cfg.warmup_seconds:
            self.rec.transcribe((0.01 * np.random.default_rng(0).standard_normal(int(16000 * s))).astype(np.float32))

    def run(self, f, *a):
        with self.lock:
            return f(*a)

    def transcribe(self, x: np.ndarray, sr: int) -> dict:
        s = StreamSession(self.cfg, self.rec, self.post, sr, self.run)
        finals = [e for e in s.feed(x) + s.close() if e["type"] == "final"]
        raw = " ".join(e["raw"] for e in finals if e["raw"])
        return {"text": " ".join(e["text"] for e in finals if e["text"]), "raw": raw,
                "utterances": len(finals), "model_ms": [e["model_ms"] for e in finals]}

    def raw(self, x16: np.ndarray) -> tuple[str, list | None]:
        return self.run(self.rec.transcribe, x16)


def audio_at(path, rate: int) -> tuple[np.ndarray, int]:
    """Audio as the pipeline receives it: 16 kHz wideband, or 8 kHz telephone (resampled down, fed at 8 kHz)."""
    s, sr = load_mono(path)
    if rate == 16000:
        return to_clean16k(s, sr).astype(np.float32), 16000
    return resample(s, sr, 8000).astype(np.float32), 8000


# ---------------------------------------------------------------- A: benchmarks
def section_a(p: Pipeline, is_reference: bool, limit: int | None) -> dict:
    out = {}
    for name, loader in BENCHMARKS.items():
        rows = loader()
        if not rows:
            out[name] = {"available": False}
            continue
        cap = (CFG["benchmarks"].get("max_clips") or {}).get(name)
        if cap and len(rows) > cap:  # the same seeded subset for every model
            rows = sorted(random.Random(CFG["benchmarks"].get("sample_seed", 0)).sample(rows, cap), key=lambda r: r["id"])
        if limit:
            rows = rows[:limit]
        res = {"available": True, "utterances": len(rows), "subset_of": len(loader()) if cap else None}
        for rate in CFG["benchmarks"]["rates"]:
            hyps, raws = [], []
            for r in rows:
                x, sr = audio_at(r["audio"], rate)
                hyps.append(p.transcribe(x, sr)["text"])
                if is_reference:  # the model card's setting: the whole clip, no endpointer, no post-processing
                    raws.append(p.raw(to_clean16k(x, sr).astype(np.float32))[0])
            w = wer([r["text"] for r in rows], hyps)
            res[f"wer_pipeline_{rate // 1000}k"] = w["wer"]
            if any(r.get("text_latin") for r in rows):  # Vaani: English as the Latin gloss (our output style)
                res[f"wer_pipeline_latinref_{rate // 1000}k"] = wer([r.get("text_latin") or r["text"] for r in rows],
                                                                    hyps)["wer"]
                if raws:
                    res[f"wer_raw_latinref_{rate // 1000}k"] = wer([r.get("text_latin") or r["text"] for r in rows],
                                                                   raws)["wer"]
            by_g = defaultdict(lambda: [0, 0])
            for r, (e, n) in zip(rows, w["per_utterance"]):
                if r.get("gender"):
                    by_g[r["gender"]][0] += e
                    by_g[r["gender"]][1] += n
            res[f"wer_by_gender_{rate // 1000}k"] = {g: round(100 * e / n, 2) for g, (e, n) in by_g.items() if n}
            by_s = defaultdict(lambda: [0, 0])
            for r, (e, n) in zip(rows, w["per_utterance"]):
                if r.get("speaker"):
                    by_s[r["speaker"]][0] += e
                    by_s[r["speaker"]][1] += n
            sw = sorted(round(100 * e / n, 2) for e, n in by_s.values() if n)
            res[f"wer_by_speaker_{rate // 1000}k"] = {"speakers": len(sw), "median": sw[len(sw) // 2] if sw else None,
                                                     "worst": sw[-1] if sw else None}
            if raws:
                res[f"wer_raw_{rate // 1000}k"] = wer([r["text"] for r in rows], raws)["wer"]
        out[name] = res
        print(f"  A {name}: {res}", flush=True)
    return out


# ---------------------------------------------------------------- B: our test sets
def mer(ref: str, hyp: str) -> tuple[int, int]:
    """Mixed error rate (word level, both scripts, after the scorer's normalisation)."""
    from kanglish_stt.benchmarks import word_edits
    r, h = normalise(ref).split(), normalise(hyp).split()
    return word_edits(r, h), len(r)


def clip_metrics(rows: list[dict]) -> dict:
    from report_by_sentence_type import kn_words
    if not rows:
        return {"clips": 0}
    a = aggregate([r["score"] for r in rows])
    out = {"clips": len(rows), "cer_names_either": a["cer_names_either_script"],
           "english_latin": a["english_word_accuracy_latin"], "kannada_kept": a["kannada_kept"],
           "kannada_latinised_words": a["kannada_latinised_words"], "names": a["name_accuracy_either_script"]}
    kn = [kn_words(r["ref"], r["text"]) for r in rows]
    out["kannada_word_accuracy"] = round(sum(h for _, h in kn) / max(1, sum(n for n, _ in kn)), 4)
    e = [mer(r["ref"], r["text"]) for r in rows]
    out["mer"] = round(sum(x for x, _ in e) / max(1, sum(n for _, n in e)), 4)
    for s in SLOTS:
        counted = [r["slots"][s] for r in rows if r["slots"][s][0]]
        out[f"slot_{s}"] = round(sum(h for _, h in counted) / len(counted), 4) if counted else None
        out[f"slot_{s}_n"] = len(counted)
    return out


def group_metrics(rows: list[dict], key, min_clips: int = 1) -> dict:
    """{group: clip_metrics} for every group with at least min_clips clips (None groups left out)."""
    g = defaultdict(list)
    for r in rows:
        k = key(r)
        if k is not None:
            g[str(k)].append(r)
    return {k: clip_metrics(v) for k, v in sorted(g.items()) if len(v) >= min_clips}


def section_b(p: Pipeline, tag: str, limit: int | None, cached: bool = False) -> tuple[dict, dict]:
    """cached: reuse this model's saved per-clip outputs (data/work/eval/gate/<tag>/) instead of transcribing."""
    from report_by_sentence_type import sentence_type
    from score_seen_unseen import near_duplicate
    locks = load_locks()
    # "seen" = the sentence is in ANY sv1 run's training/dev text (gate v2: + sv1_D's Q4 labels), same for every model
    train_text = {normalise(r["text"]) for m in ("auto_v2/train_script_pseudo_tel.jsonl", "auto_v2/dev_script_tel.jsonl",
                                                  "auto_v3/train_tel.jsonl")
                  if (ROOT / "data/work/manifests" / m).exists()
                  for r in read_manifest(ROOT / "data/work/manifests" / m) if r["text"].strip()}
    out, rows_by_set = {}, {}
    sets = [(n, ROOT / locks[n]["split_dir"] / "test_tel.jsonl") for n in CFG["our_sets"]["test_sets"] if n in locks]
    sets.append(("dev_natural_kn", NATURAL))
    for n in CFG["our_sets"]["test_sets"]:
        if n not in locks:
            out[n] = {"locked": False}  # reported as "not locked yet"
    for name, manifest in sets:
        if not manifest.exists():
            continue
        refs = read_manifest(manifest)[:limit] if limit else read_manifest(manifest)
        rows = []
        saved = {}
        if cached:
            f = CACHE / tag / f"{name}.jsonl"
            saved = {json.loads(l)["id"]: json.loads(l) for l in open(f, encoding="utf-8")} if f.exists() else {}
        new_outputs = []
        for e in refs:
            if cached and e["id"] in saved:
                t = saved[e["id"]]
            else:  # not cached (e.g. a set locked after this model's last run): transcribe now
                if cached:
                    new_outputs.append(e["id"])
                x, sr = load_mono(ROOT / e["audio_filepath"])
                x = resample(x, sr, 8000).astype(np.float32)  # telephone copies: fed at 8 kHz like a call
                t = p.transcribe(x, 8000)
            n = normalise(e["text"])
            rows.append({"id": e["id"], "ref": e["text"], "text": t["text"], "raw": t["raw"],
                         "conversation": e.get("conversation"), "side": e.get("side"), "speaker": e.get("speaker"),
                         "gender": e.get("gender"),
                         "seen": n in train_text or near_duplicate(n, train_text), "type": sentence_type(e["text"]),
                         "score": score_pair(e["text"], t["text"]), "slots": slot_hits(e["text"], t["text"])})
        res = {"all": clip_metrics(rows),
               "never_seen_customer": clip_metrics([r for r in rows if not r["seen"] and r["side"] == "C"]),
               "seen": clip_metrics([r for r in rows if r["seen"]]),
               "never_seen": clip_metrics([r for r in rows if not r["seen"]])}
        for t in ("kannada", "english", "mixed"):
            res[f"type_{t}"] = clip_metrics([r for r in rows if r["type"] == t])
        res["per_speaker"] = group_metrics(rows, lambda r: r["speaker"], min_clips=3)
        res["per_gender"] = group_metrics(rows, lambda r: r.get("gender"))
        res["per_loan_type"] = group_metrics(rows, lambda r: loan_type(r["ref"]))
        res["per_loan_purpose"] = group_metrics(rows, lambda r: "+".join(sorted(loan_purpose(r["ref"]) or [])) or None)
        cers = sorted(v["cer_names_either"] for v in res["per_speaker"].values() if v.get("cer_names_either") is not None)
        res["per_speaker_cer"] = {"speakers": len(cers), "median": cers[len(cers) // 2] if cers else None,
                                  "worst": cers[-1] if cers else None}
        out[name] = res
        rows_by_set[name] = rows
        d = CACHE / tag
        d.mkdir(parents=True, exist_ok=True)
        if cached and not new_outputs:
            print(f"  B {name} (cached outputs): all {res['all']}", flush=True)
            continue
        with open(d / f"{name}.jsonl", "w", encoding="utf-8", newline="\n") as f:
            for r in rows:
                f.write(json.dumps({k: r[k] for k in ("id", "text", "raw")}, ensure_ascii=False) + "\n")
        print(f"  B {name}: all {res['all']}", flush=True)
    return out, rows_by_set


# ---------------------------------------------------------------- C: robustness
def pink(n: int, rng) -> np.ndarray:
    w = rng.standard_normal(n)
    f = np.fft.rfft(w)
    f /= np.maximum(1, np.sqrt(np.arange(len(f))))
    x = np.fft.irfft(f, n)
    return (x / (np.abs(x).max() + 1e-9)).astype(np.float32)


def hold_music(n: int, sr: int, rng) -> np.ndarray:
    t = np.arange(n) / sr
    x = np.zeros(n)
    for k in range(int(n / sr / 1.0) + 1):  # a chord per second
        root = 220 * 2 ** (rng.integers(0, 12) / 12)
        seg = (t >= k) & (t < k + 1)
        for m in (1, 1.26, 1.5):
            x[seg] += np.sin(2 * np.pi * root * m * t[seg])
    return (0.1 * x / 3).astype(np.float32)


def babble(n: int, rng) -> np.ndarray:
    pool = read_manifest(ROOT / "data/work/manifests/external/indicvoices_kn_train_nodevspk_tel.jsonl")
    x = np.zeros(n, dtype=np.float32)
    for r in rng.choice(len(pool), 4, replace=False):
        s, sr = load_mono(ROOT / pool[r]["audio_filepath"])
        s = resample(s, sr, 8000)
        s = np.resize(s, n)
        x += s / (np.abs(s).max() + 1e-9)
    return x / 4


def mix(x: np.ndarray, noise: np.ndarray, snr_db: float) -> np.ndarray:
    px, pn = np.mean(x ** 2) + 1e-12, np.mean(noise ** 2) + 1e-12
    return (x + noise * np.sqrt(px / (pn * 10 ** (snr_db / 10)))).astype(np.float32)


def section_c(p: Pipeline, rows_by_set: dict, limit: int | None) -> dict:
    rng = np.random.default_rng(20261106)
    out = {}
    k = CFG["robustness"]["hallucination_clips_per_kind"] if not limit else 2
    n = 5 * 8000
    halluc = {}
    for kind, gen in (("silence", lambda: (1e-4 * rng.standard_normal(n)).astype(np.float32)),
                      ("noise", lambda: 0.05 * pink(n, rng)), ("hold_music", lambda: hold_music(n, 8000, rng))):
        outs = [p.transcribe(gen(), 8000)["text"] for _ in range(k)]
        halluc[kind] = sum(bool(o.strip()) for o in outs) / k
    out["hallucination"] = {**halluc, "rate": round(sum(halluc.values()) / len(halluc), 4)}
    print(f"  C hallucination {out['hallucination']}", flush=True)

    meta = rows_by_set.get("test_v2_meta", [])
    refs = {e["id"]: e for e in read_manifest(ROOT / load_locks()["test_v2_meta"]["split_dir"] / "test_tel.jsonl")}
    sample = meta[: (limit or 80)]
    noise_res = {}
    for snr in CFG["robustness"]["snr_db"]:
        for kind in ("pink", "babble"):
            rows = []
            for r in sample:
                x, sr = load_mono(ROOT / refs[r["id"]]["audio_filepath"])
                x = resample(x, sr, 8000).astype(np.float32)
                nz = pink(len(x), rng) if kind == "pink" else babble(len(x), rng)
                t = p.transcribe(mix(x, nz, snr), 8000)["text"]
                rows.append({**r, "text": t, "score": score_pair(r["ref"], t), "slots": slot_hits(r["ref"], t)})
            m = clip_metrics(rows)
            noise_res[f"{kind}_{snr}db"] = {k_: m[k_] for k_ in ("cer_names_either", "english_latin", "slot_amount",
                                                                   "slot_want", "kannada_kept")}
    out["noise"] = {"clips": len(sample), **noise_res}
    print(f"  C noise {out['noise']}", flush=True)

    out["calibration"] = calibration(p, sample, refs)
    out["latency"] = latency(p, limit)
    print(f"  C latency {out['latency']}", flush=True)
    return out


def calibration(p: Pipeline, sample: list, refs: dict) -> dict:
    """Word confidence vs correctness (a word is correct if its normalised form is in the reference's words)."""
    pairs = []
    for r in sample:
        x, sr = load_mono(ROOT / refs[r["id"]]["audio_filepath"])
        text, conf = p.raw(to_clean16k(resample(x, sr, 8000), 8000).astype(np.float32))
        ref_words = Counter(normalise(r["ref"]).split())
        for w, c in zip(text.split(), conf or []):
            nw = normalise(w)
            ok = bool(nw) and ref_words[nw] > 0
            if ok:
                ref_words[nw] -= 1
            pairs.append((c, ok))
    if not pairs:
        return {"words": 0}
    bins = defaultdict(list)
    for c, ok in pairs:
        bins[min(9, int(c * 10))].append((c, ok))
    ece = sum(len(v) / len(pairs) * abs(np.mean([c for c, _ in v]) - np.mean([o for _, o in v])) for v in bins.values())
    low = [o for c, o in pairs if c < CFG["launch_targets"].get("low_conf", 0.6)]
    high = [o for c, o in pairs if c >= 0.6]
    return {"words": len(pairs), "ece": round(float(ece), 4),
            "accuracy_conf_below_0.6": round(float(np.mean(low)), 4) if low else None,
            "accuracy_conf_at_least_0.6": round(float(np.mean(high)), 4) if high else None,
            "share_below_0.6": round(len(low) / len(pairs), 4)}


def latency(p: Pipeline, limit: int | None) -> dict:
    """Real-time streams (20 ms frames at real speed), finals' model time + queueing behind the other stream."""
    dev = read_manifest(ROOT / "data/work/manifests/auto_v2/dev_script_tel.jsonl")
    seconds = CFG["robustness"]["latency_seconds_per_stream"] if not limit else 3
    out = {}
    for streams in CFG["robustness"]["latency_streams"]:
        for phase in ("first", "warm"):
            lat, lock = [], threading.Lock()

            def one(seed):
                rng = random.Random(seed if phase == "first" else seed)  # warm = the same audio again
                parts, total = [], 0.0
                while total < seconds:
                    e = dev[rng.randrange(len(dev))]
                    x, sr = load_mono(ROOT / e["audio_filepath"])
                    x = resample(x, sr, 8000).astype(np.float32)
                    parts += [x, np.zeros(int(0.8 * 8000), dtype=np.float32)]
                    total += len(x) / 8000 + 0.8
                audio = np.concatenate(parts)
                s = StreamSession(p.cfg, p.rec, p.post, 8000, p.run)
                t0 = time.perf_counter()
                for i in range(0, len(audio), 160):
                    target = t0 + i / 8000
                    d = target - time.perf_counter()
                    if d > 0 and not limit:
                        time.sleep(d)
                    t1 = time.perf_counter()
                    for ev in s.feed(audio[i:i + 160]):
                        if ev["type"] == "final":
                            with lock:
                                lat.append(1000 * (time.perf_counter() - t1))
            seeds = [1000 * streams + k + (0 if phase == "first" else 0) for k in range(streams)]
            if phase == "first":
                seeds = [s_ + 7919 * streams for s_ in seeds]  # lengths new to this process
            th = [threading.Thread(target=one, args=(sd,)) for sd in seeds]
            [t.start() for t in th]
            [t.join() for t in th]
            lat.sort()
            q = lambda f: round(lat[min(len(lat) - 1, int(f * (len(lat) - 1)))], 1) if lat else None  # noqa: E731
            out[f"{streams}_stream_{phase}"] = {"finals": len(lat), "p50_ms": q(.5), "p90_ms": q(.9), "p99_ms": q(.99)}
    return out


# ---------------------------------------------------------------- verdict
_PARTS_CACHE = {}


def clip_parts(r: dict, metric: str) -> tuple[float, float]:
    """(numerator, denominator) of one clip for a ratio metric: every compared metric is sum(num) / sum(den) over
    clips, exactly as clip_metrics / scoring.aggregate compute it (2026-11-10: the bootstrap reuses these)."""
    key = (id(r), metric)
    if key in _PARTS_CACHE:
        return _PARTS_CACHE[key]
    sc = r["score"]
    if metric == "cer_names_either":
        out = (sc["char_err_ne"], sc["ref_chars_ne"])
    elif metric == "english_latin":
        out = (sc["en_hit_strict"], sc["ref_en"])
    elif metric == "kannada_kept":
        out = (sc["kn_kept"], sc["kn_ref"])
    elif metric == "names":
        out = (sc["name_hit"], sc["ref_names"])
    elif metric == "kannada_word_accuracy":
        from report_by_sentence_type import kn_words
        n, h = kn_words(r["ref"], r["text"])
        out = (h, n)
    elif metric == "mer":
        e, n = mer(r["ref"], r["text"])
        out = (e, n)
    elif metric.startswith("slot_"):
        counted, hit = r["slots"][metric[5:]]
        out = (float(hit), float(counted))
    else:
        raise KeyError(metric)
    _PARTS_CACHE[key] = out
    return out


def paired_ci(a_rows, b_rows, metric, n):
    """95% interval of (b - a) for one ratio metric, resampling conversations with replacement (paired: the same
    resample for both models). Vectorised: per-conversation sums once, then n resamples as a count-matrix product."""
    convs = sorted({r["conversation"] for r in a_rows}, key=str)
    ci = {c: i for i, c in enumerate(convs)}
    sums = np.zeros((4, len(convs)))
    for ra, rb in zip(a_rows, b_rows):
        j = ci[ra["conversation"]]
        na, da = clip_parts(ra, metric)
        nb, db = clip_parts(rb, metric)
        sums[:, j] += (na, da, nb, db)
    rng = np.random.default_rng(0)
    counts = np.stack([np.bincount(rng.integers(0, len(convs), len(convs)), minlength=len(convs)) for _ in range(n)])
    tot = counts @ sums.T  # (n, 4)
    ok = (tot[:, 1] > 0) & (tot[:, 3] > 0)
    if not ok.any():
        return None
    diffs = np.sort(tot[ok, 2] / tot[ok, 3] - tot[ok, 0] / tot[ok, 1])
    return [float(diffs[int(0.025 * len(diffs))]), float(diffs[int(0.975 * len(diffs)) - 1])]


def main_rows(tag_main: str, rows_by_set: dict) -> dict:
    """The main model's cached per-clip outputs, re-scored against the same references."""
    out = {}
    for name, rows in rows_by_set.items():
        f = CACHE / tag_main / f"{name}.jsonl"
        if not f.exists():
            continue
        cached = {json.loads(l)["id"]: json.loads(l) for l in open(f, encoding="utf-8")}
        if not all(r["id"] in cached for r in rows):
            continue
        # 2026-11-13: the amount-unit safety net (kanglish_stt.unitfix) is part of the post-processing now; outputs
        # cached before it get it here too, so both sides of a paired check have the same post-processing
        fixed = {i: fix_units(c["text"])[0] if tag_main.startswith("sv1_") else c["text"] for i, c in cached.items()}
        out[name] = [{**r, "text": fixed[r["id"]], "score": score_pair(r["ref"], fixed[r["id"]]),
                      "slots": slot_hits(r["ref"], fixed[r["id"]])} for r in rows]
    return out


def rescore(model: str) -> int:
    """The verdict on a model's SAVED results under the current rules: no model, no GPU, nothing written. Our sets
    are compared from both models' cached per-clip outputs (data/work/eval/gate/<model>/), re-scored."""
    s = saved_sections(model)
    if not s:
        print(f"REFUSED: no saved gate results for {model} (experiments/*_gate_{model}.json)")
        return 2
    locks, ref_rows = load_locks(), {}
    for n in CFG["our_sets"]["test_sets"]:
        m = ROOT / locks[n]["split_dir"] / "test_tel.jsonl" if n in locks else None
        if m is not None and m.exists():
            ref_rows[n] = [{"id": e["id"], "ref": e["text"], "conversation": e.get("conversation")} for e in read_manifest(m)]
    rows_by_set = {k: v for k, v in main_rows(model, ref_rows).items()} if model != CFG["main_model"] else {}
    if model != CFG["main_model"]:
        missing = sorted(set(ref_rows) - set(rows_by_set))
        if missing:
            print(f"  note: no cached outputs of {model} for {missing}: those paired checks are skipped")
    reference = saved_sections(CFG["reference_model"]).get("A")          # reported only (gate v3)
    v = verdict(model, s.get("A", {}), s.get("B", {}), s.get("C", {}), rows_by_set, reference, None, s.get("R"))
    print(f"{model} under gate v{CFG['gate_version']} (saved results: "
          + ", ".join(f"{k} {s[k + '_file']}" for k in "ABCR" if k in s) + ")")
    for c_ in v["checks"]:
        tag_ = "info" if c_.get("info_only") else "PEND" if c_.get("pending") else "ok  " if c_["pass"] else "FAIL"
        val = c_.get("value", c_.get("ci95_diff"))
        print(f"  {tag_} {c_['check']}: {val}" + (f" (base {c_['base']})" if "base" in c_ else "")
              + (f" - {c_['note']}" if c_.get("note") else ""))
    print(f"VERDICT {model}: {'PASS' if v['pass'] else 'FAIL'}; failed: {v['failed']}")
    return 0


def saved_sections(model: str) -> dict:
    """A model's newest saved gate results per section (A benchmarks, B our sets, C robustness, R regression): each
    from the newest experiments/*_gate_<model>.json that has it (a benchmark-only re-run has A alone)."""
    out = {}
    for f in sorted((ROOT / "experiments").glob(f"*_gate_{model}.json"), reverse=True):
        d = json.loads(f.read_text(encoding="utf-8"))
        for s in ("A", "B", "C", "R"):
            if s not in out and d.get(s) and (s != "R" or d[s].get("checked")):
                out[s], out[f"{s}_file"] = d[s], f.name
    return out


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def main_checks(tag: str, a: dict, c: dict, main: dict) -> list:
    """Gate v3 (owner decision 2026-12-01): the candidate against the MAIN model, not against the untouched one.
    Public benchmarks (pipeline): at most max_worse_than_main WER points worse, per benchmark and rate. Noisy speech,
    latency, hallucinations: not worse than the main model (tolerances = measurement noise, configs/eval_gate.yaml)."""
    rule, checks, main_tag = CFG["replace_main"], [], CFG["main_model"]
    not_clean = CFG["benchmarks"].get("not_clean") or {}
    ma = main.get("A") or {}
    for name, r in a.items():
        if not r.get("available", True):
            continue
        for rate in CFG["benchmarks"]["rates"]:
            k = rate // 1000
            ref_kind = "latinref_" if r.get(f"wer_pipeline_latinref_{k}k") is not None else ""
            v, base = r.get(f"wer_pipeline_{ref_kind}{k}k"), ma.get(name, {}).get(f"wer_pipeline_{ref_kind}{k}k")
            if v is None:
                continue
            c_ = {"check": f"benchmark {name} {k}k vs {main_tag}", "value": v, "base": base,
                  "pass": base is not None and v - base <= rule["max_worse_than_main"]}
            if base is None:
                c_["note"] = f"{main_tag} has no saved {name} {k}k result: re-run its benchmarks"
            if any(name.startswith(n) for n in not_clean):
                c_.update(info_only=True, note="not a clean benchmark (reported only)")
            checks.append(c_)
    if not a:
        checks.append({"check": f"benchmarks vs {main_tag}", "pass": False, "note": "not measured (section A)"})
    mc = main.get("C") or {}
    noise, mnoise = c.get("noise") or {}, mc.get("noise") or {}
    conds = [k for k in noise if k != "clips" and k in mnoise]
    if not conds:
        checks.append({"check": f"noisy speech vs {main_tag}", "pass": False, "note": "not measured (section C)"})
    for metric, (direction, tol) in rule["noisy"].items():
        if not conds:
            break
        v, base = _mean(noise[k].get(metric) for k in conds), _mean(mnoise[k].get(metric) for k in conds)
        if v is None or base is None:
            continue
        ok = v >= base - tol if direction == "higher" else v <= base + tol
        checks.append({"check": f"noisy {metric} vs {main_tag} (mean of {len(conds)} conditions)", "value": round(v, 4),
                       "base": round(base, 4), "tolerance": tol, "pass": ok})
    lat, mlat = c.get("latency") or {}, mc.get("latency") or {}
    if lat and mlat:
        v, base = max(x["p90_ms"] or 0 for x in lat.values()), max(x["p90_ms"] or 0 for x in mlat.values())
        checks.append({"check": f"latency p90 vs {main_tag}", "value": v, "base": base,
                       "tolerance": rule["latency_p90_ms_tolerance"], "pass": v <= base + rule["latency_p90_ms_tolerance"]})
    else:
        checks.append({"check": f"latency p90 vs {main_tag}", "pass": False, "note": "not measured (section C)"})
    h, mh = (c.get("hallucination") or {}).get("rate"), (mc.get("hallucination") or {}).get("rate")
    checks.append({"check": f"hallucination rate vs {main_tag}", "value": h, "base": mh,
                   "pass": h is not None and mh is not None and h <= mh,
                   **({} if h is not None else {"note": "not measured (section C)"})})
    return checks


def verdict(tag: str, a: dict, b: dict, c: dict, rows_by_set: dict, reference: dict | None, limit,
            regr: dict | None = None, main: dict | None = None) -> dict:
    """Gate v3: decides = our locked sets vs the main model (paired), main_checks, the real-mistakes regression.
    Reported only: the launch targets (product readiness) and the comparison with the untouched SraVaani-1.0."""
    checks = []
    t = CFG["launch_targets"]
    meta = b.get("test_v2_meta", {}).get("all", {})
    # gate v2: the natural-speech target is measured on a LOCKED held-out set only (real_speech, else
    # test_new_speakers); dev_natural_kn is selection data for sv1_D. Neither locked -> "pending", not FAIL.
    # 2026-11-11: pick the first set that HAS a value (real_speech was present but empty -> "–" FAIL)
    natural_set = next((s for s in ("real_speech", "test_new_speakers")
                        if b.get(s, {}).get("all", {}).get("cer_names_either") is not None), None)
    vals = {"slot_amount": meta.get("slot_amount"), "slot_want": meta.get("slot_want"),
            "english_latin": b.get("test_v2_meta", {}).get("never_seen_customer", {}).get("english_latin"),
            "cer_natural": b.get(natural_set, {}).get("all", {}).get("cer_names_either") if natural_set else None,
            "kannada_kept": meta.get("kannada_kept"),
            "latency_p90_ms": max((v["p90_ms"] or 0) for v in c.get("latency", {}).values()) if c.get("latency") else None,
            "hallucination_rate": c.get("hallucination", {}).get("rate")}
    for k, rule in t.items():
        v = vals.get(k)
        ok = v is not None and (v >= rule["min"] if "min" in rule else v <= rule["max"])
        c_ = {"check": f"target {k}", "value": v, "rule": {x: y for x, y in rule.items() if x != "note"},
              "pass": ok, "note": rule.get("note"), "info_only": True}   # gate v3: product readiness, not a rule
        if k == "cer_natural":
            c_["measured_on"] = natural_set
            if natural_set is None:
                c_.update(pending=True, note="pending: no real_speech / test_new_speakers lock yet")
        checks.append(c_)
    if reference:  # public benchmarks: candidate PIPELINE vs untouched SraVaani-1.0 PIPELINE (gate v2, 2026-11-10)
        # raw-vs-official is only the scorer validation (section 1). Comparing a pipeline with a raw model made
        # every model fail by the pipeline's own cost (~10 WER points, mostly back-translit) - untouched included.
        not_clean = CFG["benchmarks"].get("not_clean") or {}
        for name, r in a.items():
            if not r.get("available"):
                continue
            for rate in CFG["benchmarks"]["rates"]:
                k = rate // 1000
                ref_kind = "latinref_" if r.get(f"wer_pipeline_latinref_{k}k") is not None else ""
                base = reference.get(name, {}).get(f"wer_pipeline_{ref_kind}{k}k")
                v = r.get(f"wer_pipeline_{ref_kind}{k}k")
                if base is None or v is None:
                    continue
                c_ = {"check": f"benchmark {name} {k}k pipeline vs untouched pipeline"
                      + (" (Latin-English ref)" if ref_kind else ""), "value": v, "base": base,
                      "pass": v - base <= CFG["benchmarks"]["max_worse_than_reference"],
                      "info_only": True}                 # gate v3: the untouched model is information only
                if any(name.startswith(n) for n in not_clean):  # reported, never decides the verdict
                    c_.update(info_only=True, note=f"not a clean benchmark: {not_clean[next(n for n in not_clean if name.startswith(n))]}")
                checks.append(c_)
    main_tag = CFG["main_model"]
    checks += main_checks(tag, a, c, main if main is not None else saved_sections(main_tag))
    if tag != main_tag:
        mains = main_rows(main_tag, rows_by_set)
        for name, mrows in mains.items():
            for metric, direction in CFG["our_sets"]["compare_with_main"].items():
                ci = paired_ci(mrows, rows_by_set[name], metric, CFG["our_sets"]["bootstrap"] if not limit else 50)
                if ci is None:
                    continue
                worse = ci[0] > 0 if direction == "lower" else ci[1] < 0
                checks.append({"check": f"{name} {metric} vs {main_tag}", "ci95_diff": [round(x, 4) for x in ci],
                               "pass": not worse})
    if regr:  # tests/regression/real_mistakes.yaml: the owner's real mistakes
        # gate v3: no NEW regression - every case the main model gets right, the candidate must too (the main model
        # itself does not fix all of them yet: requiring all would block every candidate, sv1_D included)
        m_r = (main if main is not None else saved_sections(main_tag)).get("R") or {}
        m_failed = set(m_r.get("failed") or []) if m_r else set()
        new = sorted(set(regr["failed"]) - m_failed) if m_r else list(regr["failed"])
        checks.append({"check": f"regression real_mistakes (no case {main_tag} gets right may fail)",
                       "value": f"{regr['passed']}/{regr['checked']}", "failed_cases": regr["failed"],
                       "new_failures": new, "missing_audio": regr["missing"], "pass": not new,
                       **({"note": f"{main_tag} fails {sorted(m_failed)} too"} if m_failed else {}),
                       **({"pending": True} if not regr["checked"] else {})})
    deciding = [c_ for c_ in checks if not c_.get("info_only") and not c_.get("pending")]
    return {"pass": all(c_["pass"] for c_ in deciding), "checks": checks,
            "failed": [c_["check"] for c_ in deciding if not c_["pass"]],
            "info_only_failed": [c_["check"] for c_ in checks if c_.get("info_only") and not c_["pass"]],
            "pending": [c_["check"] for c_ in checks if c_.get("pending")]}


# ---------------------------------------------------------------- history
def data_mix(tag: str) -> dict:
    """Hours of training audio by label source, from the run's training manifest."""
    cfgs = sorted(p for p in (ROOT / "experiments").glob(f"*_{tag}/config.yaml"))
    if not cfgs:
        return {"base model": 0.0}
    c = yaml.safe_load(cfgs[-1].read_text(encoding="utf-8"))
    m = ROOT / c["data"]["out_dir"] / "train.jsonl"
    if not m.exists():
        return {}
    h = Counter()
    for r in read_manifest(m):
        h[r.get("label_source") or "unknown"] += r["duration"] / 3600
    return {k: round(v, 2) for k, v in sorted(h.items())}


def flatten(d: dict, prefix: str = "") -> dict:
    out = {}
    for k, v in d.items():
        key = f"{prefix}{k}"
        if isinstance(v, dict):
            out.update(flatten(v, key + "."))
        elif not isinstance(v, list):
            out[key] = v
    return out


def append_history(row: dict) -> None:
    rows = list(csv.DictReader(open(HISTORY, encoding="utf-8"))) if HISTORY.exists() else []
    rows.append({k: ("" if v is None else v) for k, v in row.items()})
    cols = []
    for r in rows:
        cols += [k for k in r if k not in cols]
    with open(HISTORY, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


# ---------------------------------------------------------------- benchmarks extraction (CPU)
def prepare_benchmarks() -> int:
    import tarfile
    kb = BENCH / "kathbath"
    for split, tar_name, tr_dir in (("test_known", "testkn_audio.tar", "test_known"),
                                    ("test_unknown", "testunk_audio.tar", "test")):
        dst = kb / "kannada" / split
        (dst / "audio").mkdir(parents=True, exist_ok=True)
        with tarfile.open(kb / "transcripts_n2w.tar") as t:
            m = t.getmember(f"kb_data_clean_m4a/kannada/{tr_dir}/transcription_n2w.txt")
            (dst / "transcription_n2w.txt").write_bytes(t.extractfile(m).read())
        if not (kb / tar_name).exists():
            print(f"{tar_name} missing")
            continue
        n = 0
        with tarfile.open(kb / tar_name) as t:
            for m in t:
                if "/kannada/" in m.name and m.isfile():
                    (dst / "audio" / Path(m.name).name).write_bytes(t.extractfile(m).read())
                    n += 1
        print(f"kathbath {split}: {n} Kannada audio files")
    from kanglish_stt.benchmarks import fleurs_kn, indictts_vistaar
    print(f"fleurs: {len(fleurs_kn())} clips")
    prepare_indictts_subset(exclude={normalise_official(r["text"]) for r in indictts_vistaar()})
    return 0


def benchmark_hashes() -> int:
    """Audio hash (scripts/audit_batch.audio_hash) of every benchmark clip -> data/work/locks/
    benchmark_audio_hashes.txt: the leakage guard refuses any training clip with the same audio."""
    from audit_batch import audio_hash
    from kanglish_stt.split_guard import BENCHMARK_HASHES, LOCK_DATA
    hashes, counts = set(), {}
    for name, loader in BENCHMARKS.items():
        rows = loader()
        for r in rows:
            hashes.add(audio_hash(Path(r["audio"])))
        counts[name] = len(rows)
    out = ROOT / LOCK_DATA / BENCHMARK_HASHES
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(sorted(hashes)) + "\n", encoding="utf-8")
    print(f"benchmark audio hashes: {len(hashes)} from {counts} -> {out.relative_to(ROOT)}")
    return 0


def prepare_indictts_subset(exclude: set, hours: float = 1.0, seed: int = 20261106) -> None:
    """Seeded ~1 h IndicTTS Kannada subset: both speakers equally, each sentence once, none of the Vistaar test
    sentences; 16 kHz WAV + manifest under data/external/benchmarks/indictts_kn/subset_1h/."""
    import io as io_
    import soundfile as sf
    import pyarrow.parquet as pq
    src = sorted((BENCH / "indictts_kn/data").glob("*.parquet"))
    if not src:
        print("indictts: no shards")
        return
    dst = BENCH / "indictts_kn/subset_1h"
    (dst / "wavs").mkdir(parents=True, exist_ok=True)
    cand = []
    for f in src:
        t = pq.read_table(f, columns=["text", "gender"]).to_pylist()
        cand += [(f, i, r["text"], {0: "female", 1: "male"}.get(r["gender"], str(r["gender"]))) for i, r in enumerate(t)]
    rng = random.Random(seed)
    rng.shuffle(cand)
    picked, seen, secs = [], set(exclude), {"female": 0.0, "male": 0.0}
    tables = {}
    for f, i, text, g in cand:
        key = normalise_official(text)
        if key in seen or secs.get(g, 1e9) >= hours * 3600 / 2:
            continue
        if f not in tables:
            tables[f] = pq.read_table(f, columns=["audio"])
        a = tables[f].column("audio")[i].as_py()
        x, sr = sf.read(io_.BytesIO(a["bytes"]), dtype="float32", always_2d=True)
        x16 = to_clean16k(x.mean(axis=1), sr)
        name = f"{Path(f).stem}_{i:05d}.wav"
        sf.write(dst / "wavs" / name, x16, 16000, subtype="PCM_16")
        picked.append({"id": f"indictts_subset_{Path(f).stem}_{i:05d}", "audio": f"wavs/{name}", "text": text,
                       "gender": g})
        seen.add(key)
        secs[g] += len(x16) / 16000
        if all(v >= hours * 3600 / 2 for v in secs.values()):
            break
    with open(dst / "manifest.jsonl", "w", encoding="utf-8", newline="\n") as fh:
        for r in picked:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"indictts subset: {len(picked)} clips, female {secs['female'] / 60:.1f} min, male {secs['male'] / 60:.1f} min")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model")
    ap.add_argument("--dry-run", action="store_true", help="fake model, a few clips per section (CPU)")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--sections", default="abc")
    ap.add_argument("--prepare-benchmarks", action="store_true")
    ap.add_argument("--promote")
    ap.add_argument("--resume-from-log", action="store_true",
                    help="reuse a finished run's A and C (from logs/gate_<model>.log) and B (cached outputs); "
                         "re-run calibration only (not logged), then the verdict")
    ap.add_argument("--benchmark-hashes", action="store_true")
    ap.add_argument("--indictts-subset", action="store_true")
    ap.add_argument("--rescore", metavar="MODEL", help="verdict on MODEL's saved results under the current rules "
                                                         "(no model, no GPU, nothing written)")
    args = ap.parse_args()
    if args.rescore:
        return rescore(args.rescore)
    if args.prepare_benchmarks:
        return prepare_benchmarks()
    if args.benchmark_hashes:
        return benchmark_hashes()
    if args.indictts_subset:
        from kanglish_stt.benchmarks import indictts_vistaar
        prepare_indictts_subset(exclude={normalise_official(r["text"]) for r in indictts_vistaar()})
        return 0
    if args.promote:
        rows = list(csv.DictReader(open(HISTORY, encoding="utf-8"))) if HISTORY.exists() else []
        ok = [r for r in rows if r["model"] == args.promote and r["verdict"] == "PASS"
              and r["gate_version"] == str(CFG["gate_version"])]
        if not ok:
            print(f"REFUSED: {args.promote} has no PASS row at gate version {CFG['gate_version']}")
            return 2
        p_ = ROOT / "configs/eval_gate.yaml"
        p_.write_text(re.sub(r"(?m)^main_model: .*$", f"main_model: {args.promote}", p_.read_text(encoding="utf-8")),
                      encoding="utf-8")
        print(f"main model -> {args.promote} (gate PASS {ok[-1]['date']})")
        return 0
    limit = args.limit or (3 if args.dry_run else None)
    for name, lock in load_locks().items():  # locked test sets never change
        assert manifest_digest(ROOT / lock["split_dir"]) == lock["manifest_sha256"], f"{name} changed since lock"
    tag = "fake" if args.dry_run else Path(args.model).stem
    p = Pipeline(args.model, args.dry_run)
    t0 = time.time()
    is_ref = tag == CFG["reference_model"]
    if args.resume_from_log:
        import ast
        log = (ROOT / "logs" / f"gate_{tag}.log").read_text(encoding="utf-8", errors="ignore").splitlines()
        a, c = {}, {}
        for line in log:
            m = re.match(r"\s+A (\S+): (\{.*\})\s*$", line)
            if m:
                a[m.group(1)] = ast.literal_eval(m.group(2))
            m = re.match(r"\s+C (hallucination|noise|latency) (\{.*\})\s*$", line)
            if m:
                c[m.group(1)] = ast.literal_eval(m.group(2))
        if set(c) != {"hallucination", "noise", "latency"} or not a:
            raise SystemExit(f"REFUSED: logs/gate_{tag}.log has no finished A/C results (C: {sorted(c)})")
        b, rows_by_set = section_b(p, tag, limit, cached=True)
        refs = {e["id"]: e for e in read_manifest(ROOT / load_locks()["test_v2_meta"]["split_dir"] / "test_tel.jsonl")}
        c["calibration"] = calibration(p, rows_by_set.get("test_v2_meta", [])[: (limit or 80)], refs)  # GPU, 80 clips
        print(f"  resumed from log: A {len(a)} benchmarks, C {sorted(c)}", flush=True)
    else:
        a = section_a(p, is_ref, limit) if "a" in args.sections else {}
        b, rows_by_set = section_b(p, tag, limit) if "b" in args.sections else ({}, {})
        c = section_c(p, rows_by_set, limit) if "c" in args.sections and rows_by_set else {}
    from kanglish_stt.regression import run as run_regression
    r = run_regression(lambda x, sr: p.transcribe(x, sr)["text"]) if not args.dry_run else None
    if r:
        print(f"  R regression real_mistakes: {r['passed']}/{r['checked']} passed, failed {r['failed']}, "
              f"missing audio {r['missing']}", flush=True)
    ref_file = sorted((ROOT / "experiments").glob(f"*_gate_{CFG['reference_model']}.json"))
    reference = a if is_ref else (json.loads(ref_file[-1].read_text(encoding="utf-8"))["A"] if ref_file else None)
    v = verdict(tag, a, b, c, rows_by_set, reference, limit, r)
    result = {"model": tag, "version": getattr(p.rec, "version", "?"), "device": p.device,
              "gate_version": CFG["gate_version"],
              "date": datetime.now().isoformat(timespec="seconds"), "data_mix_hours": data_mix(tag),
              "A": a, "B": b, "C": c, "R": {k: v_ for k, v_ in (r or {}).items() if k != "results"}
              | {"results": [{k: v_ for k, v_ in x.items() if k != "text"} for x in (r or {}).get("results", [])]},
              "verdict": v, "minutes": round((time.time() - t0) / 60, 1),
              "network_attempts": len(network_audit.attempts)}
    if args.dry_run:  # saved apart from real results (data/work/eval/gate/dryrun/), never in the history
        d = CACHE / "dryrun"
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{date.today().isoformat()}_gate_fake.json").write_text(json.dumps(result, indent=1, default=str),
                                                                       encoding="utf-8")
        print(json.dumps({"verdict": v["pass"], "failed": v["failed"]}, indent=1))
        return 0
    out = ROOT / "experiments" / f"{date.today().isoformat()}_gate_{tag}.json"
    out.write_text(json.dumps(result, indent=1, default=str), encoding="utf-8")
    append_history({"date": result["date"], "model": tag, "version": result["version"],
                    "gate_version": CFG["gate_version"], "verdict": "PASS" if v["pass"] else "FAIL",
                    "failed": "; ".join(v["failed"]),
                    "data_mix": json.dumps(result["data_mix_hours"]),
                    **flatten({"A": a, "B": {k: {kk: vv for kk, vv in x.items()} for k, x in b.items()}, "C": c})})
    print(f"{tag}: {'PASS' if v['pass'] else 'FAIL'}; failed: {v['failed']}; saved {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
