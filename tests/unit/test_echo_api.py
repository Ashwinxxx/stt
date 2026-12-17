"""Echo inputs and resume on the STT WebSocket API (docs/STT_API.md), CPU only, fake recogniser, synthetic audio.

Agent playback = a 300 Hz tone; its echo at the mic = the playback 20 dB down; the caller = a louder 220 Hz tone.
"""
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from kanglish_stt.service.app import create_app
from kanglish_stt.service.frontend import FrontendConfig
from kanglish_stt.service.pipeline import Postprocessor, ServiceConfig, StreamSession
from kanglish_stt.service.recognizers import FakeRecognizer

SR = 8000
ROOT = Path(__file__).resolve().parents[2]


def tone(secs, hz, amp, seed=0):
    t = np.arange(int(secs * SR)) / SR
    return (amp * np.sin(2 * np.pi * hz * t) * (0.6 + 0.4 * np.sin(2 * np.pi * 3 * t))).astype(np.float32)


def scene(caller_at=None):
    """4 s: the agent plays 0-2.5 s; its echo reaches the mic; the caller speaks 1.0 s from caller_at (or not)."""
    rng = np.random.default_rng(0)
    n = 4 * SR
    agent = np.zeros(n, np.float32)
    agent[: int(2.5 * SR)] = tone(2.5, 300, 0.3)
    mic = 0.1 * agent + 0.001 * rng.standard_normal(n).astype(np.float32)
    if caller_at is not None:
        a = int(caller_at * SR)
        mic[a:a + SR] += tone(1.0, 220, 0.3)
    return mic, agent


def cfg_with(echo, **fe):
    return ServiceConfig(model="fake", postprocess=False, warmup_seconds=[0.5], join_window=0.0,
                         frontend=FrontendConfig(echo=echo, **fe))


def run_session(cfg, mic, agent=None, flag=False, chunk=160):
    """flag=True: send only the agent_speaking flag (from the playback), not the playback itself."""
    s = StreamSession(cfg, FakeRecognizer(), Postprocessor(False, True), SR)
    ev = []
    for i in range(0, len(mic), chunk):
        if flag:  # the orchestrator's flag: on while the agent plays
            s.set_agent_speaking(bool(np.any(agent[i:i + chunk] != 0)))
        ref = None if (agent is None or flag) else agent[i:i + chunk]
        ev += s.feed(mic[i:i + chunk], ref)
    return [e for e in ev + s.close() if e["type"] == "final" and not e.get("joined")]


def test_echo_alone_makes_a_turn_without_the_gate():
    mic, agent = scene()
    assert run_session(cfg_with("none"), mic, agent)   # the problem: the agent's echo is taken as the caller


@pytest.mark.parametrize("mode", ["reference", "flag"])
def test_gate_ignores_echo_but_keeps_barge_in(mode):
    flag = mode == "flag"
    mic, agent = scene()
    assert run_session(cfg_with("gate"), mic, agent, flag=flag) == []
    mic, agent = scene(caller_at=1.2)                    # the caller talks over the agent: a real barge-in
    finals = run_session(cfg_with("gate"), mic, agent, flag=flag)
    assert len(finals) == 1 and 0.9 <= finals[0]["start"] <= 1.4   # 1.2 s minus the 0.2 s pre-roll


def test_flag_off_means_no_gating():
    mic, agent = scene()
    assert run_session(cfg_with("gate"), mic, None, flag=False)   # no reference, no flag: nothing to gate on


def _ws_events(ws):
    out = []
    while True:
        e = ws.receive_json()
        out.append(e)
        if e["type"] == "end":
            return out


def test_websocket_reference_channel_and_flag():
    app = create_app(cfg_with("gate"), recognizer=FakeRecognizer())
    c = TestClient(app)
    mic, agent = scene()
    both = np.stack([mic, agent], 1).reshape(-1)          # interleaved: mic, playback
    pcm = (np.clip(both, -1, 1) * 32767).astype("<i2").tobytes()
    with c.websocket_connect("/v1/stream?sample_rate=8000&ref=1") as ws:
        assert ws.receive_json()["type"] == "ready"
        for i in range(0, len(pcm), 640):                 # 20 ms of both channels
            ws.send_bytes(pcm[i:i + 640])
        ws.send_text("end")
        assert not [e for e in _ws_events(ws) if e["type"] == "final"]
    # the same echo without a reference, with the flag instead
    pcm1 = (np.clip(mic, -1, 1) * 32767).astype("<i2").tobytes()
    with c.websocket_connect("/v1/stream?sample_rate=8000") as ws:
        ws.receive_json()
        ws.send_text('{"type": "agent_speaking", "on": true}')
        for i in range(0, int(2.5 * SR) * 2, 320):
            ws.send_bytes(pcm1[i:i + 320])
        ws.send_text('{"type": "agent_speaking", "on": false}')
        for i in range(int(2.5 * SR) * 2, len(pcm1), 320):
            ws.send_bytes(pcm1[i:i + 320])
        ws.send_text("end")
        assert not [e for e in _ws_events(ws) if e["type"] == "final"]


def test_websocket_rejects_half_pairs_and_unknown_control():
    c = TestClient(create_app(cfg_with("gate"), recognizer=FakeRecognizer()))
    with c.websocket_connect("/v1/stream?sample_rate=8000&ref=1") as ws:
        ws.receive_json()
        ws.send_bytes(b"\x00\x01\x02\x03\x04\x05")         # 3 samples: not whole (mic, playback) pairs
        assert ws.receive_json()["type"] == "error"
        ws.send_text('{"type": "nonsense"}')
        assert ws.receive_json()["type"] == "error"


def test_resume_keeps_the_turn_across_a_dropped_connection():
    cfg = replace(cfg_with("none"), frontend=FrontendConfig(resume_s=5))
    c = TestClient(create_app(cfg, recognizer=FakeRecognizer()))
    x = np.concatenate([np.zeros(SR // 2, np.float32), tone(2.0, 220, 0.3), np.zeros(SR, np.float32)])
    pcm = (x * 32767).astype("<i2").tobytes()
    cut = (SR // 2 + SR) * 2                               # mid-speech
    with c.websocket_connect("/v1/stream?sample_rate=8000") as ws:
        ready = ws.receive_json()
        assert ready["resumed"] is False and ready["resume_token"]
        for i in range(0, cut, 320):
            ws.send_bytes(pcm[i:i + 320])
    with c.websocket_connect(f"/v1/stream?sample_rate=8000&resume={ready['resume_token']}") as ws:
        assert ws.receive_json()["resumed"] is True
        for i in range(cut, len(pcm), 320):
            ws.send_bytes(pcm[i:i + 320])
        ws.send_text("end")
        finals = [e for e in _ws_events(ws) if e["type"] == "final" and not e.get("joined")]
    assert len(finals) == 1 and finals[0]["start"] < 0.6 and finals[0]["end"] > 2.4   # one turn, not two halves


@pytest.mark.skipif(not (ROOT / ".venv-ns/Scripts/python.exe").exists(), reason=".venv-ns not installed")
def test_streaming_aec_removes_echo_and_keeps_the_caller():
    from kanglish_stt.service.frontend import StreamAEC
    rng = np.random.default_rng(1)
    agent = (0.3 * rng.standard_normal(4 * SR)).astype(np.float32)   # speech-like broadband playback
    echo = np.zeros_like(agent)
    echo[240:] = 0.1 * agent[:-240]                                    # 30 ms echo path, -20 dB
    aec = StreamAEC(SR)
    out = []
    for i in range(0, len(agent), 170):                                # odd chunk size: 10 ms framing inside
        y, r = aec.process(echo[i:i + 170], agent[i:i + 170])
        assert len(y) == len(r)
        out.append(y)
    aec.close()
    y = np.concatenate(out)
    db = lambda a: 10 * np.log10(np.mean(a.astype(np.float64) ** 2) + 1e-12)  # noqa: E731
    assert abs(len(y) - len(echo)) < 80
    assert db(y[2 * SR:]) < db(echo[2 * SR:]) - 20                     # echo cancelled after convergence
