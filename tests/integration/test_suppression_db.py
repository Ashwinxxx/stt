"""The suppression list in the real table (the TEST database, migrated; made-up numbers, a random key per run). Skipped when
the database is not reachable.

    .venv\\Scripts\\python.exe -m pytest tests/integration/test_suppression_db.py -q
"""
import json
import secrets
import threading
import time

import pytest

from runamarga_gateway import suppression as S


def num(i: int) -> str:
    """A made-up number (built here: the history scan looks for phone numbers)."""
    return "98765" + f"{43210 + i}"


@pytest.fixture(scope="module")
def connect():
    from kanglish_stt import db
    try:
        with db.connect(test=True) as c:
            db.migrate(c, only="0005_suppression")
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"test database not reachable: {type(e).__name__}")
    # rows of earlier runs have other keys: the owner-approved way to empty the table
    with db.connect(test=True) as c:
        c.execute("SET suppression.allow_delete = 'owner-approved'")
        c.execute("DELETE FROM suppression_list")
    return lambda: db.connect(test=True)


@pytest.fixture(scope="module")
def key():
    return secrets.token_bytes(32)


@pytest.fixture
def sup(connect, key):
    s = S.Suppression(key, connect=connect, retry_s=0.2)
    yield s
    s.close()


def act(key, number, name="end_call", args=None, **kw):
    return {"at": time.time(), "call_id": f"it-{secrets.token_hex(4)}", "synthetic": False, "name": name,
            "args": args or {"reason": "do_not_call"}, "number_hash": S.number_hash(number, key), **kw}


def test_a_request_is_in_the_table_and_blocks_every_spelling(sup, key):
    assert sup.check("9876543210").allowed
    sup.record(act(key, "9876543210"))
    assert sup.wait()
    for spelling in ("9876543210", "+91 98765 43210", "0919876543210"):
        assert sup.check(spelling) == S.Decision(False, "suppressed:do_not_call")
    assert sup.check(num(1)).allowed


def test_it_is_still_there_for_another_process(connect, key):
    assert not S.Suppression(key, connect=connect).check("9876543210").allowed


def test_another_key_finds_nothing_and_therefore_allows_nobody(connect):
    assert S.Suppression(secrets.token_bytes(32), connect=connect).check(num(1)) == S.Decision(False, "key")


def test_no_number_and_no_word_is_in_the_table(sup, key, connect):
    sup.record(act(key, num(2), "data_deletion_request", {"confirmed": True}))
    assert sup.wait()
    with connect() as c:
        rows = c.execute("SELECT * FROM suppression_list").fetchall()
        cols = {r["column_name"] for r in c.execute("SELECT column_name FROM information_schema.columns WHERE table_name = 'suppression_list'").fetchall()}
    assert "98765" not in json.dumps(rows, default=str)
    assert cols == {"id", "number_hash", "key_id", "reason", "confirmed", "call_id", "source", "synthetic", "asked_at", "created_at"}


def test_the_same_request_is_one_row_also_from_many_threads(sup, key, connect):
    a = act(key, num(3))
    ts = [threading.Thread(target=lambda: S.Suppression(key, connect=connect).insert(S.Suppression.rows_of(a, S.key_id(key))[0])) for _ in range(8)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    with connect() as c:
        assert c.execute("SELECT count(*) AS n FROM suppression_list WHERE call_id = %s", (a["call_id"],)).fetchone()["n"] == 1


@pytest.mark.parametrize("sql", ["UPDATE suppression_list SET reason = 'manual'", "DELETE FROM suppression_list", "TRUNCATE suppression_list"])
def test_the_table_is_append_only(connect, sql):
    import psycopg
    with pytest.raises(psycopg.Error), connect() as c:
        c.execute(sql)
    with connect() as c:
        assert c.execute("SELECT count(*) AS n FROM suppression_list").fetchone()["n"] > 0


@pytest.mark.parametrize("bad", [{"number_hash": "9876543210"}, {"number_hash": None, "key_id": None, "call_id": None}, {"reason": "other"},
                                 {"key_id": None}, {"call_id": "has spaces"}, {"asked_at": None}])
def test_the_table_refuses_what_is_not_a_request(connect, key, bad):
    import psycopg
    from datetime import datetime, timezone
    row = {"number_hash": S.number_hash(num(4), key), "key_id": S.key_id(key), "reason": "manual", "confirmed": None, "call_id": "x",
           "source": "operator", "synthetic": False, "asked_at": datetime.now(timezone.utc), **bad}
    with pytest.raises(psycopg.Error):
        S.Suppression(key, connect=connect).insert(row)


def test_a_test_call_never_blocks_a_real_number(sup, key):
    sup.record(act(key, num(5), synthetic=True))
    assert sup.wait() and sup.check(num(5)).allowed


def test_a_request_without_a_number_waits_for_a_person(sup, key):
    a = {**act(key, num(6)), "number_hash": None}
    sup.record(a)
    assert sup.wait()
    assert a["call_id"] in [r["call_id"] for r in sup.unresolved()] and sup.check(num(6)).allowed
    sup.add("98765 43216", "do_not_call", a["call_id"])
    assert a["call_id"] not in [r["call_id"] for r in sup.unresolved()]
    assert sup.check(num(6)) == S.Decision(False, "suppressed:do_not_call")


def test_status(sup):
    st = sup.status()
    assert st["key_matches"] and st["numbers"] >= 3 and st["synthetic"] == 1 and st["by_reason"]["do_not_call"] >= 2
