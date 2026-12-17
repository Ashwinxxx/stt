"""Build automatic training labels and report their sources (train/dev only; test clips are never labels).

    .venv\\Scripts\\python.exe scripts\\data\\build_labels.py

Rules: kanglish_stt.autolabel.decide: matched_transcript / script+draft / auto-agreed / human; never single-model labels.
Inputs: data/work/labels/script_labels.jsonl (scripts/data/recover_labels.py), data/work/drafts/sravaani/*.clean.jsonl (primary),
data/work/drafts/indicconformer/*.clean.jsonl (secondary, missing until IndicConformer runs).
Writes data/work/labels/{train,dev}.jsonl (every clip, with source or the reason it has none) and, for labelled clips,
data/work/manifests/auto_v1/{train,dev}_{clean,tel}.jsonl, checked by the leakage guard. Prints counts only.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from kanglish_stt.autolabel import AGREE_THRESHOLD, decide  # noqa: E402
from kanglish_stt.manifest import read_manifest  # noqa: E402
from kanglish_stt.dryrun import Out  # noqa: E402
from kanglish_stt.split_guard import check_no_leakage  # noqa: E402

DRAFTS = ROOT / "data/work/drafts"
LABELS = ROOT / "data/work/labels"
OUT = ROOT / "data/work/manifests/auto_v1"
SOURCES = ("matched_transcript", "script+draft", "auto-agreed", "human")


def load_jsonl(path: Path, key: str = "clip_id") -> dict:
    if not path.exists():
        return {}
    return {r[key]: r for r in (json.loads(l) for l in open(path, encoding="utf-8") if l.strip())}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--threshold", type=float, default=AGREE_THRESHOLD)
    Out.add_flag(ap)
    args = ap.parse_args()
    out = Out(args.write)

    script = load_jsonl(LABELS / "script_labels.jsonl", key="id")
    print(f"agreement threshold (auto-agreed): romanised similarity >= {args.threshold}")
    print(f"{'split':<6} {'clips':>6} {'hours':>6} | " + " ".join(f"{s:>18}" for s in SOURCES) + f" | {'unlabelled':>13}")
    written = []
    for split in ("train", "dev"):
        entries = read_manifest(ROOT / f"data/work/manifests/v2/{split}_clean.jsonl")
        primary = load_jsonl(DRAFTS / "sravaani" / f"{split}.clean.jsonl")
        secondary = load_jsonl(DRAFTS / "indicconformer" / f"{split}.clean.jsonl") or None
        rows = []
        for e in entries:
            d = decide(e["side"], primary.get(e["id"]), secondary.get(e["id"]) if secondary else None,
                       args.threshold, script.get(e["id"]))
            rows.append({**e, "label_source": d["source"], "label_reason": d["reason"], "text": d["text"]})
        with out.open(LABELS / f"{split}.jsonl", "w", newline="\n") as f:
            for r in rows:
                f.write(json.dumps({k: r[k] for k in ("id", "side", "duration", "label_source", "label_reason", "text")},
                                   ensure_ascii=False) + "\n")
        labelled = [r for r in rows if r["label_source"]]
        for variant, folder in (("clean", "data/work/audio/clean16k"), ("tel", "data/work/audio/tel8k16k")):
            path = OUT / f"{split}_{variant}.jsonl"
            out.manifest(path, [{**{k: v for k, v in r.items() if k != "label_reason"},
                                   "audio_filepath": f"{folder}/{r['id']}.wav"} for r in labelled])
            written.append(path)

        def cell(src):
            rs = [r for r in rows if r["label_source"] == src]
            return f"{len(rs):>5} {sum(r['duration'] for r in rs) / 3600:5.2f}h"
        unl = [r for r in rows if not r["label_source"]]
        print(f"{split:<6} {len(rows):>6} {sum(r['duration'] for r in rows) / 3600:6.2f} | "
              + " ".join(f"{cell(s):>18}" for s in SOURCES)
              + f" | {len(unl):>5} {sum(r['duration'] for r in unl) / 3600:5.2f}h")
        for side in ("A", "C"):
            s = [r for r in labelled if r["side"] == side]
            print(f"         labelled side {side}: {len(s)} clips, {sum(r['duration'] for r in s) / 3600:.2f} h")
    if not out.write:
        print("leakage guard: runs on the written manifests (with --write)")
        out.done()
        return 0
    summary = check_no_leakage(written)
    print(f"leakage guard on auto_v1 manifests: PASSED ({summary['train_entries']} entries vs {list(summary['locks'])})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
