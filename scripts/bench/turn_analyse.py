"""Fast end of turn, stage 2 (CPU): text-completeness classifier, turn detector, candidate / end-of-turn policy sweep.

    .venv\\Scripts\\python.exe -X utf8 scripts\\bench\\turn_analyse.py          (after scripts\\bench\\turn_study.py collect)

1. Text-completeness classifier (data-driven, no word lists): positives = whole turns of our training labels and
   role-play script lines (dev and test references excluded); negatives = the same turns cut at an earlier word.
   Features: character n-grams (1-5, word-bounded) of the last three words. Logistic regression.
   -> data/work/turns/text_eot.joblib (git-ignored: built from transcripts)
2. Turn detector: logistic model on [text-completeness of the text so far, energy fall, pitch fall, log(silence so
   far)], fitted on the TRAIN pauses (every pause, at every 10 ms checkpoint it reached; label = it was the turn's end).
   Variants compared on dev: silence only, + text, + audio, + both. -> data/work/turns/turn_detector.joblib
3. Policy per candidate silence S (80 / 100 / 120 / 150 ms):
     final_candidate at S of silence: text from the decode started at pause onset (speculative), so its latency from
       the end of speech is max(S, 10 ms detection + decode time)
     end_of_turn at the first 10 ms checkpoint t >= S where p(end | features, t) >= threshold, else at the fallback
       silence L (400 / 600 / 800 / 1000 ms); speech before that -> candidate_cancelled (merged into the next final)
     wrong early cut = end_of_turn fired at a pause INSIDE a turn (cannot be undone)
   (threshold, L) per S chosen on dev_conversations: the lowest end-of-turn p90 with <= 2% wrong cuts; reported on
   test_new_speakers. Baseline: today's fixed 400 ms silence.
4. Partials: GPU cost per stream at 150 / 200 / 300 ms intervals, from the measured decode times.
Numbers only -> experiments/<today>_turn_latency/report.json.
"""
import json
import re
import sys
import unicodedata
from datetime import date
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

TURNS = ROOT / "data/work/turns"
SILENCES = [80, 100, 120, 150]
FALLBACK_MS = 400              # today's fixed silence (the baseline)
FALLBACKS = [400, 600, 800, 1000]  # with a detector, the silence limit may be longer
CHECK_MS = 10
DETECT_MS = 10           # pause onset is seen one 10 ms frame after the last speech frame
DECODE_BUDGET_MS = 60    # the speculative decode starts at S - 60 ms of silence (decode p90 ~56 ms): tiny gaps
                         # between words never trigger a decode, and the text is still ready at S


def spec_start(s_ms):
    return max(DETECT_MS, s_ms - DECODE_BUDGET_MS)
MAX_WRONG_PCT = 2.0
PUNCT = re.compile(r"[.,?!;:\"'()\[\]…]")


def norm(t: str) -> str:
    return " ".join(PUNCT.sub(" ", unicodedata.normalize("NFC", t or "").lower()).split())


def ending(t: str) -> str:
    w = norm(t).split()
    return "<s> " + " ".join(w[-3:]) + " </s>" if w else "<empty>"


def load(name):
    return [json.loads(l) for l in open(TURNS / f"pauses_{name}.jsonl", encoding="utf-8")]


# ---------------------------------------------------------------- 1. text completeness
def text_corpus():
    from kanglish_stt.manifest import read_manifest
    from kanglish_stt.split_guard import load_locks
    held = set()
    for lock in load_locks().values():
        held |= {norm(e["text"]) for e in read_manifest(ROOT / lock["split_dir"] / "test_tel.jsonl")}
    for d in ("data/work/manifests/auto_v2/dev_script_tel.jsonl", "data/work/manifests/external/dev_natural_kn_tel.jsonl"):
        held |= {norm(e["text"]) for e in read_manifest(ROOT / d)}
    texts = {norm(json.loads(l)["text"]) for l in open(ROOT / "data/work/manifests/auto_v6/train_tel.jsonl", encoding="utf-8")}
    texts |= {norm(json.loads(l)["text"]) for l in open(ROOT / "data/work/transcripts/lines.jsonl", encoding="utf-8")}
    return sorted(t for t in texts - held if t)


def train_text_model():
    import joblib
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    rng = np.random.default_rng(20261113)
    docs, y = [], []
    for t in text_corpus():
        w = t.split()
        docs.append(ending(t)), y.append(1)
        if len(w) >= 2:
            for k in rng.choice(np.arange(1, len(w)), size=min(2, len(w) - 1), replace=False):
                docs.append(ending(" ".join(w[:k]))), y.append(0)
    m = make_pipeline(TfidfVectorizer(analyzer="char_wb", ngram_range=(1, 5), min_df=2, sublinear_tf=True),
                      LogisticRegression(C=4.0, max_iter=2000, class_weight="balanced"))
    m.fit(docs, y)
    joblib.dump(m, TURNS / "text_eot.joblib")
    return m, {"texts": int(sum(y)), "prefix_negatives": int(len(y) - sum(y))}


# ---------------------------------------------------------------- 2. detector
FEATURES = {"silence": ["log_t"], "silence+text": ["log_t", "text_p"], "silence+audio": ["log_t", "energy", "pitch"],
            "silence+text+audio": ["log_t", "text_p", "energy", "pitch"]}


def feat(p, t_ms):
    return {"log_t": np.log(t_ms), "text_p": p["text_p"], "energy": p["energy_drop"], "pitch": p["pitch_drop"]}


def checkpoints(p, upto=max(FALLBACKS)):
    last = upto if p["final"] else min(p["pause_ms"], upto)
    return range(min(SILENCES), last + 1, CHECK_MS)


def fit_detector(train, cols):
    from sklearn.linear_model import LogisticRegression
    X, y = [], []
    for p in train:
        for t in checkpoints(p):
            f = feat(p, t)
            X.append([f[c] for c in cols]), y.append(int(p["final"]))
    return LogisticRegression(max_iter=2000, class_weight="balanced").fit(np.array(X), np.array(y))


def turns_of(pauses):
    """Turns whose end was seen (a final pause); the others (no speech found, or the padding read as speech) are
    counted apart."""
    by = {}
    for p in pauses:
        by.setdefault(p["id"], []).append(p)
    return [sorted(v, key=lambda p: p["pause"]) for v in by.values() if any(p["final"] for p in v)]


def simulate(turns, model, cols, s_ms, thr, fb=FALLBACK_MS):
    """One policy over all turns -> metrics."""
    cand_lat, eot_lat, wrong, cancelled_turns, n_cand_internal, n_cancel = [], [], 0, 0, 0, 0
    for ps in turns:
        cut = cancelled = False
        for p in ps:
            if not p["final"]:
                if p["pause_ms"] < s_ms:
                    continue
                n_cand_internal += 1
                ts = [t for t in range(s_ms, min(p["pause_ms"], fb) + 1, CHECK_MS)]
                fired = p["pause_ms"] >= fb or any(prob(model, cols, p, t) >= thr for t in ts)
                if fired:
                    cut = True
                    break
                n_cancel += 1
                cancelled = True
            else:
                cand_lat.append(max(s_ms, spec_start(s_ms) + p["decode_ms"]))
                t_eot = next((t for t in range(s_ms, fb + 1, CHECK_MS) if prob(model, cols, p, t) >= thr), fb)
                eot_lat.append(max(t_eot, spec_start(s_ms) + p["decode_ms"]))
        wrong += cut
        cancelled_turns += cancelled
    n = len(turns)
    pct = lambda a, f: round(float(np.percentile(a, f)), 1) if a else None  # noqa: E731
    return {"turns": n, "candidate_ms_p50": pct(cand_lat, 50), "candidate_ms_p90": pct(cand_lat, 90),
            "wrong_cut_pct": round(100 * wrong / n, 2), "turns_with_cancelled_candidate_pct": round(100 * cancelled_turns / n, 2),
            "internal_candidates": n_cand_internal,
            "cancelled_pct_of_internal_candidates": round(100 * n_cancel / n_cand_internal, 1) if n_cand_internal else 0.0,
            "end_of_turn_ms_p50": pct(eot_lat, 50), "end_of_turn_ms_p90": pct(eot_lat, 90)}


_cache = {}


def prob(model, cols, p, t):
    if model is None:
        return 0.0
    key = (id(model), id(p), t)
    if key not in _cache:
        f = feat(p, t)
        _cache[key] = float(model.predict_proba(np.array([[f[c] for c in cols]]))[0, 1])
    return _cache[key]


def baseline(turns, sil_ms=FALLBACK_MS):
    wrong = sum(any(not p["final"] and p["pause_ms"] >= sil_ms for p in ps) for ps in turns)
    dec = [p["decode_ms"] for ps in turns for p in ps if p["final"]]
    lat = [sil_ms + 10 + d for d in dec]  # today: decode starts after the silence limit
    return {"turns": len(turns), "end_of_turn_ms": sil_ms, "text_ms_p50": round(float(np.percentile(lat, 50)), 1),
            "text_ms_p90": round(float(np.percentile(lat, 90)), 1), "wrong_cut_pct": round(100 * wrong / len(turns), 2)}


def main() -> int:
    import joblib
    from sklearn.metrics import roc_auc_score
    sets = {k: load(k) for k in ("train", "dev_conversations", "test_new_speakers")}
    text_model, tinfo = train_text_model()
    for ps in sets.values():
        probs = text_model.predict_proba([ending(p["text"]) for p in ps])[:, 1]
        for p, q in zip(ps, probs):
            p["text_p"] = float(q)
    out = {"text_classifier": tinfo, "auc_final_vs_inside_pause": {}, "detector_variants_dev": {}, "sets": {}}
    for k, ps in sets.items():
        y = [int(p["final"]) for p in ps]
        out["auc_final_vs_inside_pause"][k] = {
            "text": round(roc_auc_score(y, [p["text_p"] for p in ps]), 3),
            "energy_fall": round(roc_auc_score(y, [-p["energy_drop"] for p in ps]), 3),
            "pitch_fall": round(roc_auc_score(y, [-p["pitch_drop"] for p in ps]), 3)}
    dev_turns = turns_of(sets["dev_conversations"])
    test_turns = turns_of(sets["test_new_speakers"])
    models = {v: fit_detector(sets["train"], cols) for v, cols in FEATURES.items()}
    grid = [round(x, 2) for x in np.arange(0.50, 0.995, 0.02)]
    best = {}
    for v, cols in FEATURES.items():
        rows = {}
        for s in SILENCES:
            ok = [((thr, fb), simulate(dev_turns, models[v], cols, s, thr, fb)) for thr in grid for fb in FALLBACKS]
            ok = [(k, r) for k, r in ok if r["wrong_cut_pct"] <= MAX_WRONG_PCT]
            if not ok:
                rows[s] = None
                continue
            (thr, fb), r = min(ok, key=lambda x: (x[1]["end_of_turn_ms_p90"], x[1]["end_of_turn_ms_p50"], -x[0][0]))
            rows[s] = {"threshold": thr, "fallback_ms": fb, **r}
        out["detector_variants_dev"][v] = rows
        best[v] = rows
        print(v, json.dumps(rows), flush=True)
    for name, turns in (("dev_conversations", dev_turns), ("test_new_speakers", test_turns)):
        res = {"baseline_400ms_silence": baseline(turns),
               **{f"baseline_{fb}ms_silence": baseline(turns, fb) for fb in FALLBACKS[1:]},
               "silence_curve": {fb: baseline(turns, fb) for fb in range(400, 625, 25)},
               "candidate_plus_silence": {s: {fb: simulate(turns, None, [], s, 2.0, fb) for fb in (400, 425, 450, 475, 500)}
                                          for s in SILENCES}}
        for v, cols in FEATURES.items():
            res[v] = {s: ({"threshold": best[v][s]["threshold"], "fallback_ms": best[v][s]["fallback_ms"],
                           **simulate(turns, models[v], cols, s, best[v][s]["threshold"], best[v][s]["fallback_ms"])}
                          if best[v][s] else None) for s in SILENCES}
        out["sets"][name] = res
    joblib.dump({"variants": models, "features": FEATURES}, TURNS / "turn_detector.joblib")
    # 4. partial cost: decode time vs audio length
    dec = [(p["prefix_s"], p["decode_ms"]) for ps in sets.values() for p in ps]
    xs, ys = np.array([d[0] for d in dec]), np.array([d[1] for d in dec])
    b, a = np.polyfit(xs, ys, 1)
    mean_len = float(np.mean([p["prefix_s"] for p in sets["test_new_speakers"] if p["final"]]))
    out["decode_ms"] = {"p50": round(float(np.median(ys)), 1), "p90": round(float(np.percentile(ys, 90)), 1),
                        "fit_ms": f"{a:.1f} + {b:.1f} x audio_seconds", "n": len(ys)}
    out["partials_gpu_share_per_stream"] = {
        f"{i}ms": round(float(np.mean([(a + b * l) / i for l in np.arange(0.2, max(0.4, 2 * mean_len), 0.1)])), 3)
        for i in (150, 200, 300)}
    out["demo_sessions"] = "0 saved; demo sessions keep no audio, so they cannot be replayed"
    od = ROOT / f"experiments/{date.today().isoformat()}_turn_latency"
    od.mkdir(parents=True, exist_ok=True)
    (od / "report.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("auc_final_vs_inside_pause", "decode_ms", "partials_gpu_share_per_stream")}, indent=1))
    for name, res in out["sets"].items():
        print(name, json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]):   # answer --help without doing any work (tests/unit/test_script_help_safety.py)
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
