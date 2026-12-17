"""scripts/ops/db.py backup_locks: the database backup also keeps the lock lists (held-out list lost 2026-11-19)."""
import hashlib
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("ops_db", ROOT / "scripts/ops/db.py")
ops_db = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ops_db)


def test_copies_non_empty_lists_with_checksums(tmp_path):
    src, dest = tmp_path / "locks", tmp_path / "out" / "20261129_0230"
    src.mkdir()
    (src / "a.txt").write_text("h1\nh2\n", encoding="utf-8")
    (src / "b.txt").write_text("h3\n", encoding="utf-8")
    (src / "a.20261121.bak").write_text("\n", encoding="utf-8")  # not a .txt list: ignored
    n, skipped = ops_db.backup_locks(src, dest)
    assert (n, skipped) == (2, [])
    assert sorted(p.name for p in dest.iterdir()) == ["SHA256SUMS.txt", "a.txt", "b.txt"]
    sums = dict(line.split("  ")[::-1] for line in (dest / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines())
    for name in ("a.txt", "b.txt"):
        assert sums[name] == hashlib.sha256((src / name).read_bytes()).hexdigest()


def test_empty_list_is_not_copied_and_reported(tmp_path):
    src, dest = tmp_path / "locks", tmp_path / "out"
    src.mkdir()
    (src / "good.txt").write_text("h1\n", encoding="utf-8")
    (src / "heldout_speaker_hashes.txt").write_text("\n", encoding="utf-8")
    n, skipped = ops_db.backup_locks(src, dest)
    assert (n, skipped) == (1, ["heldout_speaker_hashes.txt"])
    assert not (dest / "heldout_speaker_hashes.txt").exists()


def test_all_empty_writes_nothing(tmp_path):
    src = tmp_path / "locks"
    src.mkdir()
    (src / "x.txt").write_text("", encoding="utf-8")
    assert ops_db.backup_locks(src, tmp_path / "out") == (0, ["x.txt"])
    assert not (tmp_path / "out").exists()
