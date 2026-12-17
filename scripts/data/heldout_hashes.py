"""Audio hashes (scripts/audit_batch.audio_hash) of every recording of the held-out test speakers (test_new_speakers:
spk03, spk04) -> data/work/locks/heldout_speaker_hashes.txt. The leakage guard refuses any training clip with the same
audio. Reads E: only when it is connected (never writes it); the local copies in data/raw/q4_2026-11/<speaker>/ are
always hashed too. Low priority, 4 workers.

Safety (2026-11-19 a run with E: disconnected wrote an empty list): nothing is written when no hash was made, or when
the new list would drop a hash the current file has; the current file is copied to <name>.<time>.bak first.

    .venv\Scripts\python.exe scripts\data\heldout_hashes.py
"""
import json
import sys
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _d in ("run", "bench", "data", "train", "ops", "tools"):   # scripts import each other across folders
    sys.path.insert(0, str(ROOT / "scripts" / _d))
sys.path.insert(0, str(ROOT / "src"))


def one(path):
    from audit_batch import audio_hash
    try:
        return audio_hash(Path(path))
    except Exception:  # noqa: BLE001
        return None


def main() -> int:
    import argparse

    from kanglish_stt.dryrun import Out
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    Out.add_flag(ap)
    w = Out(ap.parse_args().write)
    from audit_q4 import HELD_OUT, PRIVATE, low_priority
    from kanglish_stt.split_guard import HELDOUT_HASHES, LOCK_DATA
    low_priority()
    import shutil
    import time
    listed = [json.loads(l)["path"] for l in open(PRIVATE / "classes.jsonl", encoding="utf-8")
              if json.loads(l)["speaker"] in HELD_OUT]
    reachable = [p for p in listed if Path(p).exists()]           # E: (the original drive): only if connected
    local = sorted(str(f) for s in sorted(HELD_OUT) for f in (ROOT / "data/raw/q4_2026-11" / s).glob("*")
                   if f.is_file())
    paths = reachable + local
    print(f"sources: {len(reachable)} of {len(listed)} listed files reachable, {len(local)} local copies")
    with Pool(4, initializer=low_priority) as pool:
        hashes = {h for h in pool.imap(one, paths, chunksize=16) if h}
    out = ROOT / LOCK_DATA / HELDOUT_HASHES
    old = {x.strip() for x in out.read_text(encoding="utf-8").splitlines() if x.strip()} if out.exists() else set()
    if not hashes:
        print("REFUSED: no hash could be made (a source missing?); the lock file is unchanged")
        return 2
    if not old <= hashes:
        print(f"REFUSED: the new list ({len(hashes)}) would drop {len(old - hashes)} of the current {len(old)} hashes; "
              "the lock file is unchanged")
        return 2
    if out.exists():
        bak = out.with_name(f"{out.stem}.{time.strftime('%Y%m%d_%H%M%S')}.bak")
        w.copy(out, bak)
        print(f"backup: {bak.relative_to(ROOT)} ({len(old)} hashes)")
    w.text(out, "\n".join(sorted(hashes)) + "\n")
    print(f"{len(hashes)} held-out speaker audio hashes from {len(paths)} files -> {out.relative_to(ROOT)}")
    w.done()
    return 0


if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]):   # answer --help without doing any work (tests/unit/test_script_help_safety.py)
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
