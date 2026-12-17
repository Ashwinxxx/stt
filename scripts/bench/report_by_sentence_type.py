"""Kannada-only vs English-only vs mixed sentences: did fine-tuning make pure Kannada worse?

    .venv\\Scripts\\python.exe scripts\\bench\\report_by_sentence_type.py

Sentence type from the REFERENCE (names, which the script writes in Latin, are neutral):
  kannada  every other word is Kannada script      english  every other word is Latin      mixed  both
Models, from saved hypotheses of the locked test sets (8 kHz copies): untouched SraVaani-1.0 (raw and + back-translit),
sv1_A / sv1_A2 / sv1_B (main pipeline: place names + back-translit). (IndicConformer columns removed 2026-11-21: STT is sv1_D only.)
Metrics per type: CER names-either, KANNADA WORD ACCURACY (Kannada reference words, aligned by sound, written exactly
the same after normalisation; strict), Kannada kept in Kannada script, English-in-Latin. All clips and never-seen clips
(reference not a train/dev label or near-duplicate, as scripts/bench/score_seen_unseen.py, largest training set).
Paired bootstrap by conversation of each fine-tuned model minus untouched SraVaani-1.0 + back-translit on Kannada-only
sentences. Numbers -> experiments/<date>_sentence_type.json (no text).
"""
import json
import random
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _d in ("run", "bench", "data", "train", "ops", "tools"):   # scripts import each other across folders
    sys.path.insert(0, str(ROOT / "scripts" / _d))
sys.path.insert(0, str(ROOT / "src"))

from kanglish_stt.backtranslit import BackTransliterator  # noqa: E402
from kanglish_stt.cleanup import script_of  # noqa: E402
from kanglish_stt.manifest import read_manifest  # noqa: E402
from kanglish_stt.placefix import correct  # noqa: E402
from kanglish_stt.scoring import aggregate, is_name, normalise, score_pair  # noqa: E402
from kanglish_stt.spoken import _core, align  # noqa: E402
from kanglish_stt.split_guard import load_locks  # noqa: E402
from score_seen_unseen import near_duplicate  # noqa: E402

SETS = {"test_v2_meta": {"untouched": "meta_sravaani1", "sv1_A": "meta_sv1_A", "sv1_A2": "meta_sv1_A2",
                         "sv1_B": "meta_sv1_B"},
        "test_v2_script": {"untouched": "baseline_sravaani1", "sv1_A": "script_sv1_A", "sv1_A2": "script_sv1_A2",
                           "sv1_B": "script_sv1_B"}}
TYPES = ("kannada", "english", "mixed")


def is_kn(w: str) -> bool:
    c = _core(w)
    return bool(c) and any(script_of(ch) == "kannada" for ch in c) and not re.search("[A-Za-z]", c)


def sentence_type(ref: str) -> str:
    words = [w for w in ref.split() if _core(w) and not is_name(_core(w)) and not _core(w).isdigit()]
    kn = sum(is_kn(w) for w in words)
    en = sum(bool(re.search("[A-Za-z]", _core(w))) for w in words)
    return "kannada" if en == 0 and kn else "english" if kn == 0 and en else "mixed"


def kn_words(ref: str, hyp: str) -> tuple[int, int]:
    """(Kannada reference words, how many the hypothesis has exactly, by sound-alignment)."""
    rw, hw = ref.split(), hyp.split()
    idx = [i for i, w in enumerate(rw) if is_kn(w)]
    if not idx:
        return 0, 0
    pairs = dict(align(rw, hw))
    hit = sum(1 for i in idx if i in pairs and normalise(_core(rw[i])) == normalise(_core(hw[pairs[i]])))
    return len(idx), hit


def metrics(rows):
    a = aggregate([r["s"] for r in rows])
    n_kn, hit = sum(r["kn"][0] for r in rows), sum(r["kn"][1] for r in rows)
    return {"clips": len(rows), "cer_names_either": a["cer_names_either_script"],
            "kannada_word_accuracy": round(hit / n_kn, 4) if n_kn else None, "kannada_words": n_kn,
            "kannada_kept": a["kannada_kept"], "kannada_latinised_words": a["kannada_latinised_words"],
            "english_latin": a["english_word_accuracy_latin"]}


def paired(base, other, convs, metric, n=2000):
    cs = sorted(set(convs))
    idx = {c: [i for i, x in enumerate(convs) if x == c] for c in cs}
    rng = random.Random(0)
    diffs = []
    for _ in range(n):
        ii = [i for c in (rng.choice(cs) for _ in cs) for i in idx[c]]
        a, b = metrics([base[i] for i in ii])[metric], metrics([other[i] for i in ii])[metric]
        if a is not None and b is not None:
            diffs.append(b - a)
    diffs.sort()
    point = metrics(other)[metric] - metrics(base)[metric]
    return {"diff": round(point, 4), "ci95": [round(diffs[int(0.025 * len(diffs))], 4),
                                              round(diffs[int(0.975 * len(diffs)) - 1], 4)]}


def main() -> int:
    bt = BackTransliterator.from_config()
    pipelines = {
        "untouched raw": ("untouched", lambda h: h),
        "untouched + back-translit": ("untouched", lambda h: bt.convert(h)[0]),
        "sv1_A (main pipeline)": ("sv1_A", lambda h: bt.convert(correct(h)[0])[0]),
        "sv1_A2 (main pipeline)": ("sv1_A2", lambda h: bt.convert(correct(h)[0])[0]),
        "sv1_B (main pipeline)": ("sv1_B", lambda h: bt.convert(correct(h)[0])[0]),
    }
    train_text = {normalise(r["text"]) for m in ("auto_v2/train_script_pseudo_tel.jsonl", "auto_v2/dev_script_tel.jsonl")
                  for r in read_manifest(ROOT / "data/work/manifests" / m)}
    out = {"sentence_types": {}, "results": {}}
    for test_set, tags in SETS.items():
        refs = read_manifest(ROOT / load_locks()[test_set]["split_dir"] / "test_tel.jsonl")
        types = [sentence_type(e["text"]) for e in refs]
        seen = [normalise(e["text"]) in train_text or near_duplicate(normalise(e["text"]), train_text) for e in refs]
        out["sentence_types"][test_set] = {t: {"all": types.count(t),
                                               "never_seen": sum(1 for x, s in zip(types, seen) if x == t and not s)}
                                           for t in TYPES}
        res, rows_by = {}, {}
        for name, (model, fn) in pipelines.items():
            f = ROOT / "data/work/eval" / tags[model] / "tel.hyps.jsonl"
            hyps = {json.loads(l)["id"]: json.loads(l)["hyp"] for l in open(f, encoding="utf-8")}
            rows = []
            for e in refs:
                h = fn(hyps[e["id"]])
                rows.append({"s": score_pair(e["text"], h), "kn": kn_words(e["text"], h)})
            rows_by[name] = rows
            res[name] = {f"{t}/{sub}": metrics([r for r, x, s in zip(rows, types, seen)
                                                 if x == t and (sub == "all" or not s)])
                         for t in TYPES for sub in ("all", "never_seen")}
        kn_idx = [i for i, t in enumerate(types) if t == "kannada"]
        convs = [refs[i]["conversation"] for i in kn_idx]
        base = [rows_by["untouched + back-translit"][i] for i in kn_idx]
        res["paired_kannada_only_vs_untouched_bt"] = {
            name: {m: paired(base, [rows_by[name][i] for i in kn_idx], convs, m)
                   for m in ("cer_names_either", "kannada_word_accuracy")}
            for name in ("sv1_A (main pipeline)", "sv1_A2 (main pipeline)", "sv1_B (main pipeline)")}
        out["results"][test_set] = res
    exp = ROOT / "experiments" / f"{date.today().isoformat()}_sentence_type.json"
    exp.write_text(json.dumps(out, indent=1), encoding="utf-8")
    for test_set, res in out["results"].items():
        print(f"== {test_set}: sentence types {out['sentence_types'][test_set]}")
        for t in TYPES:
            for sub in ("all", "never_seen"):
                print(f"  -- {t} / {sub}")
                for name, r in res.items():
                    if name.startswith("paired"):
                        continue
                    m = r[f"{t}/{sub}"]
                    if not m["clips"]:
                        continue
                    print(f"    {name:32} n={m['clips']:3} CERne {m['cer_names_either']}  Kn-word acc "
                          f"{m['kannada_word_accuracy']} ({m['kannada_words']})  Kn kept {m['kannada_kept']}  "
                          f"Kn->Latin {m['kannada_latinised_words']}  En-Latin {m['english_latin']}")
        for name, d in res["paired_kannada_only_vs_untouched_bt"].items():
            print(f"  Kannada-only, {name} minus untouched + back-translit: " + "; ".join(
                f"{m} {v['diff']:+.4f} [{v['ci95'][0]:+.4f}, {v['ci95'][1]:+.4f}]" for m, v in d.items()))
    print(f"saved {exp}")
    return 0


if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]):   # answer --help without doing any work (tests/unit/test_script_help_safety.py)
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
