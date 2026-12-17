"""Pure helpers of the voice test tool (scripts/run/mytest_server.py); the models are not loaded."""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
pytest.importorskip("fastapi")
spec = importlib.util.spec_from_file_location("mytest_server", ROOT / "scripts/run/mytest_server.py")
srv = importlib.util.module_from_spec(spec)
sys.modules["mytest_server"] = srv
spec.loader.exec_module(srv)


def test_script_mix_counts_letters():
    m = srv.script_mix("loan ಬೇಕು")
    assert m["latin"] == round(100 * 4 / 8, 1) and m["kannada"] == 50.0 and m["other"] == 0.0
    assert srv.script_mix("")["latin"] == 0.0
    assert srv.script_mix("नमस्ते")["other"] == 100.0


def test_word_diff_marks_missed_extra_and_script():
    d = srv.word_diff("gold loan ಬೇಕು sir", "ಗೋಲ್ಡ್ loan ಬೇಕಿತ್ತು sir please")
    ops = [(x["op"], x["w"]) for x in d]
    assert ("script", "ಗೋಲ್ಡ್") in ops and ("same", "loan") in ops and ("same", "sir") in ops
    assert ("miss", "ಬೇಕು") in ops and ("extra", "ಬೇಕಿತ್ತು") in ops and ("extra", "please") in ops


def test_confidence_attached_only_when_counts_match():
    toks = srv.with_conf([{"w": "a"}, {"w": "b"}], [0.9, 0.4])
    assert toks[1]["low"] and not toks[0]["low"]
    assert "conf" not in srv.with_conf([{"w": "a"}], [0.9, 0.4])[0]
