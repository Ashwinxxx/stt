"""Pre-commit check: refuse a commit whose staged changes contain a recording speaker's real name.

    .venv\\Scripts\\python.exe scripts\\tools\\check_private_names.py            # staged changes (the git hook runs this)
    .venv\\Scripts\\python.exe scripts\\tools\\check_private_names.py --install  # write .git/hooks/pre-commit

Names come ONLY from data/private/speakers.json (git-ignored, read locally, never committed; moved from
data/work/q4_audit/ on 2026-11-18 when that audit folder was cleaned up): every folder
name in "pseudonym" and "subfolder_speaker", split on "_" (parts of 4+ letters), case-insensitive, whole-word
start. Checked: added lines of every staged file and the staged file paths. speakers.json itself may never be
staged. Names are never printed: a hit shows file, line and the speaker id. Exit 1 = commit refused.
If speakers.json is missing (another machine) the check warns and lets the commit through.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEAKERS = ROOT / "data/private/speakers.json"
HOOK = """#!/bin/sh
# installed by scripts/tools/check_private_names.py --install
exec "$(git rev-parse --show-toplevel)/.venv/Scripts/python.exe" "$(git rev-parse --show-toplevel)/scripts/tools/check_private_names.py"
"""


def patterns() -> list[tuple[re.Pattern, str]]:
    priv = json.loads(SPEAKERS.read_text(encoding="utf-8"))
    ids = priv.get("pseudonym", {})
    folders = dict(ids)
    for top, subs in (priv.get("subfolder_speaker") or {}).items():
        for prefix, who in subs.items():
            folders.setdefault(prefix, ids.get(who, "?"))
            folders.setdefault(who, ids.get(who, "?"))
    out = {}
    for name, spk in folders.items():
        for part in re.split(r"[_\s]+", name):
            if len(part) >= 4:
                out[part.lower()] = spk
    return [(re.compile(r"(?<![A-Za-z])" + re.escape(p), re.I), s) for p, s in sorted(out.items())]


def staged() -> tuple[list[str], str]:
    git = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True).stdout.decode("utf-8", "replace")  # noqa: E731
    return git("diff", "--cached", "--name-only", "--diff-filter=ACMR").splitlines(), \
        git("diff", "--cached", "-U0", "--no-color", "--diff-filter=ACMR")


def main() -> int:
    if "--install" in sys.argv:
        hook = ROOT / ".git/hooks/pre-commit"
        hook.write_text(HOOK, encoding="utf-8", newline="\n")
        print(f"installed {hook}")
        return 0
    if not SPEAKERS.exists():
        print(f"check_private_names: WARNING {SPEAKERS.relative_to(ROOT)} missing, speaker names NOT checked")
        return 0
    files, diff = staged()
    hits = []
    if any(Path(f).name == SPEAKERS.name for f in files):   # the name map, wherever it is
        hits.append(f"{SPEAKERS.relative_to(ROOT)} is staged: it must never be committed")
    pats = patterns()
    for f in files:
        for rx, spk in pats:
            if rx.search(f):
                hits.append(f"path {f}: name of {spk}")
    path, line_no = None, 0
    for line in diff.splitlines():
        if line.startswith("+++ b/"):
            path = line[6:]
        elif line.startswith("@@"):
            m = re.search(r"\+(\d+)", line)
            line_no = int(m.group(1)) if m else 0
        elif line.startswith("+") and not line.startswith("+++"):
            for rx, spk in pats:
                if rx.search(line):
                    hits.append(f"{path}:{line_no}: name of {spk}")
            line_no += 1
    if hits:
        print("COMMIT REFUSED: speaker names in staged changes (names not shown):")
        for h in sorted(set(hits)):
            print("  " + h)
        return 1
    return 0


if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]):   # answer --help without doing any work (tests/unit/test_script_help_safety.py)
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
