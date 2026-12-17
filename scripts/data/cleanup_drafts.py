"""Run the automatic script clean-up (kanglish_stt.cleanup) over a model's drafts.

    .venv\\Scripts\\python.exe scripts\\data\\cleanup_drafts.py --model sravaani

Reads data/work/drafts/<model>/{train,dev}.jsonl, writes {train,dev}.clean.jsonl:
  {"clip_id", "status": pass|fixed|rejected, "text", "reasons", "fixes", "model", "model_version"}
Prints counts per split and side, rejection reasons and the most common conversions. No transcript text.
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from kanglish_stt.cleanup import clean  # noqa: E402
from kanglish_stt.manifest import read_manifest  # noqa: E402
from kanglish_stt.dryrun import Out  # noqa: E402

DRAFTS = ROOT / "data/work/drafts"
SPLIT_DIR = ROOT / "data/work/manifests/v2"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    Out.add_flag(ap)
    args = ap.parse_args()
    out = Out(args.write)
    extra = None
    if args.model == "indicconformer" and (ROOT / "data/work/labels/backconvert.json").exists():
        extra = json.loads((ROOT / "data/work/labels/backconvert.json").read_text(encoding="utf-8"))
        print(f"using learned back-conversion list: {len(extra)} words")

    print(f"{'split':<6} {'side':<4} {'clips':>6} {'pass':>6} {'fixed':>6} {'rejected':>9} {'% usable':>9}")
    for split in ("train", "dev", "test"):
        if not (DRAFTS / args.model / f"{split}.jsonl").exists():
            continue  # test drafts exist only for matching/baseline (--test-for-matching)
        side = {e["id"]: e["side"] for e in read_manifest(SPLIT_DIR / f"{split}_clean.jsonl")}
        drafts = [json.loads(l) for l in open(DRAFTS / args.model / f"{split}.jsonl", encoding="utf-8") if l.strip()]
        rows, reasons, conversions = [], Counter(), Counter()
        for d in drafts:
            c = clean(d["text"], extra_map=extra)
            rows.append({"clip_id": d["clip_id"], "status": c.status, "text": c.text, "reasons": c.reasons,
                         "fixes": c.fixes, "model": d["model"], "model_version": d["model_version"]})
            reasons.update(r.split(":")[0] + (":" + r.split(":")[1] if r.startswith("other_script") else "")
                           for r in c.reasons)
            if c.fixes:
                conversions.update(n for o, n in zip(d["text"].split(), c.text.split()) if o != n and n.isascii())
        with out.open(DRAFTS / args.model / f"{split}.clean.jsonl", "w", newline="\n") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        for s in ("A", "C", "all"):
            sub = [r for r in rows if s == "all" or side[r["clip_id"]] == s]
            n = Counter(r["status"] for r in sub)
            usable = (n["pass"] + n["fixed"]) / len(sub) * 100 if sub else 0
            print(f"{split:<6} {s:<4} {len(sub):>6} {n['pass']:>6} {n['fixed']:>6} {n['rejected']:>9} {usable:>8.1f}%")
        print(f"  {split} rejection reasons (a clip can have several): {dict(reasons.most_common())}")
        print(f"  {split} top conversions: {dict(conversions.most_common(12))}")
    out.done()
    return 0


if __name__ == "__main__":
    sys.exit(main())
