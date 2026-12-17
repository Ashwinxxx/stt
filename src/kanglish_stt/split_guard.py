"""Locked test sets and the leakage guard that every training script must call first.

A lock (configs/test_locks.json, committed) records for each test set:
  manifest_sha256      sha256 of <split_dir>/test_clean.jsonl + test_tel.jsonl (any edit to test is caught)
  conversations        conversation ids in test
  audio_hashes_sha256  sha256 of the sorted per-clip decoded-audio hashes; the list itself lives in
                       data/work/locks/<name>_audio_hashes.txt (git-ignored) and is checked against this digest
  speakers (optional)  speaker ids that must never appear in training (for test_new_speakers)

check_no_leakage() raises LeakageError if a locked test set changed, or if any train/dev entry shares
a conversation, id, source file, speaker or decoded audio with a locked test set.
External corpora (source_file "external/<corpus>/<id>", e.g. IndicVoices) carry their own audio_sha256 (decoded
original audio, the audit's function): checked against every test set's hashes like our own clips.
Messages contain counts and clip ids only, never transcripts.
"""
import csv
import hashlib
import json
from pathlib import Path

from kanglish_stt.manifest import read_manifest

LOCKS = Path("configs/test_locks.json")
LOCK_DATA = Path("data/work/locks")
AUDIT = Path("data/work/audit_batch2/files.csv")
# entries that carry their own audio_sha256 (decoded original, the audit function): external corpora, Q4 copies,
# synthetic noise clips (sv1_D, 2026-11-10)
OWN_HASH_PREFIXES = ("external/", "q4_2026-11/", "synthetic/", "real_calls/")
HELDOUT_HASHES = "heldout_speaker_hashes.txt"  # test_new_speakers (spk03, spk04): never in training (2026-11-10)
EXCLUSION_LISTS = {"benchmarks": "benchmark_audio_hashes.txt", "heldout_speakers": HELDOUT_HASHES}
BENCHMARK_HASHES = "benchmark_audio_hashes.txt"  # in lock_data; written by scripts/bench/eval_gate.py --prepare-benchmarks
REAL_SPEECH_HASHES = Path("data/work/real_speech/files.csv")


class LeakageError(RuntimeError):
    pass


def manifest_digest(split_dir: Path) -> str:
    return hashlib.sha256((split_dir / "test_clean.jsonl").read_bytes() + (split_dir / "test_tel.jsonl").read_bytes()).hexdigest()


def hash_list_digest(hashes) -> str:
    return hashlib.sha256("\n".join(sorted(hashes)).encode()).hexdigest()


def audio_hash_index(audit_csv: Path = AUDIT) -> dict[str, str]:
    """source_file (path under data/raw, posix; my_tests/<file> for real-speech clips) -> decoded-audio sha256, from
    the audit and scripts/data/make_real_speech_test.py's hash list."""
    out = {}
    for path in (audit_csv, REAL_SPEECH_HASHES):
        if path.exists():
            with open(path, encoding="utf-8") as f:
                out.update({r["path"]: r["audio_sha256"] for r in csv.DictReader(f) if r["audio_sha256"]})
    return out


def load_locks(locks_path: Path = LOCKS) -> dict:
    return json.loads(locks_path.read_text(encoding="utf-8")) if locks_path.exists() else {}


def lock_hashes(lock_data: Path = LOCK_DATA, root: Path | None = None) -> set[str]:
    """Every locked / excluded audio hash (data/work/locks/*.txt) for data builds and training outside the STT trainer
    (Stage-1 corpus, Stage-2 mining, LLM training). Raises LeakageError, loudly, when the folder or a required list
    (EXCLUSION_LISTS) is missing or ANY list is empty: an empty list once let everything through (2026-11-19)."""
    d = (root / lock_data) if root else lock_data
    files = sorted(d.glob("*.txt")) if d.exists() else []
    problems = [f"{d / name}: missing; rebuild it before building data or training"
                for name in EXCLUSION_LISTS.values() if not (d / name).exists()]
    out = set()
    for f in files:
        hs = {x.strip() for x in f.read_text(encoding="utf-8").splitlines() if x.strip()}
        if not hs:
            problems.append(f"{f}: empty; rebuild it before building data or training")
        out |= hs
    if problems or not files:
        raise LeakageError("LOCK FILES NOT USABLE:\n  " + "\n  ".join(problems or [f"{d}: no lock files"]))
    return out


def check_no_leakage(train_manifests, locks_path: Path = LOCKS, lock_data: Path = LOCK_DATA,
                     audit_csv: Path = AUDIT) -> dict:
    """Raise LeakageError on any problem; return a small summary dict when clean."""
    locks = load_locks(locks_path)
    if not locks:
        raise LeakageError(f"no locked test set in {locks_path}: refusing to train without one")
    entries = [e for m in train_manifests for e in read_manifest(m)]
    index = audio_hash_index(audit_csv)
    problems, summary = [], {"train_entries": len(entries), "locks": {}}

    for name, lock in locks.items():
        split_dir = Path(lock["split_dir"])
        if manifest_digest(split_dir) != lock["manifest_sha256"]:
            problems.append(f"{name}: test manifests changed since lock")
            continue
        hash_file = lock_data / f"{name}_audio_hashes.txt"
        test_hashes = set(hash_file.read_text(encoding="utf-8").split())
        if hash_list_digest(test_hashes) != lock["audio_hashes_sha256"]:
            problems.append(f"{name}: {hash_file} doesn't match the lock digest")
            continue
        test = read_manifest(split_dir / "test_clean.jsonl")
        test_ids = {e["id"] for e in test}
        test_src = {e["source_file"] for e in test}
        test_convs = set(lock["conversations"])
        test_speakers = set(lock.get("speakers", []))

        hits = {"conversation": [], "id": [], "source_file": [], "audio": [], "speaker": []}
        for e in entries:
            if e.get("conversation") in test_convs:
                hits["conversation"].append(e["id"])
            if e.get("id") in test_ids:
                hits["id"].append(e["id"])
            if e.get("source_file") in test_src:
                hits["source_file"].append(e["id"])
            if e.get("speaker") in test_speakers:
                hits["speaker"].append(e["id"])
            h = index.get(e.get("source_file", ""))
            if h is None and str(e.get("source_file", "")).startswith(OWN_HASH_PREFIXES):
                h = e.get("audio_sha256")  # external corpora: hash of the decoded original, same function as the audit
            if h is None:
                problems.append(f"{name}: no audio hash for train entry {e.get('id')} (re-run audit_batch.py, or "
                                f"give external clips an audio_sha256)")
            elif h in test_hashes:
                hits["audio"].append(e["id"])
        for kind, ids in hits.items():
            if ids:
                problems.append(f"{name}: {len(ids)} train/dev entries share {kind} with the test set, e.g. {ids[:5]}")
        summary["locks"][name] = {"test_clips": len(test), "checked": "manifest, audio list, conversation, id, "
                                  "source_file, audio content" + (", speaker" if test_speakers else "")}

    for list_name, bench_file in ((n, lock_data / f) for n, f in EXCLUSION_LISTS.items()):
        if not bench_file.exists():
            continue
        bench = set(bench_file.read_text(encoding="utf-8").split())
        if not bench:  # an emptied list would silently let everything through (2026-11-19: a failed rebuild did this)
            problems.append(f"{list_name}: {bench_file} is empty; rebuild it before training")
            continue
        hits = []
        for e in entries:
            h = index.get(e.get("source_file", ""))
            if h is None and str(e.get("source_file", "")).startswith(OWN_HASH_PREFIXES):
                h = e.get("audio_sha256")
            if h in bench:
                hits.append(e.get("id"))
        if hits:
            problems.append(f"{list_name}: {len(hits)} train/dev entries share audio with "
                            f"{'a public benchmark' if list_name == 'benchmarks' else 'a held-out test speaker'}, "
                            f"e.g. {hits[:5]}")
        summary[f"{list_name}_audio_hashes"] = len(bench)
    summary["benchmark_audio_hashes"] = summary.get("benchmarks_audio_hashes")
    from kanglish_stt.realcalls import load_holdout  # locked real_calls test set (docs/REAL_CALL_TEST.md)
    held_calls = load_holdout()["calls"]
    if held_calls:
        hits = [e.get("id") for e in entries if e.get("real_call_id") in held_calls
                or any(str(e.get("source_file", "")).startswith(f"real_calls/{c}/") for c in held_calls)]
        if hits:
            problems.append(f"real_calls: {len(hits)} train/dev entries come from hold-out calls, e.g. {hits[:5]}")
    summary["real_calls_holdout_calls"] = len(held_calls)
    if problems:
        raise LeakageError("TEST LEAKAGE GUARD FAILED:\n  " + "\n  ".join(problems[:20]))
    return summary
