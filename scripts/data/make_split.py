"""Phase 4: split manifest_all.jsonl into train / dev / test by conversation.

Rules:
  - a conversation (all its turns, both sides, all takes, all batches) goes to exactly one split
  - --keep-from: conversations of an earlier split stay where they were (test stays test, dev stays dev)
  - --force-test conversations go to test first (default "1", which holds the golden clips)
  - more test conversations are added by highest customer (C) share, until test reaches --test-min minutes
  - dev gets conversations in a fixed pseudo-random order (sha256 of the id) until --dev-min; the rest is train
  - deterministic: same manifest + arguments -> same split
Writes <out>/:
  {train,dev,test}_clean.jsonl, {train,dev,test}_tel.jsonl  (audio_filepath -> 16 kHz copies)
  split.json (conversation lists + stats), test.sha256 (detects any change to test)
Prints the split; nothing downstream uses it until approved.
"""
import argparse
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from kanglish_stt.manifest import read_manifest  # noqa: E402
from kanglish_stt.dryrun import Out  # noqa: E402

AUDIO = {"clean": "data/work/audio/clean16k", "tel": "data/work/audio/tel8k16k"}


def stats(entries):
    a = sum(e["duration"] for e in entries if e["side"] == "A")
    c = sum(e["duration"] for e in entries if e["side"] == "C")
    return {"clips": len(entries), "min_total": round((a + c) / 60, 2), "min_A": round(a / 60, 2),
            "min_C": round(c / 60, 2), "C_share": round(c / (a + c), 2) if a + c else 0.0}


def hash_order(conv: str) -> str:
    return hashlib.sha256(conv.encode()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", default="data/work/manifest_all.jsonl")
    ap.add_argument("--out", default="data/work/manifests/v2")
    ap.add_argument("--label", default="PROPOSED v2 split - pending approval, not locked")
    ap.add_argument("--keep-from", default="data/work/manifests/pilot/split.json")
    ap.add_argument("--test-min", type=float, default=45.0)
    ap.add_argument("--dev-min", type=float, default=20.0)
    ap.add_argument("--force-test", nargs="*", default=["1"])
    Out.add_flag(ap)
    args = ap.parse_args()
    w = Out(args.write)
    out = Path(args.out)

    entries = read_manifest(args.manifest)
    by_conv = defaultdict(list)
    for e in entries:
        by_conv[e["conversation"]].append(e)

    def minutes(convs):
        return sum(e["duration"] for c in convs for e in by_conv[c]) / 60

    kept = {"test": [], "dev": []}
    if args.keep_from and Path(args.keep_from).exists():
        prev = json.loads(Path(args.keep_from).read_text(encoding="utf-8"))["splits"]
        kept = {k: [c for c in prev[k]["conversations"] if c in by_conv] for k in ("test", "dev")}

    test = list(dict.fromkeys([c for c in args.force_test if c in by_conv] + kept["test"]))
    dev = [c for c in kept["dev"] if c not in test]
    rest = sorted((c for c in by_conv if c not in test and c not in dev),
                  key=lambda c: (-stats(by_conv[c])["C_share"], hash_order(c)))
    for c in list(rest):
        if minutes(test) >= args.test_min:
            break
        test.append(c)
        rest.remove(c)

    rest.sort(key=hash_order)
    for c in list(rest):
        if minutes(dev) >= args.dev_min:
            break
        dev.append(c)
        rest.remove(c)
    train = rest

    splits = {"train": train, "dev": dev, "test": test}
    assert not (set(train) & set(test)) and not (set(train) & set(dev)) and not (set(dev) & set(test))
    assert set(train) | set(dev) | set(test) == set(by_conv)

    w.mkdir(out)
    report = {"label": args.label, "rules": vars(args), "splits": {}}
    for name, convs in splits.items():
        rows = sorted((e for c in convs for e in by_conv[c]), key=lambda e: e["id"])
        report["splits"][name] = {"conversations": sorted(convs, key=int), **stats(rows),
                                  "batches_min": {b: round(sum(e["duration"] for e in rows if e["batch"] == b) / 60, 2)
                                                  for b in sorted({e["batch"] for e in rows})}}
        for variant, folder in AUDIO.items():
            out_rows = [{**e, "audio_filepath": f"{folder}/{e['id']}.wav", "source_audio": e["audio_filepath"]} for e in rows]
            w.manifest(out / f"{name}_{variant}.jsonl", out_rows)

    w.text(out / "split.json", json.dumps(report, indent=2))
    if w.write:   # the digest of the test manifests as written
        digest = hashlib.sha256((out / "test_clean.jsonl").read_bytes() + (out / "test_tel.jsonl").read_bytes()).hexdigest()
        w.text(out / "test.sha256", digest + "\n")
    else:
        digest = "(with --write)"

    print(args.label)
    print(f"{'split':<6} {'convs':>5} {'clips':>5} {'min':>7} {'min A':>7} {'min C':>7} {'C share':>7}  by batch (min)")
    for name in ("train", "dev", "test"):
        s = report["splits"][name]
        print(f"{name:<6} {len(s['conversations']):>5} {s['clips']:>5} {s['min_total']:>7.2f} {s['min_A']:>7.2f} "
              f"{s['min_C']:>7.2f} {s['C_share']:>7.2f}  {s['batches_min']}")
    print(f"kept from {args.keep_from}: test {len(kept['test'])}, dev {len(kept['dev'])} conversations")
    print("Overlap between splits: 0 conversations (asserted); every conversation assigned (asserted)")
    print(f"test.sha256: {digest[:16]}...")
    print(f"{'Saved' if w.write else 'Would save'}: {out}")
    w.done()
    return 0


if __name__ == "__main__":
    sys.exit(main())
