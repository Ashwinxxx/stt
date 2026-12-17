"""Lock a test set: record its hashes in configs/test_locks.json (committed) so training can check for leakage.

  python scripts/data/lock_test_set.py --name test_v2 --split-dir data/work/manifests/v2

Refuses to overwrite an existing lock. Writes the per-clip audio hash list to
data/work/locks/<name>_audio_hashes.txt (git-ignored); only its digest goes into git.
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from kanglish_stt.manifest import read_manifest  # noqa: E402
from kanglish_stt.dryrun import Out  # noqa: E402
from kanglish_stt.split_guard import (LOCK_DATA, LOCKS, audio_hash_index, hash_list_digest,  # noqa: E402
                                      load_locks, manifest_digest)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--split-dir", required=True)
    ap.add_argument("--label", default="seen speakers, likely optimistic")
    ap.add_argument("--speakers", nargs="*", default=[], help="speaker ids that must never be trained on")
    Out.add_flag(ap)
    args = ap.parse_args()
    out = Out(args.write)

    locks = load_locks()
    if args.name in locks:
        print(f"REFUSED: {args.name} is already locked ({locks[args.name]['locked']}). Locks are never overwritten.")
        return 1
    split_dir = Path(args.split_dir)
    test = read_manifest(split_dir / "test_clean.jsonl")
    index = audio_hash_index()
    for e in test:  # Q4 clips carry the audit's hash themselves (scripts/data/label_q4.py)
        if e["source_file"] not in index and e.get("audio_sha256"):
            index[e["source_file"]] = e["audio_sha256"]
    missing = [e["id"] for e in test if e["source_file"] not in index]
    if missing:
        print(f"REFUSED: no audio hash for {len(missing)} test clips, e.g. {missing[:5]}")
        return 1
    hashes = sorted({index[e["source_file"]] for e in test})
    out.mkdir(LOCK_DATA)
    out.text(LOCK_DATA / f"{args.name}_audio_hashes.txt", "\n".join(hashes) + "\n")

    a = sum(e["duration"] for e in test if e["side"] == "A") / 60
    c = sum(e["duration"] for e in test if e["side"] == "C") / 60
    locks[args.name] = {
        "locked": date.today().isoformat(),
        "label": args.label,
        "split_dir": split_dir.as_posix(),
        "manifest_sha256": manifest_digest(split_dir),
        "clips": len(test),
        "unique_audio": len(hashes),
        "minutes": round(a + c, 2), "minutes_A": round(a, 2), "minutes_C": round(c, 2),
        "conversations": sorted({e["conversation"] for e in test},
                                key=lambda c: (not str(c).isdigit(), int(c) if str(c).isdigit() else 0, str(c))),
        "audio_hashes_sha256": hash_list_digest(hashes),
        "speakers": sorted(args.speakers),
    }
    out.mkdir(LOCKS.parent)
    out.text(LOCKS, json.dumps(locks, indent=2) + "\n")
    lk = locks[args.name]
    print(f"LOCKED {args.name} ({lk['label']}): {lk['clips']} clips, {lk['unique_audio']} unique audio, "
          f"{lk['minutes']} min (A {lk['minutes_A']}, C {lk['minutes_C']}), {len(lk['conversations'])} conversations")
    print(f"manifest_sha256:     {lk['manifest_sha256']}")
    print(f"audio_hashes_sha256: {lk['audio_hashes_sha256']}")
    print(f"{'Saved' if out.write else 'Would save'} {LOCKS}, {LOCK_DATA / (args.name + '_audio_hashes.txt')}")
    out.done()
    return 0


if __name__ == "__main__":
    sys.exit(main())
