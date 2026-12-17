"""Every script must answer -h / --help without doing any work (owner rule 2026-11-19).

Checked statically (AST), never by running a script: on 2026-11-19 a `--help` smoke run executed scripts that ignore
--help; one overwrote the sv1_D training manifest, another emptied the held-out speaker hash list.

A script passes when
  1. at module level it only imports, defines, assigns constants and sets up sys.path (no other calls run on import,
     except a short allow-list of harmless set-up calls), and
  2. its `if __name__ == "__main__":` block handles --help before any work, in one of two ways:
     a. the block starts with the help guard
            if {"-h", "--help"} & set(sys.argv[1:]):
                print(__doc__)
                sys.exit(0)
     b. the entry function builds an argparse parser and calls parse_args / parse_known_args before any statement
        that does something else (argparse prints help and exits inside parse_args).
"""
import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FOLDERS = ("run", "bench", "data", "train", "ops", "tools")
SCRIPTS = sorted(p for f in FOLDERS for p in (ROOT / "scripts" / f).glob("*.py"))

# harmless set-up calls allowed at module level (dotted call names)
SETUP_CALLS = {"sys.path.insert", "sys.path.append", "warnings.filterwarnings", "warnings.simplefilter",
               "os.environ.setdefault", "load_dotenv", "logging.basicConfig", "logging.getLogger",
               "torch.set_float32_matmul_precision", "sys.stdout.reconfigure", "sys.stderr.reconfigure",
               "os.dup", "os.dup2", "os.fdopen",          # worker processes: keep the protocol pipe clean
               "_guard_connect",                          # network_audit: installing the offline guard is its job
               "read_text", "safe_load", "json.loads"}    # reading a config / private map at import
# calls that only build an argparse parser
PARSER_METHODS = {"ArgumentParser", "add_argument", "add_argument_group", "add_mutually_exclusive_group",
                  "add_subparsers", "add_parser", "set_defaults"}


def dotted(node) -> str:
    if isinstance(node, ast.Call):
        node = node.func
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
    return ".".join(reversed(parts))


def calls_in(node):
    return [n for n in ast.walk(node) if isinstance(n, ast.Call)]


# pure helpers: build values, do no work (paths, strings, containers, regexes, environment reads)
PURE = {"str", "int", "float", "bool", "len", "range", "list", "dict", "set", "tuple", "frozenset", "sorted", "zip",
        "enumerate", "Path", "resolve", "joinpath", "with_suffix", "with_name", "as_posix", "compile", "escape",
        "getenv", "get", "join", "format", "lower", "upper", "strip", "split", "replace", "startswith", "endswith",
        "fromkeys", "items", "keys", "values", "abspath", "dirname", "basename", "exists", "is_file", "is_dir",
        "isoformat", "today", "defaultdict", "Counter", "namedtuple", "dataclass", "field", "TypeVar", "cpu_count",
        "rstrip", "lstrip", "encode", "decode", "union", "update", "append", "extend", "add", "max", "min", "sum",
        "any", "all", "map", "filter", "round", "abs", "repr", "ord", "chr", "hex", "partial", "lru_cache"}


def is_setup(name: str) -> bool:
    return name in SETUP_CALLS or name.split(".")[-1] in SETUP_CALLS


def module_level_problems(tree) -> list[str]:
    bad = []
    for s in tree.body:
        if isinstance(s, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant):
            continue  # docstring
        if is_main_block(s):
            continue
        for c in calls_in(s):
            name = dotted(c)
            if is_setup(name) or name.split(".")[-1] in PURE or name in ("os.environ.get", "os.environ.setdefault"):
                continue
            bad.append(f"line {s.lineno}: module-level call {name}()")
    return bad


WRITERS = {"write_text", "write_bytes", "mkdir", "unlink", "rmtree", "run", "Popen", "system", "remove", "rename",
           "replace", "touch", "dump", "save", "to_csv", "copy", "copy2", "copyfile", "move", "main", "connect",
           "from_pretrained", "restore_from", "load_model", "cuda", "urlopen", "get", "post"}


def writes_or_runs(stmt) -> bool:
    return any(dotted(c).split(".")[-1] in WRITERS for c in calls_in(stmt))


def is_main_block(s) -> bool:
    return (isinstance(s, ast.If) and isinstance(s.test, ast.Compare) and dotted(s.test.left) == "__name__"
            and any(isinstance(c, ast.Constant) and c.value == "__main__" for c in s.test.comparators))


def is_help_guard(s) -> bool:
    if not isinstance(s, ast.If):
        return False
    src = ast.unparse(s.test)
    exits = any(dotted(c) in ("sys.exit", "exit", "SystemExit") for c in calls_in(s)) or any(
        isinstance(n, ast.Raise) for n in ast.walk(s))
    return ("--help" in src and "sys.argv" in src) and exits


def parser_only(stmt, parsers: set[str]) -> bool:
    """True when the statement only builds the argparse parser."""
    for c in calls_in(stmt):
        name = dotted(c)
        last = name.split(".")[-1]
        if last in PARSER_METHODS or last in ("parse_args", "parse_known_args"):
            continue
        if name in ("str", "int", "float", "Path", "list", "tuple", "sorted", "dict", "set", "len", "range",
                    "argparse.FileType", "join", "format", "getenv", "os.getenv", "os.environ.get",
                    "Out.add_flag"):       # adds --write only (kanglish_stt.dryrun, 2026-12-01)
            continue
        if last in ("join", "format", "get", "keys", "items", "values", "lower", "upper", "strip", "split"):
            continue
        return False
    return True


def parses_first(fn, funcs) -> bool | None:
    """True: parse_args comes before any work; False: work comes first; None: no parse_args in this body."""
    parsers: set[str] = set()
    for s in fn.body:
        if isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant):
            continue
        names = {dotted(c).split(".")[-1] for c in calls_in(s)}
        if names & {"parse_args", "parse_known_args"}:
            return True
        if is_help_guard(s):
            return True
        if parser_only(s, parsers):
            continue
        # a call to a local function that itself parses first (e.g. args = parse_cli())
        local = [funcs[n] for n in (dotted(c) for c in calls_in(s)) if n in funcs]
        if local and len(calls_in(s)) == len(local) and all(parses_first(f, funcs) for f in local):
            return True
        return False
    return None


def help_problem(tree) -> str | None:
    funcs = {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    mains = [s for s in tree.body if is_main_block(s)]
    if not mains:
        return None  # a helper module (imported by other scripts), nothing runs
    body = [s for s in mains[-1].body if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))]
    if body and is_help_guard(body[0]):
        return None
    for s in body:
        if parser_only(s, set()) and not any(dotted(c) in funcs for c in calls_in(s)):
            if {dotted(c).split(".")[-1] for c in calls_in(s)} & {"parse_args", "parse_known_args"}:
                return None
            continue
        entry = [funcs[dotted(c)] for c in calls_in(s) if dotted(c) in funcs]
        if not entry:
            return f"line {s.lineno}: the __main__ block does work before handling --help"
        verdict = parses_first(entry[0], funcs)
        if verdict:
            return None
        return (f"{entry[0].name}() does work before parsing arguments" if verdict is False
                else f"{entry[0].name}() never parses arguments, so --help would run it")
    return "empty __main__ block"


@pytest.mark.parametrize("path", SCRIPTS, ids=lambda p: p.relative_to(ROOT).as_posix())
def test_script_answers_help_without_work(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    problems = module_level_problems(tree)
    hp = help_problem(tree)
    if hp:
        problems.append(hp)
    assert not problems, "; ".join(problems)


def test_scripts_found():
    assert len(SCRIPTS) > 50   # 59 after the 2026-11-21 cleanup (engines, archive and the brain removed)


def test_checker_catches_the_2026_11_19_case():
    """build_sv1_D_data.py as it was: main() did work and read no arguments."""
    src = '"""doc"""\nimport sys\n\ndef main():\n    build()\n    return 0\n\nif __name__ == "__main__":\n    sys.exit(main())\n'
    assert help_problem(ast.parse(src))
    guarded = src.replace('if __name__ == "__main__":\n',
                          'if __name__ == "__main__":\n    if {"-h", "--help"} & set(sys.argv[1:]):\n'
                          '        print(__doc__)\n        sys.exit(0)\n')
    assert help_problem(ast.parse(guarded)) is None
    parsed = src.replace("    build()\n", "    ap = argparse.ArgumentParser()\n    ap.parse_args()\n    build()\n")
    assert help_problem(ast.parse(parsed)) is None
    late = src.replace("    build()\n", "    build()\n    ap = argparse.ArgumentParser()\n    ap.parse_args()\n")
    assert help_problem(ast.parse(late))
