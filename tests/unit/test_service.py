"""Streaming STT service, CPU only: fake recogniser, synthetic audio (tone bursts = speech, faint noise = silence)."""
import io
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
from fastapi.testclient import TestClient

from kanglish_stt.backtranslit import NATURAL_KANNADA
from kanglish_stt.service.app import create_app
from kanglish_stt.service.endpointer import Endpointer
from kanglish_stt.service.pipeline import Postprocessor, ServiceConfig, StreamSession, pcm16_to_float
from kanglish_stt.service.recognizers import FakeRecognizer, load_recognizer


def signal(parts, sr=8000, seed=0):
    """parts: [(seconds, 'speech'|'silence')] -> float32 audio."""
    rng = np.random.default_rng(seed)
    out = []
    for secs, kind in parts:
        n = int(secs * sr)
        x = 0.001 * rng.standard_normal(n)
        if kind == "speech":
            t = np.arange(n) / sr
            x += 0.3 * np.sin(2 * np.pi * 220 * t) * (0.6 + 0.4 * np.sin(2 * np.pi * 3 * t))
        out.append(x)
    return np.concatenate(out).astype(np.float32)


def run_endpointer(x, sr=8000, chunk=None, cfg=None):
    ep = Endpointer(sr, cfg)
    segs = []
    step = chunk or len(x)
    for i in range(0, len(x), step):
        segs += ep.feed(x[i:i + step])
    return segs + ep.flush()


def test_two_utterances_found_with_close_boundaries():
    x = signal([(1.0, "silence"), (1.5, "speech"), (1.0, "silence"), (2.0, "speech"), (1.0, "silence")])
    segs = run_endpointer(x)
    assert len(segs) == 2
    assert abs(segs[0].start / 8000 - 1.0) < 0.25 and abs(segs[0].end / 8000 - 2.5) < 0.3
    assert abs(segs[1].start / 8000 - 3.5) < 0.25 and abs(segs[1].end / 8000 - 5.5) < 0.3
    assert not any(s.forced for s in segs)


def test_click_is_dropped():
    assert run_endpointer(signal([(1.0, "silence"), (0.08, "speech"), (1.0, "silence")])) == []


def test_long_speech_is_cut_at_max_utterance():
    segs = run_endpointer(signal([(0.5, "silence"), (20.0, "speech"), (1.0, "silence")]))
    assert len(segs) >= 3
    assert all(len(s.audio) <= 8.0 * 8000 + 160 for s in segs)
    assert any(s.forced for s in segs)
    total = sum(len(s.audio) for s in segs) / 8000
    assert 19.5 <= total <= 21.0  # nothing lost or duplicated at the cuts


def test_chunk_size_does_not_change_segments():
    x = signal([(0.8, "silence"), (1.2, "speech"), (0.9, "silence"), (2.5, "speech"), (0.7, "silence")], seed=3)
    a = [(s.start, s.end) for s in run_endpointer(x)]
    b = [(s.start, s.end) for s in run_endpointer(x, chunk=160)]   # 20 ms frames, as a phone stream sends
    c = [(s.start, s.end) for s in run_endpointer(x, chunk=1234)]  # odd sizes
    assert a == b == c


def test_flush_closes_open_utterance():
    ep = Endpointer(8000)
    assert ep.feed(signal([(0.5, "silence"), (1.0, "speech")])) == []
    segs = ep.flush()
    assert len(segs) == 1 and segs[0].end / 8000 > 1.3


def test_session_finals_and_partials():
    cfg = ServiceConfig(model="fake", partial_interval=0.5, postprocess=False)
    rec = FakeRecognizer()
    s = StreamSession(cfg, rec, Postprocessor(False, True), 8000)
    x = signal([(0.5, "silence"), (2.0, "speech"), (1.0, "silence")])
    events = []
    for i in range(0, len(x), 160):
        events += s.feed(x[i:i + 160])
    events += s.close()
    kinds = [e["type"] for e in events]
    assert kinds[0] == "speech_start" and kinds.count("final") == 1
    assert kinds.count("partial") >= 2 and kinds.index("final") > kinds.index("partial")
    final = events[kinds.index("final")]
    assert final["utterance"] == 0 and final["text"].startswith("ನಮಸ್ಕಾರ") and final["confidence"] == 0.9
    assert final["model"] == "fake 0" and final["forced_cut"] is False


def _stream(cfg, x, sr=8000, chunk=160):
    s = StreamSession(cfg, FakeRecognizer(), Postprocessor(False, True), sr)
    ev = []
    for i in range(0, len(x), chunk):
        ev += s.feed(x[i:i + chunk])
    return ev + s.close()


def test_short_pause_gives_joined_final_and_keeps_originals():
    cfg = ServiceConfig(model="fake", postprocess=False)  # min_silence 0.5, join_window 1.0
    x = signal([(0.5, "silence"), (1.0, "speech"), (0.6, "silence"), (1.0, "speech"), (1.5, "silence")])
    finals = [e for e in _stream(cfg, x) if e["type"] == "final"]
    plain = [e for e in finals if not e.get("joined")]
    joined = [e for e in finals if e.get("joined")]
    assert len(plain) == 2 and len(joined) == 1
    assert joined[0]["utterances"] == [0, 1] and joined[0]["text"] == f"{plain[0]['text']} {plain[1]['text']}"
    assert finals.index(joined[0]) == finals.index(plain[1]) + 1  # sent right after the second final


def test_long_pause_or_window_off_is_not_joined():
    long_gap = signal([(0.5, "silence"), (1.0, "speech"), (2.0, "silence"), (1.0, "speech"), (1.5, "silence")])
    assert not any(e.get("joined") for e in _stream(ServiceConfig(model="fake", postprocess=False), long_gap))
    short_gap = signal([(0.5, "silence"), (1.0, "speech"), (0.6, "silence"), (1.0, "speech"), (1.5, "silence")])
    off = ServiceConfig(model="fake", postprocess=False, join_window=0.0)
    assert not any(e.get("joined") for e in _stream(off, short_gap))


def test_joining_does_not_depend_on_chunk_size():
    cfg = ServiceConfig(model="fake", postprocess=False)
    x = signal([(0.5, "silence"), (1.0, "speech"), (0.6, "silence"), (1.0, "speech"), (0.6, "silence"),
                (1.0, "speech"), (1.5, "silence")])
    runs = [[e["utterances"] for e in _stream(cfg, x, chunk=c) if e.get("joined")] for c in (160, 333, 4000)]
    assert runs[0] == runs[1] == runs[2] == [[0, 1], [0, 1, 2]]


def test_finals_only_by_default():
    cfg = ServiceConfig(model="fake", postprocess=False)
    s = StreamSession(cfg, FakeRecognizer(), Postprocessor(False, True), 16000)
    ev = s.feed(signal([(0.5, "silence"), (1.5, "speech"), (1.0, "silence")], sr=16000)) + s.close()
    assert [e["type"] for e in ev] == ["final"] or [e["type"] for e in ev] == ["speech_start", "final"]
    assert not any(e["type"] == "partial" for e in ev)


def test_config_defaults_overrides_and_unknown_keys(tmp_path):
    assert ServiceConfig().model == "sv1_D" and ServiceConfig().dtype == "float32"   # the code default = STT v1
    live = ServiceConfig.load(Path(__file__).resolve().parents[2] / "configs/service.yaml")
    assert live.model == ServiceConfig().model   # the live config and the code default agree
    p = tmp_path / "s.yaml"
    p.write_text("model: sv1_C1\nendpointer:\n  max_utterance: 6.0\n", encoding="utf-8")
    cfg = ServiceConfig.load(p, port=9000)
    assert cfg.model == "sv1_C1" and cfg.port == 9000 and cfg.endpointer.max_utterance == 6.0
    p.write_text("modle: x\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unknown service config keys"):
        ServiceConfig.load(p)


def test_load_recognizer_errors(tmp_path):
    with pytest.raises(ValueError, match="unknown model"):
        load_recognizer("whisper")
    with pytest.raises(FileNotFoundError):
        load_recognizer("sv1_nope", model_dir=tmp_path)
    assert load_recognizer("fake").name == "fake"


def test_pcm16_conversion():
    b = np.array([0, 16384, -32768], dtype="<i2").tobytes()
    assert np.allclose(pcm16_to_float(b), [0.0, 0.5, -1.0])
    with pytest.raises(ValueError):
        pcm16_to_float(b"\x00")


@pytest.fixture
def client():
    cfg = ServiceConfig(model="fake", postprocess=False, warmup_seconds=[0.5])
    rec = FakeRecognizer()
    app = create_app(cfg, recognizer=rec)
    return TestClient(app), rec


def test_health(client):
    c, rec = client
    j = c.get("/health").json()
    assert j["model"] == "fake" and j["config"]["model"] == "fake"
    assert rec.calls == 1  # warm-up ran before serving


def test_websocket_stream(client):
    c, _ = client
    x = signal([(0.5, "silence"), (1.5, "speech"), (0.8, "silence"), (1.0, "speech")])
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()
    with c.websocket_connect("/v1/stream?sample_rate=8000") as ws:
        assert ws.receive_json()["type"] == "ready"
        for i in range(0, len(pcm), 320):  # 20 ms frames
            ws.send_bytes(pcm[i:i + 320])
        ws.send_text("end")
        events = []
        while True:
            e = ws.receive_json()
            events.append(e)
            if e["type"] == "end":
                break
    finals = [e for e in events if e["type"] == "final" and not e.get("joined")]
    assert len(finals) == 2 and events[-1]["utterances"] == 2
    assert finals[0]["end"] <= finals[1]["start"]
    joined = [e for e in events if e.get("joined")]  # 0.8 s pause: within join_window -> one joined final too
    assert len(joined) == 1 and joined[0]["utterances"] == [0, 1]


def test_partials_can_be_turned_off_per_stream():
    """2026-12-01: partial_interval 0.2 (for the demo) decoded the whole turn so far every 0.2 s inside each stream's
    feed; a gateway call fell 3.2 s behind real time on a 6.7 s turn with the GPU busy. partials=0 turns them off for
    one stream (the gateway asks for that); other streams keep the configured partials."""
    def run(query):
        rec = FakeRecognizer()
        c = TestClient(create_app(ServiceConfig(model="fake", postprocess=False, warmup_seconds=[0.5],
                                                partial_interval=0.2), recognizer=rec))
        before = rec.calls
        x = signal([(0.5, "silence"), (2.0, "speech"), (0.8, "silence")])
        pcm = (np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()
        with c.websocket_connect(f"/v1/stream?sample_rate=8000{query}") as ws:
            assert ws.receive_json()["type"] == "ready"
            for i in range(0, len(pcm), 320):
                ws.send_bytes(pcm[i:i + 320])
            ws.send_text("end")
            ev = []
            while not ev or ev[-1]["type"] != "end":
                ev.append(ws.receive_json())
        return ev, rec.calls - before
    ev, decodes = run("")
    assert sum(e["type"] == "partial" for e in ev) >= 5
    ev, decodes = run("&partials=0")
    assert not any(e["type"] == "partial" for e in ev)
    assert decodes == sum(e["type"] == "final" and not e.get("joined") for e in ev) == 1   # the final only


def test_partials_are_what_makes_a_long_turn_fall_behind_real_time():
    """The mechanism, measured: a recogniser that needs time in proportion to the audio (as a busy GPU does). With
    partials every 0.2 s a 3 s turn costs about as much as the turn lasts; without, one decode at the end."""
    import time as _t

    class Slow(FakeRecognizer):
        def transcribe(self, audio16k):
            _t.sleep(0.1 * len(audio16k) / 16000)       # 100 ms per second of audio
            return super().transcribe(audio16k)

    def cost(interval):
        s = StreamSession(ServiceConfig(model="fake", postprocess=False, partial_interval=interval), Slow(),
                          Postprocessor(False, True), 8000)
        x = signal([(0.3, "silence"), (3.0, "speech"), (0.8, "silence")])
        t0 = _t.perf_counter()
        for i in range(0, len(x), 160):
            s.feed(x[i:i + 160])
        return _t.perf_counter() - t0
    off, on = cost(0.0), cost(0.2)
    assert off < 0.6 and on > 3 * off


def test_websocket_rejects_bad_rate_and_odd_frames(client):
    c, _ = client
    with c.websocket_connect("/v1/stream?sample_rate=44100") as ws:
        assert ws.receive_json()["type"] == "error"
    with c.websocket_connect("/v1/stream?sample_rate=16000") as ws:
        ws.receive_json()
        ws.send_bytes(b"\x00\x01\x02")
        assert ws.receive_json()["type"] == "error"


def test_post_transcribe_wav(client):
    c, _ = client
    x = signal([(0.5, "silence"), (2.0, "speech"), (1.0, "silence"), (1.0, "speech"), (0.5, "silence")], sr=16000)
    buf = io.BytesIO()
    sf.write(buf, x, 16000, format="WAV", subtype="PCM_16")
    j = c.post("/v1/transcribe?filename=a.wav", content=buf.getvalue()).json()
    assert len(j["utterances"]) == 2 and j["sample_rate"] == 16000 and j["text"]
    assert c.post("/v1/transcribe", content=b"").status_code == 400
    assert c.post("/v1/transcribe", content=b"not audio at all").status_code == 400


@dataclass
class Says:
    text: str
    name: str = "says"
    version: str = "0"
    writes_latin_english: bool = True

    def transcribe(self, audio16k):
        return self.text, None


def test_postprocessing_for_latin_english_model():
    post = Postprocessor(True, latin_english_model=True)
    assert "Hosur" in post("plot in hasur road")
    if NATURAL_KANNADA.exists():
        assert post("ಹಾಂ ಸರಿ") == "ಹಾಂ ಸರಿ"  # natural-Kannada guard: no "home"


def test_candidate_mode_events():
    """Fast turn end (turn_mode: candidate): usable text after 100 ms of silence, cancelled when speech resumes,
    the turn ends after the 450 ms fallback silence with one final for the whole turn."""
    cfg = ServiceConfig(model="fake", postprocess=False, warmup_seconds=[0.5], turn_mode="candidate",
                        candidate_silence_ms=100, eot_fallback_ms=450, join_window=0.0)
    s = StreamSession(cfg, FakeRecognizer(), Postprocessor(False, True), 8000, slots=True)
    x = signal([(0.5, "silence"), (1.5, "speech"), (0.25, "silence"), (1.0, "speech"), (1.0, "silence")])
    events = []
    for i in range(0, len(x), 160):
        events += s.feed(x[i:i + 160])
    events += s.close()
    kinds = [e["type"] for e in events if e["type"] in ("final_candidate", "candidate_cancelled", "end_of_turn", "final")]
    assert kinds == ["final_candidate", "candidate_cancelled", "final_candidate", "end_of_turn", "final"]
    cands = [e for e in events if e["type"] == "final_candidate"]
    assert all(c["stt_latency_ms"] >= 100 and c["silence_ms"] == 100 for c in cands)
    assert cands[-1]["stt_latency_ms"] <= 150  # the first decode of a fresh process also loads the resampler
    eot = next(e for e in events if e["type"] == "end_of_turn")
    fin = next(e for e in events if e["type"] == "final")
    assert eot["reason"] == "silence" and 450 <= eot["eot_latency_ms"] <= 520
    assert fin["end_of_turn"]["reason"] == "silence" and fin["stt_latency_ms"] == cands[-1]["stt_latency_ms"]
    assert fin["text"] == cands[-1]["text"] and "slots" in fin  # the candidate text is reused: no second decode
    assert fin["start"] < 1.0 and fin["end"] > 2.9  # one turn across the 250 ms pause


def test_silence_mode_unchanged_by_default():
    cfg = ServiceConfig(model="fake", postprocess=False, warmup_seconds=[0.5])
    assert cfg.turn_mode == "silence"
    s = StreamSession(cfg, FakeRecognizer(), Postprocessor(False, True), 8000)
    x = signal([(0.5, "silence"), (1.5, "speech"), (0.8, "silence")])
    ev = [e["type"] for e in s.feed(x) + s.close()]
    assert "final_candidate" not in ev and "final" in ev
