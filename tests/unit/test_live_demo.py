"""Runamarga Live STT (kanglish_stt.demo): server, stream fields, local-only rules, save, and the client logic tests
(static/tests.js) in headless Chrome. Fake recognizer: no GPU, no model."""
import re
import socket
import subprocess
import threading
import time
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from kanglish_stt.demo.app import STATIC, create_demo_app
from kanglish_stt.service.pipeline import ServiceConfig
from kanglish_stt.service.recognizers import FakeRecognizer

CHROME = next((p for p in (r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                           r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe") if Path(p).exists()), None)


def make_app(db_test=True):
    return create_demo_app(ServiceConfig(model="fake", postprocess=False, warmup_seconds=[0.5]),
                           recognizer=FakeRecognizer(), db_test=db_test)


@pytest.fixture
def client():
    return TestClient(make_app())


def speech_pcm():
    from test_service import signal
    x = signal([(0.5, "silence"), (1.5, "speech"), (1.0, "silence"), (2.0, "speech"), (0.8, "silence")])
    return (np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()


def test_page_and_assets_are_local_only(client):
    r = client.get("/")
    assert r.status_code == 200 and "Runamarga Live STT" in r.text
    csp = r.headers["content-security-policy"]
    assert "default-src 'none'" in csp and "https:" not in csp and "http:" not in csp
    for f in STATIC.rglob("*"):
        if f.suffix in (".html", ".css", ".js"):
            txt = f.read_text(encoding="utf-8")
            assert not re.search(r"https?://(?!127\.0\.0\.1|localhost)", txt), f"external URL in {f.name}"
    for asset in ("/static/styles.css", "/static/app.js", "/static/client.js", "/static/worklet.js",
                  "/static/fonts/InterVariable.woff2", "/static/fonts/NotoSansKannada-Variable.ttf"):
        assert client.get(asset).status_code == 200, asset


def test_foreign_host_refused(client):
    assert client.get("/", headers={"host": "evil.example"}).status_code == 403


def test_info(client):
    j = client.get("/api/info").json()
    assert j["name"] == "fake" and "boost" not in j and "min_silence" in j
    assert j["turn_mode"] in ("silence", "candidate") and "candidate_silence_ms" in j and "eot_detector" not in j


def test_stream_finals_carry_slots_flags_and_latency(client):
    pcm = speech_pcm()
    with client.websocket_connect("/v1/stream?sample_rate=8000&slots=1") as ws:
        assert ws.receive_json()["type"] == "ready"
        for i in range(0, len(pcm), 320):
            ws.send_bytes(pcm[i:i + 320])
        ws.send_text("end")
        events = []
        while (e := ws.receive_json())["type"] != "end":
            events.append(e)
    finals = [e for e in events if e["type"] == "final" and not e.get("joined")]
    assert len(finals) == 2
    for f in finals:
        assert set(f["slots"]) >= {"amount", "loan_type", "want", "place", "phone"}
        assert isinstance(f["flags"], list) and f["slots_ms"] >= 0 and f["post_ms"] >= 0
    # end-of-speech wait = the endpointer's silence (0.4 s), within one frame (the last turn is flushed at "end")
    assert 380 <= finals[0]["endpoint_wait_ms"] <= 520


def test_stream_without_slots_unchanged(client):
    pcm = speech_pcm()
    with client.websocket_connect("/v1/stream?sample_rate=8000") as ws:
        ws.receive_json()
        for i in range(0, len(pcm), 320):
            ws.send_bytes(pcm[i:i + 320])
        ws.send_text("end")
        finals = []
        while (e := ws.receive_json())["type"] != "end":
            if e["type"] == "final":
                finals.append(e)
    assert finals and "slots" not in finals[0] and "endpoint_wait_ms" in finals[0]


def test_save_validates_input(client):
    assert client.post("/api/sessions", content=b"not json").status_code == 400
    assert client.post("/api/sessions", json={"no": "turns"}).status_code == 400
    assert client.post("/api/sessions", content=b"x" * (2 * 2**20 + 1)).status_code == 413


def test_save_session_to_database(client):
    from kanglish_stt import db
    try:
        conn = db.connect(test=True, autocommit=True)
        db.migrate(conn)
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"test database not reachable: {type(e).__name__}")
    before = conn.execute("SELECT count(*) AS n FROM demo_sessions").fetchone()["n"]
    payload = {"title": "synthetic demo", "model": "fake 0", "turns": [{"index": 0, "text": "synthetic"}],
               "summary": {"turns": 1}, "settings": {"phone_quality": True}}
    r = client.post("/api/sessions", json=payload)
    assert r.status_code == 200 and r.json()["saved"]
    row = conn.execute("SELECT * FROM demo_sessions WHERE id = %s", (r.json()["id"],)).fetchone()
    assert row["title"] == "synthetic demo" and row["transcript"]["turns"][0]["text"] == "synthetic"
    assert row["audio_path"] is None and row["settings"]["phone_quality"] is True
    conn.execute("DELETE FROM demo_sessions WHERE id = %s", (row["id"],))
    assert conn.execute("SELECT count(*) AS n FROM demo_sessions").fetchone()["n"] == before
    conn.close()


def test_nothing_saved_without_click(client):
    """Streaming a session writes nothing to the database: only POST /api/sessions does."""
    from kanglish_stt import db
    try:
        conn = db.connect(test=True, autocommit=True)
        db.migrate(conn)
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"test database not reachable: {type(e).__name__}")
    before = conn.execute("SELECT count(*) AS n FROM demo_sessions").fetchone()["n"]
    test_stream_finals_carry_slots_flags_and_latency(client)
    assert conn.execute("SELECT count(*) AS n FROM demo_sessions").fetchone()["n"] == before
    conn.close()


@pytest.mark.skipif(CHROME is None, reason="Chrome not installed")
def test_client_logic_in_headless_chrome(tmp_path):
    import uvicorn
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(make_app(), host="127.0.0.1", port=port, log_level="error"))
    th = threading.Thread(target=server.run, daemon=True)
    th.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    try:
        out = subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
                              f"--user-data-dir={tmp_path / 'chrome'}", "--virtual-time-budget=5000", "--dump-dom",
                              f"http://127.0.0.1:{port}/static/tests.html"], capture_output=True, text=True,
                             timeout=120, encoding="utf-8")
    finally:
        server.should_exit = True
        th.join(timeout=10)
    title = re.search(r"<title>(.*?)</title>", out.stdout)
    results = re.search(r'<pre id="results"[^>]*>(.*?)</pre>', out.stdout, re.S)
    report = results.group(1) if results else out.stdout[-2000:]
    assert title and title.group(1).startswith("TESTS PASS"), report
    assert "FAIL" not in report, report


def test_info_reads_the_live_service_yaml():
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    app = create_demo_app(ServiceConfig(model="fake", postprocess=False, warmup_seconds=[0.5]),
                          recognizer=FakeRecognizer(), config_path=root / "configs/service.yaml")
    j = TestClient(app).get("/api/info").json()
    cfg = ServiceConfig.load(root / "configs/service.yaml")
    assert j["turn_mode"] == cfg.turn_mode and j["candidate_silence_ms"] == cfg.candidate_silence_ms
    assert j["fallback_ms"] == cfg.eot_fallback_ms and j["restart_needed"] is True  # file model != loaded fake model
