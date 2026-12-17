"""Re-score saved hypotheses split by whether the reference SENTENCE also appears in the training labels.

    .venv\\Scripts\\python.exe scripts\\bench\\score_seen_unseen.py --test-set test_v2_meta --tags meta_sravaani1 meta_sv1_A ...

Why: every conversation reads the same role-play script, so ~41% of customer test references are word for word a
training label (scripts/bench/check_text_overlap.py). A fine-tuned model can partly recall those sentences, so the whole-set
gain is optimistic. "unseen" = references whose normalised text is NOT a training label: the fair comparison.
Same scorer and back-transliteration as eval_model.py's "+backtranslit". Uses the saved hypotheses
(data/work/eval/<tag>/tel.hyps.jsonl); no model is run. Numbers only -> experiments/<date>_seen_unseen_<test set>.json.
"""
import argparse
import difflib
import json
import random
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from kanglish_stt.backtranslit import BackTransliterator  # noqa: E402
from kanglish_stt.manifest import read_manifest  # noqa: E402
from kanglish_stt.scoring import aggregate, normalise, score_pair  # noqa: E402
from kanglish_stt.split_guard import load_locks  # noqa: E402

NEAR = 0.85


def near_duplicate(t: str, labels: set) -> bool:
    """Some label is the same sentence up to small edits: difflib ratio >= NEAR on the normalised text
    (quick length / quick_ratio filters first, both upper bounds of ratio)."""
    for lab in labels:
        if 2 * min(len(t), len(lab)) / max(len(t) + len(lab), 1) < NEAR:
            continue
        sm = difflib.SequenceMatcher(None, t, lab, autojunk=False)
        if sm.quick_ratio() >= NEAR and sm.ratio() >= NEAR:
            return True
    return False


KEEP = ["english_word_accuracy_latin", "cer_names_either_script", "cer", "name_accuracy_either_script",
        "number_accuracy", "loan_term_accuracy", "want_dont_accuracy", "want_dont_flips", "want_dont_missed",
        "want_dont_in_refs"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--test-set", required=True, choices=["test_v2_meta", "test_v2_script"])
    ap.add_argument("--tags", nargs="+", required=True)
    ap.add_argument("--train", default="data/work/manifests/auto_v1/train_tel.jsonl")
    ap.add_argument("--dev", default="data/work/manifests/auto_v1/dev_tel.jsonl",
                    help="dev labels count as seen too: dev chose the checkpoint")
    ap.add_argument("--variant", default="tel")
    ap.add_argument("--bt-rule", choices=["current", "previous", "none"], default="current",
                    help="previous = the rule before 2026-11-04 (word by word, no strong-match test); current = configs")
    ap.add_argument("--name", help="output file name suffix (default: the test set)")
    args = ap.parse_args()
    train_text = {normalise(r["text"]) for m in (args.train, args.dev) for r in read_manifest(ROOT / m)}
    lock = load_locks()[args.test_set]
    refs = read_manifest(ROOT / lock["split_dir"] / f"test_{args.variant}.jsonl")
    seen, how = {}, {"exact": 0, "near": 0}
    for e in refs:
        t = normalise(e["text"])
        if t in train_text:
            seen[e["id"]] = True
            how["exact"] += 1
        else:
            seen[e["id"]] = near_duplicate(t, train_text)
            how["near"] += seen[e["id"]]
    bt = BackTransliterator.from_config()
    if args.bt_rule == "previous":  # word by word, every match that passes min_sim / margin (no strong-match test)
        bt.max_english_share, bt.max_run = 1.0, 0
        bt.strong_sim = bt.strong_margin = bt.strong_zipf = 0.0
    if args.bt_rule == "none":  # the model's own text (only the scorer's normalisation)
        bt.convert = lambda t: (t, 0)
    count = {f"{s}/{side}": sum(1 for e in refs if e["side"] == side and seen[e["id"]] == (s == "seen"))
             for s in ("seen", "unseen") for side in ("C", "A")}
    out = {"test_set": args.test_set, "variant": args.variant, "bt_rule": args.bt_rule, "train_manifest": args.train, "dev_manifest": args.dev,
           "near_duplicate_ratio": NEAR, "seen_by": how, "clips": count, "tags": {}}
    hyps_all = {}
    for tag in args.tags:
        hyps = {json.loads(l)["id"]: json.loads(l)["hyp"]
                for l in open(ROOT / "data/work/eval" / tag / f"{args.variant}.hyps.jsonl", encoding="utf-8")}
        hyps_all[tag] = hyps
        res = {}
        for subset in ("unseen", "seen", "all"):
            for side in ("C", "A"):
                rows = [score_pair(e["text"], bt.convert(hyps[e["id"]])[0]) for e in refs
                        if e["side"] == side and (subset == "all" or seen[e["id"]] == (subset == "seen"))]
                a = aggregate(rows)
                res[f"{subset}/{side}"] = {"clips": len(rows), **{k: a[k] for k in KEEP}}
        out["tags"][tag] = res
    # paired bootstrap (resample whole conversations, same sample for both models): 95% interval of the difference
    # fine-tuned minus FIRST tag (the untouched baseline), on the never-seen customer clips: the headline
    base = args.tags[0]
    unseen_c = [e for e in refs if e["side"] == "C" and not seen[e["id"]]]
    rows_by = {tag: [score_pair(e["text"], bt.convert(h[e["id"]])[0]) for e in unseen_c]
               for tag, h in hyps_all.items()}
    convs = sorted({e["conversation"] for e in unseen_c})
    idx_by_conv = {c: [i for i, e in enumerate(unseen_c) if e["conversation"] == c] for c in convs}
    rng = random.Random(0)
    out["paired_diff_unseen_C"] = {}
    for tag in args.tags[1:]:
        res = {}
        for m in ("english_word_accuracy_latin", "cer_names_either_script", "cer"):
            diffs = []
            for _ in range(2000):
                idx = [i for c in (rng.choice(convs) for _ in convs) for i in idx_by_conv[c]]
                a, b = aggregate([rows_by[base][i] for i in idx])[m], aggregate([rows_by[tag][i] for i in idx])[m]
                if a is not None and b is not None:
                    diffs.append(b - a)
            diffs.sort()
            point = aggregate(rows_by[tag])[m] - aggregate(rows_by[base])[m]
            res[m] = {"diff": round(point, 4), "ci95": [round(diffs[int(0.025 * len(diffs))], 4),
                                                        round(diffs[int(0.975 * len(diffs)) - 1], 4)]}
        out["paired_diff_unseen_C"][tag] = res
        print(f"  never-seen customer clips, {tag} minus {base} (paired bootstrap by conversation, {len(convs)} "
              f"conversations): " + "; ".join(f"{m} {v['diff']:+.4f} [{v['ci95'][0]:+.4f}, {v['ci95'][1]:+.4f}]"
                                               for m, v in res.items()))
    exp = ROOT / "experiments"
    (exp / f"{date.today().isoformat()}_seen_unseen_{args.name or args.test_set}.json").write_text(json.dumps(out, indent=1),
                                                                                    encoding="utf-8")
    print(f"{args.test_set} {args.variant}: clips {count} (seen by exact {how['exact']}, near-duplicate {how['near']})")
    for side in ("C", "A"):
        for subset in ("unseen", "seen"):
            for tag, res in out["tags"].items():
                a = res[f"{subset}/{side}"]
                print(f"  {side} {subset:6} {tag:24} n={a['clips']:3}  En-Latin {a['english_word_accuracy_latin']}  "
                      f"CER {a['cer']}  CER-names {a['cer_names_either_script']}  want/dont {a['want_dont_accuracy']} "
                      f"(flips {a['want_dont_flips']}, missed {a['want_dont_missed']} of {a['want_dont_in_refs']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
