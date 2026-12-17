"""docs/INTEGRATION_GUIDE.md against the gateway: its examples are sent to the real code, its numbers are the code's. CPU only."""
import base64
import json
import re
from pathlib import Path

import pytest
import yaml

from runamarga_gateway import codecs as C
from runamarga_gateway import suppression as S
from runamarga_gateway.call import HANGUP_ACTIONS
from runamarga_gateway.clips import MAX_S, MIN_PER_LANG, MIN_S
from runamarga_gateway.mock_tts import MockTTS
from runamarga_gateway.server import OUT_DIALECT, Gateway, GatewayConfig, create_app
from runamarga_gateway.speech import Speech
from runamarga_gateway.suppression import number_hash
from test_suppression import KEY, FakeDb, _until

GUIDE = (Path(__file__).resolve().parents[2] / "docs/INTEGRATION_GUIDE.md").read_text(encoding="utf-8")
EXAMPLES = {n: (kind, body) for n, kind, body in re.findall(r"<!-- example: ([\w-]+) -->\n```(\w+)\n(.*?)```", GUIDE, re.S)}


def ex(name):
    kind, body = EXAMPLES[name]
    return json.loads(body) if kind == "json" else yaml.safe_load(body)


@pytest.fixture
def gw(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "KEY_FILE", tmp_path / "key")
    (tmp_path / "key").write_text(KEY.hex(), encoding="ascii")
    app = create_app(GatewayConfig(stt="scripted", scripted_texts=("hello",), brain="echo", audiosocket_port=0, rtp_port=0, tick_s=0.002,
                                   actions_log=str(tmp_path / "a.jsonl"), suppression=True))
    app.state.gateway.suppression._connect = FakeDb()
    yield app
    app.state.gateway.suppression.close(0.1)


def test_every_example_can_be_read():
    assert len(EXAMPLES) == len(re.findall(r"<!-- example:", GUIDE)) >= 16
    for n in EXAMPLES:
        ex(n)


def test_the_paths_and_ports_exist():
    cfg = GatewayConfig()
    for port in (cfg.http_port, cfg.audiosocket_port, cfg.rtp_port):
        assert f"| {port} |" in GUIDE
    routes = {r.path for r in create_app(GatewayConfig(brain="echo")).routes}
    assert set(re.findall(r"`?(?:GET|POST) (/[\w/{}]+)", GUIDE)) <= routes and "/v1/media" in routes


def test_the_outbound_check_example(gw):
    from fastapi.testclient import TestClient
    with TestClient(gw) as c:
        assert c.post("/v1/outbound/check", json=ex("check-request")).json() == ex("check-response")
        gw.state.gateway.suppression.add(ex("check-request")["number"], "do_not_call")
        for same in ("+91 98765 43210", "09876543210", "9876543210", "00919876543210"):
            assert same in GUIDE and c.post("/v1/outbound/check", json={"number": same}).json() == {"allowed": False, "why": "suppressed:do_not_call"}


def test_every_reason_of_the_check_is_in_the_guide():
    for why in ("ok", "number", "key", "database", "off", "suppressed:waiting", *(f"suppressed:{r}" for r in S.REASONS)):
        assert f"`{why}`" in GUIDE, why


@pytest.mark.parametrize("dialect", sorted(OUT_DIALECT))
def test_the_websocket_example_starts_a_call_and_gets_the_audio_described(gw, dialect):
    from fastapi.testclient import TestClient
    with TestClient(gw) as c, c.websocket_connect(f"/v1/media?dialect={dialect}") as ws:
        s = ex("ws-start")
        s["start"]["customParameters"]["synthetic"] = "true"
        ws.send_text(json.dumps(s))
        got = json.loads(ws.receive_text())
        m = ex("ws-media")
        m["media"]["payload"] = base64.b64encode(b"\xff" * 160).decode()
        ws.send_text(json.dumps(m))
        payload = base64.b64decode(got["media"]["payload"])
        assert got["event"] == ("playAudio" if dialect == "plivo" else "media") and len(payload) == 160
        assert set(got) - {"media"} <= {"event", "streamSid", "stream_sid"}
        row = next(line for line in GUIDE.splitlines() if line.startswith(f"| `{dialect}` |"))
        assert f'"event":"{got["event"]}"' in row and f'"event":"{OUT_DIALECT[dialect][1]("x")["event"]}"' in row
        call = gw.state.gateway.calls[s["start"]["customParameters"]["call_id"]]
        p = s["start"]["customParameters"]
        assert call.refused is None and call.meta.direction == p["direction"] and call.meta.honorific == p["honorific"]
        assert call.meta.number_hash == number_hash(p["number"], KEY) and call.meta.consent == p["consent"] and not call.meta.ai_disclosed
        assert _until(lambda: call.inbound_frames == 1)


@pytest.mark.parametrize("enc,bytes_", [("audio/x-mulaw", 160), ("audio/x-alaw", 160), ("audio/x-l16", 320)])
def test_the_encodings_of_the_guide(enc, bytes_):
    assert f"`{enc}`" in GUIDE and C.bytes_per_frame(enc) == bytes_


def test_the_call_details_examples(gw):
    from fastapi.testclient import TestClient
    g: Gateway = gw.state.gateway
    with TestClient(gw) as c:
        a = ex("meta-audiosocket")
        assert c.post("/v1/calls/meta", json=a).json() == ex("meta-response")
        m = g.meta_for(a["call_id"], a["call_id"], "slin16", "audiosocket")
        assert (m.direction, m.consent, m.has_number, m.number_hash) == ("outbound", "given", True, number_hash(a["number"], KEY))
        r = ex("meta-rtp")
        assert c.post("/v1/calls/meta", json=r).json()["ok"]
        m = g.meta_for(f"ssrc:{r['rtp_ssrc']}", "x", "ulaw", "rtp")
        assert m.call_id == r["call_id"] and m.direction == "outbound"
        for e in (a, r, ex("ws-start")["start"]["customParameters"]):
            assert "direction" in e and "number" in e and S.safe_call_id(e["call_id"]) == e["call_id"]


def test_the_actions_and_timeline_fields_of_the_guide():
    for name in (*HANGUP_ACTIONS, "send_document_list"):
        assert f"| `{name}` |" in GUIDE, name
    app = create_app(GatewayConfig(stt="scripted", brain="echo", audiosocket_port=0, rtp_port=0))
    from runamarga_gateway.call import CallMeta
    tl = app.state.gateway.new_call(CallMeta("SYNTH-x"), None).timeline()
    assert {"refused", "ended", "do_not_call", "data_deletion", "actions"} <= set(tl)


def test_the_health_fields_of_the_guide(gw):
    from fastapi.testclient import TestClient
    with TestClient(gw) as c:
        h = c.get("/health").json()
    assert {"ok", "brain", "stt", "calls", "ports"} <= set(h) and "placeholder" in h["ack_clips"] and {"key", "waiting"} <= set(h["suppression"])


def test_the_clip_rules_of_the_guide():
    assert f"{MIN_S}–{MAX_S} s" in GUIDE and f"at least {MIN_PER_LANG} without" in GUIDE
    assert all({"id", "lang", "text", "file"} <= set(r) for r in ex("clips")["clips"])
    assert [r.get("hon") for r in ex("clips")["clips"]] == [None, None, "sir"]


def test_the_python_interface_of_the_guide():
    assert MockTTS.langs == ("kn", "en") and all(len(f) == 160 for f in MockTTS().synthesize("ಸರಿ", lang=None))
    s = Speech("a b")
    assert hasattr(s, "add") and hasattr(s, "close") and s.cancelled is False


def test_the_tts_messages_fit_together():
    ids = {ex(n)["id"] for n in EXAMPLES if n.startswith("tts-")}
    assert ids == {"u3"} and ex("tts-speak")["rate"] == 8000 and ex("tts-audio")["bytes"] % 320 == 0
    assert ex("tts-text")["clause"] == ex("tts-audio")["clause"] == ex("tts-clause")["clause"]


def test_no_private_data():
    """Only the made-up number; no local paths, no names of people."""
    digits = {re.sub(r"\D", "", m)[-10:] for m in re.findall(r"[+\d][\d ]{9,}\d", GUIDE)}
    assert {d for d in digits if re.fullmatch(r"[6-9]\d{9}", d)} <= {"9876543210"}
    assert not re.search(r"[A-Z]:\\\\|SHARATH|127\.0\.0\.1:8097", GUIDE)
