"""Local PostgreSQL: start / stop / status / migrate / backup. docs/DATABASE.md.

    .venv\\Scripts\\python.exe -X utf8 scripts\\ops\\db.py start | stop | status | migrate [--test] [--only NNNN_name] | backup

start / stop: pg_ctl on the data directory (.env STT_PG_DATA), server log next to it (server.log); a user process,
not a Windows service (no admin rights needed). migrate: pending db/migrations on the main database (--test: the
test database). backup: pg_dump (custom format) of the main database into <backup_dir>\\pg\\, with the same rules as
the file backup (configs/real_calls.yaml backup_dir set, a second drive, not E:, BitLocker-protected); skipped until
then. backup_keep_dumps > 0 keeps only the newest N dumps in that folder (0 = keep all, nothing deleted). Every backup
also copies the non-empty lock lists (data/work/locks/*.txt) to <backup_dir>\\locks\\<stamp>\\ with SHA256SUMS.txt; an
empty list is not copied and makes the backup report FAILED.
"""
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from kanglish_stt import db  # noqa: E402


def pg(tool: str) -> str:
    s = db.settings()
    if not s["bin"]:
        raise SystemExit("STT_PG_BIN not set in .env: run scripts/ops/pg_setup.py")
    return str(Path(s["bin"]) / f"{tool}.exe")


def ctl(*args) -> int:
    s = db.settings()
    log = Path(s["data"]).parent / "server.log"
    detach = {}
    if args and args[0] == "start":  # the server must not hold this console's handles (it outlives this script)
        # 2026-11-16: CREATE_NO_WINDOW (a hidden console of its own), not DETACHED_PROCESS: detached, pg_ctl's
        # children got a console that closed under them, and the server stopped ~2 s after start with 0xC000013A
        # (also when started by the "STT db start" task)
        detach = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL,
                  "creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}
    rc = subprocess.run([pg("pg_ctl"), "-D", s["data"], "-l", str(log), "-w", *args], **detach).returncode
    if detach:
        print("server started" if rc == 0 else f"start failed (rc {rc}): see {log}")
    return rc


def backup() -> int:
    import os

    from kanglish_stt.realcalls import RealCallsConfig, bitlocker_on
    rc = RealCallsConfig.load()
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    if not rc.backup_dir:
        print(f"{stamp} SKIPPED: backup_dir not set in configs/real_calls.yaml (no second drive configured)")
        return 2
    out = Path(rc.backup_dir) / "pg"
    data_drive = Path(db.settings()["data"]).drive.upper()
    if out.drive.upper() in ("E:", data_drive):
        print(f"{stamp} REFUSED: backup_dir must be a second drive (not E:, not {data_drive})")
        return 2
    if not Path(out.drive + "\\").exists() or not bitlocker_on(Path(out.drive + "\\")):
        print(f"{stamp} REFUSED / SKIPPED: backup drive {out.drive} not connected or not BitLocker-protected")
        return 2
    out.mkdir(parents=True, exist_ok=True)
    s = db.settings()
    dump = out / f"stt_{stamp}.dump"
    env = {**os.environ, "PGPASSWORD": s["admin_password"]}
    r = subprocess.run([pg("pg_dump"), "-h", s["host"], "-p", str(s["port"]), "-U", s["admin_user"], "-Fc",
                        "-f", str(dump), s["database"]], env=env, capture_output=True, text=True)
    if r.returncode:
        print(f"{stamp} FAILED: pg_dump rc {r.returncode}")
        return 1
    keep = int(getattr(rc, "backup_keep_dumps", 0) or 0)
    old = sorted(out.glob("stt_*.dump"))[:-keep] if keep else []
    for p in old:
        p.unlink()
    print(f"{stamp} OK: {dump.name} ({dump.stat().st_size // 1024} KiB); {len(old)} older dumps removed")
    # benchmark files (docs/BENCHMARK.md): the bench_* tables are in the dump above; their files (saved audio of
    # uploads, live turns and worst / flagged variants; noise sources) are copied to <backup_dir>\bench. Plain copy,
    # no mirror: benchmark results are append-only, so the backup never deletes a file. cache\ is skipped (rebuilt).
    bench = ROOT / "data" / "bench"
    if bench.exists():
        rb = subprocess.run(["robocopy", str(bench), str(Path(rc.backup_dir) / "bench"), "/E", "/XD",
                             str(bench / "cache"), "/R:2", "/W:5", "/NFL", "/NDL", "/NJH", "/NP"],
                            capture_output=True, text=True)
        ok = rb.returncode < 8  # robocopy: 0-7 success
        print(f"{stamp} {'OK' if ok else 'FAILED'}: benchmark files copied to {Path(rc.backup_dir) / 'bench'} "
              f"(robocopy rc {rb.returncode})")
        if not ok:
            return 1
    # lock lists (2026-11-29): the held-out list was emptied on 2026-11-19 and had no backup anywhere
    n, skipped = backup_locks(ROOT / LOCKS, Path(rc.backup_dir) / "locks" / stamp)
    print(f"{stamp} {'OK' if n else 'FAILED'}: {n} lock lists copied to {Path(rc.backup_dir) / 'locks' / stamp}"
          + (f"; EMPTY, not copied: {', '.join(skipped)}" if skipped else ""))
    return 0 if n and not skipped else 1


LOCKS = Path("data/work/locks")


def backup_locks(src: Path, dest: Path) -> tuple[int, list[str]]:
    """Copy every non-empty lock list (src/*.txt) to dest with a SHA256SUMS.txt, verified after the copy. An empty
    list is never copied (it would hide the good copy in an older backup) and is returned, so the caller fails."""
    import hashlib
    import shutil

    def sha(p: Path) -> str:
        return hashlib.sha256(p.read_bytes()).hexdigest()

    lists = sorted(src.glob("*.txt"))
    keep = [f for f in lists if f.read_text(encoding="utf-8").strip()]
    skipped = [f.name for f in lists if f not in keep]
    if not keep:
        return 0, skipped
    dest.mkdir(parents=True, exist_ok=True)
    sums = []
    for f in keep:
        shutil.copy2(f, dest / f.name)
        if sha(dest / f.name) != sha(f):
            raise OSError(f"copy of {f.name} does not match the original")
        sums.append(f"{sha(f)}  {f.name}")
    (dest / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="utf-8")
    return len(keep), skipped


def main() -> int:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd in ("start", "stop", "status"):
        return ctl(cmd) if cmd != "stop" else ctl("stop", "-m", "fast")
    if cmd == "migrate":
        with db.connect(test="--test" in sys.argv) as conn:
            applied = db.migrate(conn, sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv[:-1] else None)
            conn.commit()
        print(f"migrations applied: {applied or 'none (up to date)'}")
        return 0
    if cmd == "backup":
        return backup()
    print(__doc__)
    return 2


if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]):   # answer --help without doing any work (tests/unit/test_script_help_safety.py)
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
