"""Step 4 of the automation plan: test_v2_core, ~100 customer clips across many conversations.

    .venv\\Scripts\\python.exe scripts\\data\\make_core_test.py
    .venv\\Scripts\\python.exe scripts\\data\\lock_test_set.py --name test_v2_core --split-dir data/work/manifests/v2_core ...

Taken only from the locked test_v2 (so never in train/dev). Customer (C) clips, 1.5-20 s, ONE clip per conversation,
conversations chosen per batch in proportion to the batch's share of test conversations, fixed seed.
Selection uses metadata only (no model output), so it can't favour clips a model finds easy.
This is the only set a human transcribes: from scratch, no draft shown.
"""
import argparse
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from kanglish_stt.manifest import read_manifest  # noqa: E402
from kanglish_stt.dryrun import Out  # noqa: E402

SRC = ROOT / "data/work/manifests/v2"
OUT = ROOT / "data/work/manifests/v2_core"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--seed", type=int, default=20261103)
    ap.add_argument("--min-dur", type=float, default=1.5)
    ap.add_argument("--max-dur", type=float, default=20.0)
    Out.add_flag(ap)
    args = ap.parse_args()
    out = Out(args.write)
    rng = random.Random(args.seed)

    clips = [e for e in read_manifest(SRC / "test_clean.jsonl")
             if e["side"] == "C" and args.min_dur <= e["duration"] <= args.max_dur]
    by_conv = defaultdict(list)
    for e in clips:
        by_conv[e["conversation"]].append(e)
    by_batch = defaultdict(list)
    for conv, es in by_conv.items():
        by_batch[min(e["batch"] for e in es)].append(conv)
    total = sum(len(v) for v in by_batch.values())
    n = min(args.n, total)
    # proportional quota per batch (largest remainder)
    raw = {b: n * len(v) / total for b, v in by_batch.items()}
    quota = {b: int(q) for b, q in raw.items()}
    for b in sorted(raw, key=lambda b: raw[b] - quota[b], reverse=True)[: n - sum(quota.values())]:
        quota[b] += 1

    chosen = []
    for b in sorted(by_batch):
        convs = sorted(by_batch[b], key=int)
        for conv in rng.sample(convs, quota[b]):
            chosen.append(rng.choice(sorted(by_conv[conv], key=lambda e: e["id"])))
    chosen.sort(key=lambda e: e["id"])

    out.mkdir(OUT)
    for variant, folder in (("clean", "data/work/audio/clean16k"), ("tel", "data/work/audio/tel8k16k")):
        out.manifest(OUT / f"test_{variant}.jsonl",
                       [{**e, "audio_filepath": f"{folder}/{e['id']}.wav"} for e in chosen])
    mins = sum(e["duration"] for e in chosen) / 60
    batches = {b: sum(1 for e in chosen if e["batch"] == b) for b in sorted(by_batch)}
    out.text(OUT / "selection.json", json.dumps({
        "label": "test_v2_core: human-checked core test (from scratch); seen speakers, likely optimistic",
        "rules": vars(args), "eligible_conversations": total, "clips": len(chosen), "minutes": round(mins, 2),
        "per_batch": batches, "conversations": sorted({e["conversation"] for e in chosen}, key=int)}, indent=2),
        encoding="utf-8")
    durs = sorted(e["duration"] for e in chosen)
    print(f"test_v2_core: {len(chosen)} customer clips from {len({e['conversation'] for e in chosen})} conversations "
          f"(of {total} eligible test conversations), {mins:.2f} min")
    print(f"  per batch: {batches}   duration min/median/max: {durs[0]:.1f} / {durs[len(durs) // 2]:.1f} / {durs[-1]:.1f} s")
    print(f"  saved {OUT.relative_to(ROOT)}/test_clean.jsonl, test_tel.jsonl, selection.json")
    out.done()
    return 0


if __name__ == "__main__":
    sys.exit(main())
