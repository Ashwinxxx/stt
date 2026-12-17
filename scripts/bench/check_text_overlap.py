"""How much of a locked test set's reference TEXT also appears in the training labels.

    .venv\\Scripts\\python.exe scripts\\bench\\check_text_overlap.py [--train data/work/manifests/auto_v1/train_tel.jsonl]

The leakage guard (split_guard) keeps test AUDIO, clips and conversations out of training. It cannot keep out the
role-play script's SENTENCES: every conversation reads from the same script, so a test reference can be word for word
a training label recorded by someone else. A model fine-tuned on those labels can then partly recall the sentence
instead of hearing it, and test scores after fine-tuning are optimistic by that much. This measures it:
  exact      test references whose normalised text equals some training label
  5-gram     share of each test reference's 5-word runs found in training labels (mean over clips)
Per test set and side (C / A). Numbers only -> experiments/<date>_text_overlap/overlap.json (no text written).
"""
import argparse
import json
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from kanglish_stt.manifest import read_manifest  # noqa: E402
from kanglish_stt.scoring import normalise  # noqa: E402
from kanglish_stt.split_guard import load_locks  # noqa: E402

N = 5


def grams(words: list[str]) -> set:
    return {tuple(words[i:i + N]) for i in range(len(words) - N + 1)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", default="data/work/manifests/auto_v1/train_tel.jsonl",
                    help="training manifest (Latin-script labels; the Kannada-script copies have the same rows)")
    args = ap.parse_args()
    train = read_manifest(ROOT / args.train)
    train_text = {normalise(r["text"]) for r in train}
    train_grams = set().union(*(grams(t.split()) for t in train_text))
    out = {"train_manifest": args.train, "train_labels": len(train), "ngram": N, "test_sets": {}}
    for name in ("test_v2_meta", "test_v2_script"):
        lock = load_locks()[name]
        refs = read_manifest(ROOT / lock["split_dir"] / "test_tel.jsonl")
        by = defaultdict(lambda: {"clips": 0, "exact": 0, "gram_cover": []})
        for e in refs:
            t = normalise(e["text"])
            g = grams(t.split())
            for side in (e["side"], "all"):
                b = by[side]
                b["clips"] += 1
                b["exact"] += t in train_text
                if g:
                    b["gram_cover"].append(len(g & train_grams) / len(g))
        out["test_sets"][name] = {side: {"clips": b["clips"], "exact_in_train": b["exact"],
                                         "exact_share": round(b["exact"] / b["clips"], 3),
                                         "mean_5gram_coverage": round(sum(b["gram_cover"]) / len(b["gram_cover"]), 3)
                                         if b["gram_cover"] else None}
                                  for side, b in sorted(by.items())}
    exp = ROOT / "experiments" / f"{date.today().isoformat()}_text_overlap"
    exp.mkdir(parents=True, exist_ok=True)
    (exp / "overlap.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    for name, sides in out["test_sets"].items():
        for side, v in sides.items():
            print(f"{name:15} {side:4} clips {v['clips']:4}  exact sentence in train labels {v['exact_in_train']:4} "
                  f"({v['exact_share']:.0%})  mean 5-gram coverage {v['mean_5gram_coverage']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
