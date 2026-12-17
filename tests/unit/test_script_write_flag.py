"""Scripts that change files do so only with --write; without it they list what they would change (owner rule
2026-11-21, docs/STT_BACKLOG.md item 1; kanglish_stt.dryrun). Static (AST): no script is run.

A script "writes" when it calls a file-changing function (write_text, open(..., "w"), mkdir, unlink, shutil.copy, ...,
or a library writer such as write_manifest / save_wav16). It complies when it has the --write flag (Out.add_flag) and
every change goes through an Out (`out = Out(args.write)`; out.text / out.open / out.manifest / ...).
TODO lists the writing scripts not converted yet; it may only shrink.
"""
import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = sorted(p for p in (ROOT / "scripts").rglob("*.py") if "__pycache__" not in p.parts)

DIRECT = {"write_text", "write_bytes", "mkdir", "makedirs", "unlink", "rmdir", "rmtree", "remove", "rename", "copy",
          "copy2", "copyfile", "copytree", "move", "savez", "savez_compressed", "save", "to_csv", "touch",
          "symlink_to", "hardlink_to"}
LIBRARY = {"write_manifest", "save_wav16", "save_wav"}       # kanglish_stt functions that write files

# not converted yet (2026-12-01); remove a script here when it is converted
TODO: set[str] = {
    "scripts/bench/check_text_overlap.py",
    "scripts/bench/echo_options.py",
    "scripts/bench/endpointer_sweep.py",
    "scripts/bench/eval_gate.py",
    "scripts/bench/gate_report.py",
    "scripts/bench/gateway_acceptance.py",
    "scripts/bench/latency_bench.py",
    "scripts/bench/live_latency_check.py",
    "scripts/bench/paired_compare.py",
    "scripts/bench/report_by_sentence_type.py",
    "scripts/bench/score_seen_unseen.py",
    "scripts/bench/turn_analyse.py",
    "scripts/bench/turn_study.py",
    "scripts/bench/vaani_en_check.py",
    "scripts/ops/db.py",
    "scripts/ops/pg_setup.py",
    "scripts/run/aec_worker.py",
    "scripts/run/mytest_server.py",
    "scripts/run/replay_session.py",
    "scripts/tools/check_private_names.py",
    "scripts/tools/file_guide.py",
    "scripts/train/fetch_models.py",
    "scripts/train/finetune_nemo.py",
    "scripts/train/rebuild_sravaani1_nemo.py",
}


def _name(f) -> str:
    return f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""


def _mode(call) -> str:
    if len(call.args) > 1 and isinstance(call.args[1], ast.Constant):
        return str(call.args[1].value)
    return next((str(k.value.value) for k in call.keywords if k.arg == "mode" and isinstance(k.value, ast.Constant)), "r")


def audit(path: Path) -> tuple[list[str], bool]:
    """(direct writes outside an Out, has the --write flag)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    outs = {t.id for n in ast.walk(tree) if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call)
            and _name(n.value.func) == "Out" for t in n.targets if isinstance(t, ast.Name)}
    found = []
    for n in ast.walk(tree):
        if not isinstance(n, ast.Call):
            continue
        f, name = n.func, _name(n.func)
        if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id in outs:
            continue                                         # out.mkdir(...), out.open(...): through the Out
        if name == "open" and any(c in _mode(n) for c in "wax+"):
            found.append(f"open(..., {_mode(n)!r}) line {n.lineno}")
        elif name in DIRECT or name in LIBRARY:
            if name == "save" and not (isinstance(f, ast.Attribute) and _name(f.value) in ("np", "numpy", "torch")):
                continue                                     # only np.save / torch.save
            if name == "remove" and not (isinstance(f, ast.Attribute) and _name(f.value) == "os"):
                continue                                     # list.remove / set.remove: os.remove only
            if name in ("copy", "copy2", "copyfile", "copytree", "move") and len(n.args) < 2:
                continue                                     # dict.copy() / list.copy(): shutil takes (src, dst)
            found.append(f"{name}() line {n.lineno}")
        elif name == "replace" and isinstance(f, ast.Attribute) and len(n.args) == 1 and not n.keywords:
            found.append(f"Path.replace() line {n.lineno}")  # str.replace takes two
        elif name == "write" and isinstance(f, ast.Attribute) and _name(f.value) in ("sf", "soundfile"):
            found.append(f"soundfile.write() line {n.lineno}")
    src = path.read_text(encoding="utf-8")
    flag = "Out.add_flag(" in src or '"--write"' in src
    return found, flag


def rel(p: Path) -> str:
    return p.relative_to(ROOT).as_posix()


AUDIT = {rel(p): audit(p) for p in SCRIPTS}
WRITING = {k for k, (found, flag) in AUDIT.items() if found or flag}


@pytest.mark.parametrize("script", sorted(WRITING - TODO))
def test_a_writing_script_changes_files_only_through_out_with_write(script):
    found, flag = AUDIT[script]
    assert flag, f"{script}: no --write flag (kanglish_stt.dryrun.Out.add_flag)"
    assert not found, f"{script}: changes files outside an Out: {found}"


def test_todo_only_shrinks():
    missing = sorted(TODO - set(AUDIT))
    assert not missing, f"TODO names scripts that no longer exist: {missing}"
    done = sorted(s for s in TODO if AUDIT[s][1] and not AUDIT[s][0])
    assert not done, f"converted: remove from TODO: {done}"


def test_progress_report(capsys):
    print(f"\n--write: {len(WRITING - TODO)} writing scripts converted, {len(TODO)} to go")


def test_the_checker_sees_a_direct_write(tmp_path):
    p = tmp_path / "x.py"
    p.write_text("from pathlib import Path\nPath('a').write_text('b')\nwith open('c', 'w') as f:\n    f.write('d')\n"
                 "import shutil\nshutil.copy2('a', 'b')\nPath('t').replace('u')\n'x'.replace('a', 'b')\n",
                 encoding="utf-8")
    found, flag = audit(p)
    assert len(found) == 4 and not flag
    p.write_text("from kanglish_stt.dryrun import Out\nimport argparse\nap = argparse.ArgumentParser()\n"
                 "Out.add_flag(ap)\nout = Out(ap.parse_args().write)\nout.text('a', 'b')\nout.mkdir('d')\n"
                 "with out.open('c') as f:\n    f.write('d')\n", encoding="utf-8")
    assert audit(p) == ([], True)


# ---------------------------------------------------------------- the helper itself
def test_dry_run_writes_nothing_and_write_does(tmp_path, capsys):
    import sys
    sys.path.insert(0, str(ROOT / "src"))
    from kanglish_stt.dryrun import Out
    (tmp_path / "old.txt").write_text("keep", encoding="utf-8")

    def run(out):
        out.mkdir(tmp_path / "d")
        out.text(tmp_path / "d" / "a.txt", "x")
        with out.open(tmp_path / "b.jsonl", "w") as f:
            f.write("{}\n")
        out.json(tmp_path / "c.json", {"a": 1})
        out.copy(tmp_path / "old.txt", tmp_path / "copy.txt")
        out.unlink(tmp_path / "old.txt")
        out.manifest(tmp_path / "m.jsonl", [{"id": "1", "audio_filepath": "a.wav", "duration": 1.0, "text": "t"}])
        return out.done()
    before = sorted(p.name for p in tmp_path.rglob("*"))
    assert run(Out(False)) == 7
    assert sorted(p.name for p in tmp_path.rglob("*")) == before            # nothing created, nothing deleted
    assert "nothing was written" in capsys.readouterr().out
    assert run(Out(True)) == 7
    assert (tmp_path / "d" / "a.txt").read_text(encoding="utf-8") == "x" and not (tmp_path / "old.txt").exists()
    assert (tmp_path / "copy.txt").read_text(encoding="utf-8") == "keep" and (tmp_path / "m.jsonl").exists()


def test_out_open_refuses_reading(tmp_path):
    import sys
    sys.path.insert(0, str(ROOT / "src"))
    from kanglish_stt.dryrun import Out
    with pytest.raises(ValueError):
        Out(True).open(tmp_path / "a", "r")
