"""The documentation stays true: links resolve, every source file is in the codebase guide, every installed package is in
the third-party licence list, every ADR is in the index."""
import re
import subprocess
from importlib import metadata
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def docs():
    return [p for p in [*ROOT.glob("*.md"), *(ROOT / "docs").rglob("*.md")] if "history" not in p.parts]


def test_every_relative_link_resolves():
    bad = []
    for md in docs():
        for u in re.findall(r"\]\(([^)\s]+)\)", md.read_text(encoding="utf-8")):
            path = u.split("#")[0]
            if path and not u.startswith(("http", "mailto")) and not (md.parent / path).exists():
                bad.append(f"{md.relative_to(ROOT)}: {u}")
    assert not bad


def test_every_source_file_is_in_the_codebase_guide():
    guide = (ROOT / "docs/CODEBASE_GUIDE.md").read_text(encoding="utf-8")
    files = subprocess.run(["git", "ls-files", "src", "scripts", "configs", "db/migrations"], cwd=ROOT, capture_output=True,
                           text=True).stdout.split()
    files = [f for f in files if not f.endswith(("__init__.py", ".png", ".woff2", ".ttf", ".txt"))]
    missing = [f for f in files if f"`{f}`" not in guide]
    assert files and not missing, missing


def test_every_installed_package_is_in_the_licence_list():
    text = (ROOT / "THIRD_PARTY_LICENSES.md").read_text(encoding="utf-8").lower()
    names = {(d.metadata.get("Name") or "").lower() for d in metadata.distributions()} - {""}
    missing = sorted(n for n in names if f"| {n} |" not in text.replace("_", "-") and f"| {n.replace('-', '_')} |" not in text)
    if any(n in names for n in ("pip", "pip-licenses")):
        pytest.skip("a development tool is installed that the list does not cover")
    assert not missing, f"add them to THIRD_PARTY_LICENSES.md: {missing}"


def test_the_adr_index_lists_every_record():
    d = ROOT / "docs/adr"
    index = (d / "README.md").read_text(encoding="utf-8")
    assert all(p.name in index for p in d.glob("[0-9]*.md"))


def test_no_private_data_in_the_new_project_files():
    """No e-mail address, local user path or phone-shaped number in the top-level project docs."""
    for name in ("README.md", "CONTRIBUTING.md", "SECURITY.md", "CODE_OF_CONDUCT.md", "CHANGELOG.md", "NOTICE", "LICENSE",
                 "MODEL_CARD_sv1_D.md", "DATASET_CARD.md", "THIRD_PARTY_LICENSES.md"):
        t = (ROOT / name).read_text(encoding="utf-8")
        assert not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", t), name
        assert not re.search(r"C:\\\\Users|SHARATH", t, re.I), name
        assert not re.search(r"(?<![\d.])[6-9]\d{9}(?!\d)", t), name
