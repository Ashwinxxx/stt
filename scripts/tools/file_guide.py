"""Generate docs/FILE_GUIDE.md: one entry per live file (code, scripts, configs, migrations, docs).

    .venv\\Scripts\\python.exe -X utf8 scripts\\tools\\file_guide.py

Per file, from the file itself (so the guide stays true when code changes): what it does (its docstring / header
comment, first lines), what it uses (project modules, configs), who uses it (files that import or name it), how to run
it (scripts), and its main functions / classes with their one-line descriptions. The hand-written part (the core files
explained simply) lives between the MANUAL markers and is kept when the file is regenerated.
Skipped: tests (listed per folder), data, models, logs, venvs.
"""
import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/FILE_GUIDE.md"
MANUAL = ("<!-- MANUAL START -->", "<!-- MANUAL END -->")

GROUPS = [
    ("STT package: service (live pipeline)", "src/kanglish_stt/service/*.py"),
    ("STT package: text, slots, scoring, data", "src/kanglish_stt/*.py"),
    ("STT package: model wrappers", "src/kanglish_stt/models/*.py"),
    ("STT package: benchmark", "src/kanglish_stt/bench/*.py"),
    ("STT package: live demo", "src/kanglish_stt/demo/*.py"),
    ("Scripts: run (service, demo, voice tool, replay)", "scripts/run/*.py"),
    ("Scripts: bench (benchmark, eval gate, regression)", "scripts/bench/*.py"),
    ("Scripts: data (data and test-set builds)", "scripts/data/*.py"),
    ("Scripts: train (training)", "scripts/train/*.py"),
    ("Scripts: ops (database, real calls)", "scripts/ops/*.py"),
    ("Scripts: tools (safety checks, helpers)", "scripts/tools/*.py"),
    ("Scheduled-task wrapper", "scripts/*.cmd"),
    ("Configs", "configs/*.yaml"),
    ("Configs: other", "configs/*.json"),
    ("Configs: training (live recipes)", "configs/finetune/*.yaml"),
    ("Database migrations", "db/migrations/*.sql"),
    ("Docs", "docs/*.md"),
    ("Docs: plans", "docs/plans/*.md"),
    ("Demo page (browser)", "src/kanglish_stt/demo/static/*.js"),
]


def rel(p: Path) -> str:
    return p.relative_to(ROOT).as_posix()


def module_name(p: Path) -> str | None:
    r = p.relative_to(ROOT).with_suffix("")
    parts = r.parts
    if parts[0] == "src":
        return ".".join(parts[1:]).removesuffix(".__init__")
    if parts[0] == "scripts" and len(parts) in (2, 3):
        return parts[-1]
    return None


def summary(p: Path, max_lines: int = 3) -> str:
    text = p.read_text(encoding="utf-8", errors="replace")
    if p.suffix == ".py":
        try:
            doc = ast.get_docstring(ast.parse(text)) or ""
        except SyntaxError:
            doc = ""
        lines = [l.strip() for l in doc.split("\n\n")[0].splitlines() if l.strip()]
    elif p.suffix in (".yaml", ".sql", ".cmd"):
        lines = []
        for l in text.splitlines():
            s = l.strip()
            if s.startswith(("#", "--", "rem ")):
                lines.append(re.sub(r"^(#|--|rem)\s?", "", s))
            elif s and lines:
                break
            elif s.startswith("@echo"):
                continue
            elif s:
                break
    elif p.suffix == ".js":
        lines = [re.sub(r"^//\s?", "", l.strip()) for l in text.splitlines()[:6] if l.strip().startswith("//")]
    elif p.suffix == ".md":
        body = [l for l in text.splitlines() if l.strip() and not l.startswith("#") and not l.startswith(">")]
        lines = body[:1]
        title = next((l.lstrip("# ").strip() for l in text.splitlines() if l.startswith("# ")), "")
        lines = [f"**{title}**. " + (lines[0] if lines else "")] if title else lines
    elif p.suffix == ".json":
        lines = ["JSON data (see the docs that name it)."]
    else:
        lines = []
    s = " ".join(lines[:max_lines])
    return (s[:420] + " …") if len(s) > 420 else s


def functions(p: Path) -> list[str]:
    if p.suffix != ".py":
        return []
    try:
        tree = ast.parse(p.read_text(encoding="utf-8"))
    except SyntaxError:
        return []
    out = []
    for n in tree.body:
        if isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)) and not n.name.startswith("_"):
            d = (ast.get_docstring(n) or "").strip().splitlines()
            first = d[0] if d else ""
            kind = "class" if isinstance(n, ast.ClassDef) else "def"
            out.append(f"`{n.name}` ({kind}){': ' + first if first else ''}")
            if isinstance(n, ast.ClassDef):
                for m in n.body:
                    if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and not m.name.startswith("_"):
                        md = (ast.get_docstring(m) or "").strip().splitlines()
                        out.append(f"&nbsp;&nbsp;`{n.name}.{m.name}`{': ' + md[0] if md else ''}")
    return out


def project_imports(p: Path) -> list[str]:
    if p.suffix != ".py":
        return []
    text = p.read_text(encoding="utf-8")
    mods = set(re.findall(r"^\s*(?:from|import)\s+((?:kanglish_stt|runamarga_gateway)(?:\.\w+)*)", text, re.M))
    for m in re.findall(r"^\s*(?:from|import)\s+(\w+)\b(?:.*noqa: E402)?", text, re.M):
        hit = [q for q in (ROOT / "scripts").glob(f"*/{m}.py") if "archive" not in q.parts]
        if hit:                                     # a script imported from one of the scripts/<job>/ folders
            mods.add(rel(hit[0]).removesuffix(".py"))
    cfgs = set(re.findall(r"configs/[\w/.-]+\.(?:yaml|json)", text))
    return sorted(mods) + sorted(cfgs)


def main() -> int:
    files = []
    for title, pattern in GROUPS:
        found = sorted(p for p in ROOT.glob(pattern) if p.is_file() and p.name != "__init__.py" or
                       (p.name == "__init__.py" and p.stat().st_size > 200))
        files.append((title, [p for p in found if "archive" not in p.parts]))
    corpus = {p: p.read_text(encoding="utf-8", errors="replace") for _, fs in files for p in fs}
    corpus.update({p: p.read_text(encoding="utf-8", errors="replace") for p in ROOT.glob("tests/**/*.py")})

    def users(p: Path) -> list[str]:
        mod, name = module_name(p), p.name
        pats = [re.escape(name)]
        if mod:
            pats.append(rf"\b{re.escape(mod)}\b")
            if "scripts" in p.parts:
                pats.append(rf"(?:import|from)\s+{re.escape(mod)}\b")
        rx = re.compile("|".join(pats))
        hits = sorted({rel(q) for q, t in corpus.items() if q != p and rx.search(t)})
        return hits

    old = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
    manual = old[old.index(MANUAL[0]):old.index(MANUAL[1]) + len(MANUAL[1])] if MANUAL[0] in old else \
        f"{MANUAL[0]}\n\n(write the core-file explanations here)\n\n{MANUAL[1]}"
    lines = ["# File guide", "",
             "Every live file of the project: what it does, what it uses, who uses it. Part 1 explains the core files "
             "simply (hand-written); Part 2 is generated from the files themselves by `scripts/tools/file_guide.py` (re-run "
             "it after changes). End-to-end flow: [CODE_WALKTHROUGH.md](CODE_WALKTHROUGH.md). Map: "
             "[PROJECT_OVERVIEW.md](PROJECT_OVERVIEW.md).", "", manual, "", "# Part 2: every file (generated)", ""]
    total = 0
    for title, fs in files:
        if not fs:
            continue
        lines += [f"## {title}", ""]
        for p in fs:
            total += 1
            s = summary(p) or "(no description in the file)"
            lines.append(f"### `{rel(p)}`")
            lines.append(s)
            uses = project_imports(p)
            if uses:
                lines.append(f"- **Uses:** {', '.join(f'`{u}`' for u in uses)}")
            us = users(p)
            code = [u for u in us if not u.endswith(".md")]
            docs = [u for u in us if u.endswith(".md")]
            for label, items in (("Used by (code)", code), ("Mentioned in (docs)", docs)):
                if items:
                    more = f" (+{len(items) - 8} more)" if len(items) > 8 else ""
                    lines.append(f"- **{label}:** {', '.join(f'`{u}`' for u in items[:8])}{more}")
            fn = functions(p)
            if fn:
                lines.append("- **Main functions / classes:**<br>" + "<br>".join(fn[:14])
                             + (f"<br>… +{len(fn) - 14} more" if len(fn) > 14 else ""))
            lines.append("")
    tests = sorted(ROOT.glob("tests/unit/*.py")) + sorted(ROOT.glob("tests/integration/*.py"))
    lines += ["## Tests", "", "STT: `tests/unit`, `tests/integration` (STT venv: `.venv\\Scripts\\python.exe -m pytest`). "
              "The brain and its tests live in the Runamarga-LLM repo.", ""]
    for p in tests:
        lines.append(f"- `{rel(p)}`: {summary(p, 1) or '–'}")
    lines.append("")
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{total} files + {len(tests)} test files -> {rel(OUT)}")
    return 0


if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]):   # answer --help without doing any work (tests/unit/test_script_help_safety.py)
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
