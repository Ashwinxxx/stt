"""The suppression list: number hashes, fail-closed checks, the gateway's hooks. A stand-in database, made-up numbers (98765
4321x: nobody's). The real table: tests/integration/test_suppression_db.py."""
import asyncio
import json
import threading
import time
from contextlib import contextmanager

import pytest

from runamarga_gateway import suppression as S
from runamarga_gateway.call import CallMeta
from runamarga_gateway.suppression import Suppression, normalise, number_hash
from test_gateway import Sink, _wait
from test_gateway_compliance import DELETE, END, B, call_of
from test_gateway_turns import cand, final

KEY, NUM = b"k" * 32, "+91 98765 43210"


def num(i: int) -> str:
    """A made-up number (built here: the history scan looks for phone numbers)."""
    return "98765" + f"{43210 + i}"


class FakeDb:
    """What the three statements of suppression.py do, in memory. down: every connection fails."""

    def __init__(self):
        self.rows, self.down, self.lock, self.threads = [], False, threading.Lock(), set()

    @contextmanager
    def __call__(self):
        self.threads.add(threading.current_thread().name)
        if self.down:
            raise OSError("no database")
        yield self

    def execute(self, sql, args=None):
        with self.lock:
            if sql.startswith("INSERT"):
                k = lambda r: (r["number_hash"], r["reason"], r["call_id"], bool(r["confirmed"]), r["source"])    # noqa: E731
                if not any(k(r) == k(args) for r in self.rows):
                    self.rows.append(dict(args))
                self.got = []
            elif "key_id <> " in sql:
                self.got = [r for r in self.rows if r["key_id"] and r["key_id"] != args[0]]
            else:
                assert "synthetic" in sql
                self.got = [r for r in self.rows if r["number_hash"] == args[0] and not ("NOT synthetic" in sql and r["synthetic"])]
        return self

    def fetchone(self):
        return self.got[0] if self.got else None


def make(key=KEY, **kw):
    db = FakeDb()
    return Suppression(key, connect=db, retry_s=0.05, **kw), db


def action(name="end_call", reason="do_not_call", number=NUM, **kw):
    args = {"reason": reason} if name == "end_call" else {"confirmed": reason == "confirmed"}
    return {"at": time.time(), "call_id": "c1", "synthetic": False, "name": name, "args": args, "do_not_call": True,
            "number_hash": number_hash(number, KEY) if number else None, **kw}


# ---------------------------------------------------------------------------------------------- numbers, hashes, key
@pytest.mark.parametrize("spelling", ["9876543210", "09876543210", "+919876543210", "919876543210", "00919876543210", "+91-98765-43210",
                                      "(+91) 98765 43210", " 98765 43210 ", "0 98765 43210", "0919876543210"])
def test_every_spelling_of_a_number_has_one_hash(spelling):
    assert normalise(spelling) == "919876543210" and number_hash(spelling, KEY) == number_hash(NUM, KEY)


@pytest.mark.parametrize("bad", ["", None, "12345", "5876543210", "98765432101", "+91 12", "+91 0876543210", "abc", "98765x43210", 9876543210,
                                 "+0123456789", "98765+43210", "9" * 40, "sir", "+", "0000000000"])
def test_what_is_not_a_number_raises(bad):
    with pytest.raises(ValueError):
        normalise(bad)


def test_other_countries_and_landlines():
    assert normalise("+14155550100") == "14155550100" == normalise("0014155550100")
    assert normalise("080 1234 5678") == "918012345678" == normalise("+91 80 1234 5678")


def test_the_hash_needs_the_key_and_is_not_the_number():
    h = number_hash(NUM, KEY)
    assert len(h) == 64 and "9876543210" not in h and h != number_hash(NUM, b"x" * 32) and h == number_hash(NUM, KEY)


def test_the_key_file(tmp_path):
    p = tmp_path / "private" / "k"
    with pytest.raises(S.SuppressionError):
        S.load_key(p)
    S.create_key(p)
    key = S.load_key(p)
    assert len(key) == 32 and len(S.key_id(key)) == 8 and S.key_id(key) != S.key_id(KEY) and key.hex() not in S.key_id(key)
    with pytest.raises(FileExistsError):
        S.create_key(p)                                          # never a second key
    for bad in ("zz", "ab", ""):
        p.write_text(bad, encoding="ascii")
        with pytest.raises(S.SuppressionError):
            S.load_key(p)


def test_the_key_file_is_outside_git():
    import subprocess
    rel = S.KEY_FILE.relative_to(S.ROOT).as_posix()
    assert subprocess.run(["git", "check-ignore", "-q", rel], cwd=S.ROOT).returncode == 0


@pytest.mark.parametrize("cid,kept", [("CA12ab-x.1", "CA12ab-x.1"), ("a b/c", "a_b_c"), ("+919876543210", "phone-like-id"), ("98765 43210", "phone-like-id"),
                                      ("rtp-123456789", "rtp-123456789"), ("12345", "12345"), (None, None), ("x" * 300, "x" * 128)])
def test_a_call_id_is_never_a_phone_number(cid, kept):
    assert S.safe_call_id(cid) == kept


# ---------------------------------------------------------------------------------------------- before a call
def test_a_suppressed_number_is_not_allowed_in_any_spelling():
    s, db = make()
    assert s.check("98765 43211") == S.Decision(True, "ok")
    s.add(NUM, "do_not_call")
    for spelling in ("9876543210", "+919876543210", "0919876543210"):
        assert s.check(spelling) == S.Decision(False, "suppressed:do_not_call")
    assert s.check(None, number_hash(NUM, KEY)).allowed is False
    assert s.check("98765 43211").allowed
    assert "9876543210" not in json.dumps(db.rows, default=str)


def test_whatever_cannot_be_checked_is_not_allowed():
    s, db = make()
    assert s.check("not a number") == S.Decision(False, "number") == s.check(None) == s.check(None, "abc")
    db.down = True
    assert s.check(num(1)) == S.Decision(False, "database")
    assert make(key=None)[0].check(num(1)) == S.Decision(False, "key")
    s, db = make()
    db.rows.append({"number_hash": "0" * 64, "key_id": "ffffffff", "synthetic": False, "reason": "manual"})
    assert s.check(num(1)) == S.Decision(False, "key")       # the table was filled with another key


def test_a_test_call_never_blocks_a_real_number():
    s, db = make()
    s.record(action(synthetic=True))
    assert s.wait() and len(db.rows) == 1 and s.check(NUM).allowed
    s.close()


# ---------------------------------------------------------------------------------------------- after a call
@pytest.mark.parametrize("a,reason,confirmed", [
    (action(), "do_not_call", None), (action("data_deletion_request", "confirmed"), "data_deletion_request", True),
    (action("data_deletion_request", ""), "data_deletion_request", False),
    (action(reason="data_deletion_request"), "data_deletion_request", None)])
def test_what_goes_into_the_table(a, reason, confirmed):
    s, db = make()
    s.record(a)
    assert s.wait() and s.written == 1
    r = db.rows[0]
    assert (r["reason"], r["confirmed"], r["call_id"], r["source"]) == (reason, confirmed, "c1", "gateway")
    assert r["number_hash"] == number_hash(NUM, KEY) and r["key_id"] == S.key_id(KEY) and r["asked_at"].tzinfo
    assert set(r) == {"number_hash", "key_id", "reason", "confirmed", "call_id", "source", "synthetic", "asked_at"}   # nothing else is kept
    assert s.check(NUM).allowed is False
    s.close()


@pytest.mark.parametrize("a", [action(reason="not_interested"), action(reason="consent_refused"), {"name": "no_voice", "args": {"lang": "hi"}},
                               {"name": "handoff", "args": {}}, {}])
def test_other_actions_suppress_nobody(a):
    s, db = make()
    s.record(a)
    assert s.waiting == 0 and not db.rows
    s.close()


def test_a_request_blocks_at_once_and_survives_a_database_that_is_away():
    s, db = make()
    db.down = True
    s.record(action())
    s.record(action("data_deletion_request", "confirmed", number=num(9)))
    assert not s.wait(0.3) and s.waiting == 2 and s.errors >= 2       # it keeps trying
    db.down = False
    assert s.wait() and {r["reason"] for r in db.rows} == {"do_not_call", "data_deletion_request"}
    s.close()


def test_a_waiting_number_is_blocked_although_the_table_does_not_have_it_yet():
    s, db = make()
    hold, real = threading.Event(), s.insert
    s.insert = lambda r: (hold.wait(5), real(r))
    s.record(action())
    assert s.check(NUM) == S.Decision(False, "suppressed:waiting") and not db.rows
    hold.set()
    assert s.wait() and s.check(NUM) == S.Decision(False, "suppressed:do_not_call")
    s.close()


def test_a_row_the_table_refuses_does_not_hold_up_the_others():
    s, db = make()
    real = s.insert

    def insert(r):
        if r["call_id"] == "bad":
            raise ValueError("refused by the table")
        real(r)
    s.insert = insert
    s.record(action(call_id="bad"))
    for i in range(4):
        s.record(action(number=num(i), call_id=f"c{i}"))
    assert _until(lambda: len(db.rows) == 4) and s.waiting == 1
    s.close(0.1)


def _until(cond, limit=5):
    end = time.monotonic() + limit
    while not cond() and time.monotonic() < end:
        time.sleep(0.01)
    return cond()


def test_the_same_request_twice_is_one_row():
    s, db = make()
    for _ in range(3):
        s.record(action())
    assert s.wait() and len(db.rows) == 1
    s.close()


def test_the_spool_is_read_again_after_a_restart(tmp_path):
    f = tmp_path / "a.jsonl"
    lines = [json.dumps(action()), json.dumps({"name": "no_voice", "args": {}}), "[]", "{cut", json.dumps(action(number=None, call_id="c9"))]
    f.write_text("\n".join(lines), encoding="utf-8")
    s, db = make()
    assert s.sync(f) == 2 and s.wait()
    assert [(r["call_id"], r["number_hash"] is None, r["key_id"] is None) for r in db.rows] == [("c1", False, False), ("c9", True, True)]
    assert s.sync(f) == 2 and s.wait() and len(db.rows) == 2             # again: nothing new
    assert s.sync(tmp_path / "none") == 0
    s.close()


# ---------------------------------------------------------------------------------------------- the gateway
def _gateway(tmp_path, monkeypatch, key=True):
    from runamarga_gateway import server as V
    monkeypatch.setattr(S, "KEY_FILE", tmp_path / "key")
    if key:
        (tmp_path / "key").write_text(KEY.hex(), encoding="ascii")
    cfg = V.GatewayConfig(stt="scripted", scripted_texts=("hello",), brain="echo", audiosocket_port=0, rtp_port=0, tick_s=0.002,
                          actions_log=str(tmp_path / "actions.jsonl"), suppression=True)
    app = V.create_app(cfg)
    gw, db = app.state.gateway, FakeDb()
    gw.suppression._connect, gw.suppression.retry_s = db, 0.05
    return app, gw, db


def _ws_call(c, **params):
    """Connects like a telephony provider; (messages until the first agent audio or hang-up, call id)."""
    got = []
    with c.websocket_connect("/v1/media?dialect=twilio") as ws:
        ws.send_text(json.dumps({"event": "start", "start": {"streamSid": "S1", "callSid": "C1", "mediaFormat": {
            "encoding": "audio/x-mulaw", "sampleRate": 8000}, "customParameters": {"consent": "given", "synthetic": "true", **params}}}))
        m = json.loads(ws.receive_text())
        got.append(m["event"])
    return got


def test_an_outbound_call_to_a_suppressed_number_says_nothing_and_hangs_up(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    app, gw, db = _gateway(tmp_path, monkeypatch)
    with TestClient(app) as c:
        assert _ws_call(c, call_id="ok", direction="outbound", number=num(1)) == ["media"]
        gw.suppression.add(NUM, "do_not_call")
        assert _ws_call(c, call_id="no", direction="outbound", number="09876543210") == ["mark"]
        assert gw.calls["no"].refused == "suppressed:do_not_call" and gw.calls["no"].outbound_frames == 0
        assert c.get("/v1/calls/no/timeline").json()["refused"] == "suppressed:do_not_call"
        # outbound and the number is missing, unreadable or cannot be checked: no
        assert _ws_call(c, call_id="n1", direction="outbound") == ["mark"] and gw.calls["n1"].refused == "number"
        assert _ws_call(c, call_id="n2", direction="outbound", number="x") == ["mark"]
        db.down = True
        assert _ws_call(c, call_id="n3", direction="outbound", number=num(1)) == ["mark"] and gw.calls["n3"].refused == "database"
        db.down = False
        # not marked outbound: checked when a number came with it; an inbound call is the caller's own wish
        assert _ws_call(c, call_id="u1", number="9876543210") == ["mark"]
        assert _ws_call(c, call_id="i1", direction="inbound", number="9876543210") == ["media"]
        assert _ws_call(c, call_id="u2") == ["media"]
        gw.suppression.close(0.1)


def test_the_dialler_asks_before_it_dials(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    app, gw, db = _gateway(tmp_path, monkeypatch)
    with TestClient(app) as c:
        ask = lambda **b: c.post("/v1/outbound/check", json=b).json()                         # noqa: E731
        assert ask(number="9876543210") == {"allowed": True, "why": "ok"}
        gw.suppression.add(NUM, "data_deletion_request")
        assert ask(number="+91 98765 43210") == {"allowed": False, "why": "suppressed:data_deletion_request"}
        assert ask() == ask(number="?") == {"allowed": False, "why": "number"}
        db.down = True
        assert ask(number=num(9)) == {"allowed": False, "why": "database"}
        assert c.get("/health").json()["suppression"] == {"key": True, "waiting": 0}
        gw.suppression.close(0.1)


def test_without_the_list_or_the_key_nobody_is_called(tmp_path, monkeypatch, capsys):
    from fastapi.testclient import TestClient
    from runamarga_gateway.server import GatewayConfig, create_app
    with TestClient(create_app(GatewayConfig(stt="scripted", brain="echo", audiosocket_port=0, rtp_port=0))) as c:
        assert c.post("/v1/outbound/check", json={"number": "9876543210"}).json() == {"allowed": False, "why": "off"}
    app, gw, db = _gateway(tmp_path, monkeypatch, key=False)
    with TestClient(app) as c:
        assert c.post("/v1/outbound/check", json={"number": "9876543210"}).json() == {"allowed": False, "why": "key"}
        assert "No outbound call will be allowed" in capsys.readouterr().err
    with pytest.raises(ValueError):
        create_app(GatewayConfig(stt="scripted", brain="echo", suppression=True))              # needs the spool
    assert GatewayConfig.load(stt="scripted").suppression is True


def test_the_number_is_hashed_when_it_comes_in_and_kept_nowhere(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    app, gw, db = _gateway(tmp_path, monkeypatch)
    with TestClient(app) as c:
        c.post("/v1/calls/meta", json={"call_id": "m1", "number": NUM, "direction": "outbound"})
        assert "number" not in gw.meta["m1"] and "98765" not in json.dumps(gw.meta)
        m = gw.meta_for("m1", "m1", "slin16", "audiosocket")
        assert m.number_hash == number_hash(NUM, KEY) and m.has_number and m.direction == "outbound"
        _ws_call(c, call_id="w1", number="9876543210")
        assert gw.calls["w1"].meta.number_hash == number_hash(NUM, KEY) and "98765" not in repr(gw.calls["w1"].meta)
        assert "98765" not in json.dumps(gw.calls["w1"].timeline())
        gw.suppression.close(0.1)


def test_do_not_call_in_a_call_reaches_the_table_with_the_number_of_the_call(tmp_path, monkeypatch):
    app, gw, db = _gateway(tmp_path, monkeypatch)

    async def go():
        brain = B(actions={"yes": [DELETE, {"name": "end_call", "args": {"reason": "do_not_call"}}]})
        call, stt, sink, _ = await call_of([cand(1, "yes"), final(1, "yes")], brain, ack_wait_s=5)
        call.meta.number_hash, call.meta.call_id, call.on_action = number_hash(NUM, KEY), "+919876543210", gw._log_action
        for _ in range(2):
            await stt.step()
        assert await _wait(lambda: sink.hangups == 1)
        assert await _wait(lambda: len(db.rows) == 2)
    asyncio.run(go())
    assert {r["reason"] for r in db.rows} == {"data_deletion_request", "do_not_call"} and all(r["synthetic"] for r in db.rows)
    assert {r["number_hash"] for r in db.rows} == {number_hash(NUM, KEY)} and {r["call_id"] for r in db.rows} == {"phone-like-id"}
    text = (tmp_path / "actions.jsonl").read_text(encoding="utf-8")
    assert len(text.splitlines()) == 2 and "98765" not in text and "yes" not in text and "You said" not in text
    assert "98765" not in json.dumps(db.rows, default=str) and db.threads == {"suppression"}   # never on the event loop
    gw.suppression.close(0.1)


def test_a_full_disk_does_not_keep_the_number_off_the_list(tmp_path, monkeypatch):
    app, gw, db = _gateway(tmp_path, monkeypatch)
    monkeypatch.setattr(gw, "_spool", lambda row: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError):
        gw._log_action({**action(), "synthetic": False})
    assert gw.suppression.wait() and len(db.rows) == 1
    gw.suppression.close(0.1)


def test_requests_that_had_not_reached_the_table_are_blocked_after_a_restart(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    app, gw, db = _gateway(tmp_path, monkeypatch)
    (tmp_path / "actions.jsonl").write_text(json.dumps(action()) + "\n", encoding="utf-8")
    db.down = True
    with TestClient(app) as c:
        assert c.post("/v1/outbound/check", json={"number": NUM}).json()["why"] == "suppressed:waiting"
        db.down = False
        assert _until(lambda: len(db.rows) == 1)
        assert c.post("/v1/outbound/check", json={"number": NUM}).json()["why"] == "suppressed:do_not_call"
        gw.suppression.close(0.1)


def test_rtp_says_nothing_to_a_suppressed_number(tmp_path, monkeypatch):
    app, gw, db = _gateway(tmp_path, monkeypatch)
    gw.suppression.add(NUM, "manual")
    gw.cfg.rtp_idle_s = 0.2
    gw.meta["ssrc:7"] = {"call_id": "r1", "direction": "outbound", "number_hash": number_hash(NUM, KEY), "has_number": True}

    async def go():
        from runamarga_gateway.wire import RtpPacket, rtp_build
        sent = []
        proto = gw.rtp_protocol()()
        proto.connection_made(type("T", (), {"sendto": lambda self, d, a: sent.append(d)})())
        for i in range(10):
            proto.datagram_received(rtp_build(RtpPacket(i, i * 160, 7, 0, b"\xff" * 160, i == 0)), ("127.0.0.1", 5))
            await asyncio.sleep(0.02)
        call = gw.calls["r1"]
        assert call.refused == "suppressed:manual"
        assert await _wait(lambda: call.done.is_set()) and not sent and len([k for k in gw.calls if k == "r1"]) == 1
    asyncio.run(go())
    gw.suppression.close(0.1)


def test_audiosocket_hangs_up_on_a_suppressed_number(tmp_path, monkeypatch):
    import uuid
    app, gw, db = _gateway(tmp_path, monkeypatch)
    gw.suppression.add(NUM, "manual")
    cid = uuid.uuid4()
    gw.meta[str(cid)] = {"call_id": str(cid), "direction": "outbound", "number_hash": number_hash(NUM, KEY), "has_number": True}

    async def go():
        from runamarga_gateway.wire import AS_HANGUP, as_frame, as_uuid_frame
        srv = await asyncio.start_server(gw.audiosocket, "127.0.0.1", 0)
        r, w = await asyncio.open_connection(*srv.sockets[0].getsockname()[:2])
        w.write(as_uuid_frame(str(cid)))
        got = await asyncio.wait_for(r.read(), 5)
        assert got == as_frame(AS_HANGUP) and gw.calls[str(cid)].refused == "suppressed:manual"
        w.close()
        srv.close()
    asyncio.run(go())
    gw.suppression.close(0.1)


def test_the_call_meta_default_is_no_number():
    m = CallMeta("c")
    assert (m.direction, m.has_number, m.number_hash) == ("", False, None)


_ = (Sink, END)
