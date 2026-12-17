"""Weekly backup of the real-call store (configs/real_calls.yaml `root`) to a second drive. docs/REAL_CALL_TEST.md.

    .venv\\Scripts\\python.exe -X utf8 scripts\\ops\\backup_real_calls.py          (scheduled weekly: scripts\\real_calls_task.cmd)

Mirror (robocopy /MIR) of data/real_calls -> <backup_dir>\\real_calls, so a call deleted by `delete` or `purge` also
leaves the backup at the next weekly run. Refuses, and copies nothing, when backup_dir is not set, is on E: (read-only
by rule), is on the same drive as the source, or its drive is not BitLocker-protected. Logs counts only.
"""
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from kanglish_stt.realcalls import RealCallsConfig, bitlocker_on  # noqa: E402


def main() -> int:
    cfg = RealCallsConfig.load()
    src = cfg.dir
    stamp = datetime.now().isoformat(timespec="seconds")
    if not cfg.backup_dir:
        print(f"{stamp} SKIPPED: backup_dir not set in configs/real_calls.yaml (no second drive configured)")
        return 2
    dst = Path(cfg.backup_dir) / "real_calls"
    if dst.drive.upper() == "E:":
        print(f"{stamp} REFUSED: E: is read-only by rule")
        return 2
    if dst.drive.upper() == src.drive.upper():
        print(f"{stamp} REFUSED: backup_dir is on the source drive {src.drive}; use a second drive")
        return 2
    if not Path(dst.drive + "\\").exists():
        print(f"{stamp} SKIPPED: backup drive {dst.drive} not connected")
        return 2
    if not bitlocker_on(Path(dst.drive + "\\")):
        print(f"{stamp} REFUSED: backup drive {dst.drive} is not BitLocker-protected")
        return 2
    if not src.exists():
        print(f"{stamp} nothing to back up ({src} does not exist)")
        return 0
    r = subprocess.run(["robocopy", str(src), str(dst), "/MIR", "/R:2", "/W:5", "/NFL", "/NDL", "/NJH", "/NP"],
                       capture_output=True, text=True)
    calls = sum(1 for _ in src.glob("*/call.json"))
    ok = r.returncode < 8  # robocopy: 0-7 success (1 = files copied), >= 8 failure
    print(f"{stamp} {'OK' if ok else 'FAILED'}: {calls} calls mirrored to {dst} (robocopy rc {r.returncode})")
    return 0 if ok else 1


if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]):   # answer --help without doing any work (tests/unit/test_script_help_safety.py)
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
