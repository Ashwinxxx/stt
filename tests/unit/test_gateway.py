"""Call gateway (src/runamarga_gateway): codecs, jitter buffer, wire formats, one call end to end with a scripted STT
and the echo brain (no GPU, no network), barge-in, and the telephony WebSocket adapter."""
import asyncio
import base64
import json
import warnings

import numpy as np
import pytest

from runamarga_gateway import codecs as C
from runamarga_gateway.brain import EchoBrain, make_brain, warm_up
from runamarga_gateway.call import CallMeta, CallSession
from runamarga_gateway.jitter import JitterBuffer
from runamarga_gateway.mock_tts import MockTTS
from runamarga_gateway.stt import ScriptedStt, ServiceStt, stereo_pcm16
from runamarga_gateway.wire import (AS_AUDIO, RtpPacket, SeqUnwrap, as_frame, rtp_build, rtp_parse)

FRAME = C.FRAME


def tone(n_frames, level=0.3, f=300.0):
    t = np.arange(n_frames * FRAME) / 8000
    return (level * np.sin(2 * np.pi * f * t)).astype(np.float32)


# ---------------------------------------------------------------- codecs
def test_g711_matches_the_reference_on_every_value():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        audioop = pytest.importorskip("audioop")
    s = np.arange(-32768, 32768, dtype=np.int32)
    pcm = s.astype("<i2").tobytes()
    x = s / 32768.0
    assert C.ulaw_encode(x) == audioop.lin2ulaw(pcm, 2)
    assert C.alaw_encode(x) == audioop.lin2alaw(pcm, 2)
    allb = bytes(range(256))
    assert np.array_equal(np.round(C.ulaw_decode(allb) * 32768).astype("<i2"), np.frombuffer(audioop.ulaw2lin(allb, 2), "<i2"))
    assert np.array_equal(np.round(C.alaw_decode(allb) * 32768).astype("<i2"), np.frombuffer(audioop.alaw2lin(allb, 2), "<i2"))


def test_codec_round_trip_and_names():
    x = tone(5)
    for name in ("ulaw", "alaw", "audio/x-mulaw", "pcma", "slin16"):
        dec, enc = C.get_codec(name)
        assert np.max(np.abs(dec(enc(x)) - x)) < 0.02, name
    assert C.ulaw_encode(np.zeros(1)) == b"\xff"


# ---------------------------------------------------------------- jitter buffer
def test_jitter_reorders_and_conceals_loss():
    jb = JitterBuffer(depth_frames=3)
    frames = {i: np.full(FRAME, i / 100, dtype=np.float32) for i in range(8)}
    for i in (1, 0, 2, 4, 3, 6, 7):            # out of order, frame 5 lost
        jb.push(i, frames[i])
    out = [jb.pop() for _ in range(8)]
    assert [round(float(o[0]) * 100) for o in out[:5]] == [0, 1, 2, 3, 4]
    assert np.allclose(out[5], frames[4] * 0.5)              # loss: last frame at half level
    assert round(float(out[6][0]) * 100) == 6
    assert jb.stats["reordered"] >= 2 and jb.stats["lost"] == 1 and jb.stats["concealed"] == 1


def test_jitter_prefill_late_and_duplicate():
    jb = JitterBuffer(depth_frames=3)
    jb.push(0, np.zeros(FRAME))
    assert jb.pop() is None                                  # pre-fill: 60 ms before playout starts
    jb.push(1, np.zeros(FRAME))
    jb.push(1, np.zeros(FRAME))
    jb.push(2, np.zeros(FRAME))
    jb.pop()
    jb.push(0, np.zeros(FRAME))                              # its slot was played: late
    assert jb.stats["duplicate"] == 1 and jb.stats["late"] == 1


def test_jitter_repeats_once_then_silence():
    jb = JitterBuffer(depth_frames=1)
    jb.push(0, np.ones(FRAME, dtype=np.float32))
    jb.push(4, np.ones(FRAME, dtype=np.float32))
    out = [jb.pop() for _ in range(4)]
    assert np.allclose(out[1], 0.5) and np.allclose(out[2], 0) and np.allclose(out[3], 0)


def test_jitter_catches_up_after_a_burst_without_losing_a_frame():
    jb = JitterBuffer(depth_frames=3)
    for i in range(60):                                      # a slow start: 1.2 s arrive at once
        jb.push(i, np.full(FRAME, i + 1, dtype=np.float32))
    out, n = [], 60
    for _ in range(80):                                      # then one frame per tick, as usual
        out.append(jb.pop())
        out += [jb.pop() for _ in range(jb.behind())]
        jb.push(n, np.full(FRAME, n + 1, dtype=np.float32))
        n += 1
    assert [int(f[0]) for f in out] == list(range(1, len(out) + 1))   # in order, none lost
    assert jb.highest - jb.next + 1 <= 7 and jb.stats["lost"] == 0      # 3 + 3 frames, and the one just sent
    jb = JitterBuffer(depth_frames=3)
    for i in range(6):
        jb.push(i, np.zeros(FRAME))
    jb.pop()
    assert jb.behind() == 0                                  # ordinary network jitter is not a delay
    assert JitterBuffer().behind() == 0


@pytest.mark.parametrize("slow", ["brain", "stt"])
def test_a_slow_call_start_does_not_leave_the_callers_audio_late(slow):
    """2026-11-25: the brain warmed its LLM for a second at `start`; the caller's audio stayed a second late for the call."""
    import time as _t

    async def go():
        stt, got = ScriptedStt(["x"]), []
        send, opened = stt.send, stt.open

        async def timed(mic, ref):
            if np.abs(mic).max() > 0.2:
                got.append(_t.perf_counter())
            await send(mic, ref)

        async def slow_open(m):
            await asyncio.sleep(0.5 if slow == "stt" else 0)
            await opened(m)
        stt.send, stt.open = timed, slow_open
        brain = EchoBrain()
        handle = brain.handle
        brain.handle = lambda m: (_t.sleep(0.5) if slow == "brain" and m["type"] == "start" else None, handle(m))[1]
        call = CallSession(CallMeta("t-late", synthetic=True), stt, brain, Sink().send_audio)
        q, sent = asyncio.Queue(), []

        async def phone():
            t0 = _t.perf_counter()
            for i in range(100):
                if i == 90:
                    sent.append(_t.perf_counter())
                q.put_nowait((i, C.ulaw_encode(np.full(FRAME, 0.5 if i == 90 else 0.0, np.float32))))
                await asyncio.sleep(max(0, t0 + (i + 1) * 0.02 - _t.perf_counter()))
        p = asyncio.create_task(phone())
        await call.start()                                   # as the server: nothing is read meanwhile
        while not p.done() or not q.empty():
            try:
                call.push(*await asyncio.wait_for(q.get(), 0.05))
            except asyncio.TimeoutError:
                pass
        assert await _wait(lambda: got)
        assert got[0] - sent[0] < 0.25 and call.jb.stats["lost"] == 0 and call.jb.stats["caught_up"] > 5
        await call.stop()
    asyncio.run(go())


def test_a_new_call_or_health_does_not_stall_a_running_calls_frames(monkeypatch):
    """2026-12-01: every new call and every /health built a whole brain (word lists + the LLM warm-up request,
    1.1-4.2 s) ON the event loop: the 20 ms frames of every call in progress stopped meanwhile. Brains now come from
    a pool built on a worker thread, and /health builds none. Measured: the running call's largest frame gap."""
    import time as _t

    from runamarga_gateway import brain as brain_mod
    from runamarga_gateway import server as srv
    builds = []

    def slow_make_brain(kind="auto"):
        builds.append(kind)
        _t.sleep(0.6)                                        # a blocking build, as the LLM warm-up request is
        return EchoBrain()
    monkeypatch.setattr(brain_mod, "make_brain", slow_make_brain)
    monkeypatch.setattr(srv, "make_brain", slow_make_brain)

    async def go():
        gw = srv.Gateway(srv.GatewayConfig(stt="scripted", scripted_texts=("x",), brain="echo", audiosocket_port=0,
                                           rtp_port=0))
        await gw.brains.fill()                               # start-up: one ready brain
        sent = []
        a = await gw.open_call(CallMeta("SYNTH-a", synthetic=True), Sink().send_audio)
        send = a.stt.send

        async def timed(mic, ref):
            sent.append(_t.perf_counter())
            await send(mic, ref)
        a.stt.send = timed
        await a.start()
        await asyncio.sleep(0.3)
        n0, before = len(sent), len(builds)
        h = gw.health()                                      # during the call: cheap
        assert len(builds) == before and h["brain"] == "echo" and h["calls"] == 1
        b = await gw.open_call(CallMeta("SYNTH-b", synthetic=True), Sink().send_audio)   # the pool is refilling: built now
        await b.start()
        await asyncio.sleep(1.0)                             # the pool refills meanwhile
        gaps = np.diff(sent[n0 - 1:])
        assert len(builds) >= before + 1                     # a brain really was built while A was running
        assert len(gaps) > 50 and gaps.max() < 0.1, f"largest frame gap {gaps.max() * 1000:.0f} ms"
        await b.stop()
        await a.stop()
    asyncio.run(go())


# ---------------------------------------------------------------- wire formats
def test_rtp_round_trip_and_seq_unwrap():
    p = RtpPacket(65535, 123456, 0xDEADBEEF, 0, b"\x01" * 160, True)
    q = rtp_parse(rtp_build(p))
    assert (q.seq, q.timestamp, q.ssrc, q.payload_type, q.payload, q.marker) == \
        (65535, 123456, 0xDEADBEEF, 0, b"\x01" * 160, True)
    assert rtp_parse(b"\x00" * 20) is None
    u = SeqUnwrap()
    assert [u(s) for s in (65534, 65535, 0, 1, 65535, 2)] == [65534, 65535, 65536, 65537, 65535, 65538]


def test_audiosocket_frame():
    f = as_frame(AS_AUDIO, b"\x00\x01" * 160)
    assert f[0] == 0x10 and int.from_bytes(f[1:3], "big") == 320 and len(f) == 323


def test_stereo_reference_interleaving():
    pcm = np.frombuffer(stereo_pcm16(np.full(4, 0.5, np.float32), np.full(4, -0.25, np.float32)), "<i2")
    assert list(pcm[:4]) == [16384, -8192, 16384, -8192]


def test_synthetic_or_unconsented_calls_are_never_recorded_by_the_stt():
    s = ServiceStt()
    q = s.query(CallMeta("c1", consent="given", ai_disclosed=True, synthetic=True))
    assert "consent" not in q and "call_id" not in q and q["ref"] == 1 and q["sample_rate"] == 8000
    assert "consent" not in s.query(CallMeta("c2", consent="unknown"))
    assert s.query(CallMeta("c3", consent="given", ai_disclosed=True))["consent"] == "yes"
    assert all(s.query(CallMeta(c))["partials"] == 0 for c in ("c4", "c5"))   # 2026-12-01: never decoded for a call


# ---------------------------------------------------------------- one call, end to end (scripted STT, echo brain)
class Sink:
    def __init__(self):
        self.audio, self.clears, self.hangups = [], 0, 0

    async def send_audio(self, b):
        self.audio.append(b)

    async def send_clear(self):
        self.clears += 1

    async def hangup(self):
        self.hangups += 1


async def _call(texts, tick=0.002):
    sink = Sink()
    stt = ScriptedStt(texts)
    call = CallSession(CallMeta("t1", codec="ulaw", consent="given", synthetic=True), stt, EchoBrain(),
                       sink.send_audio, sink.send_clear, sink.hangup, depth_frames=2, tick_s=tick)
    await call.start()
    return call, stt, sink


async def _feed(call, x, seq0):
    """Push frames as the call clock consumes them (a few frames ahead), like a phone sending in real time."""
    for i in range(0, len(x), FRAME):
        while len(call.jb.buf) > 20:
            await asyncio.sleep(0.001)
        call.push(seq0 + i // FRAME, C.ulaw_encode(x[i:i + FRAME]))
    return seq0 + len(x) // FRAME


async def _wait(cond, limit=5.0):
    for _ in range(int(limit / 0.01)):
        if cond():
            return True
        await asyncio.sleep(0.01)
    return False


def test_call_end_to_end_reply_in_codec_with_echo_reference():
    async def go():
        call, stt, sink = await _call(["personal loan beku"])
        assert await _wait(lambda: not call.playing)          # the greeting played out
        greeting = len(sink.audio)
        seq = await _feed(call, tone(40), 0)                    # 0.8 s of speech
        await _feed(call, np.zeros(40 * FRAME, np.float32), seq)
        assert await _wait(lambda: call.turns.get(1) and call.turns[1].first_audio_at)
        t = call.turns[1]
        assert t.candidate_at <= t.final_at <= t.reply_at <= t.first_audio_at
        assert t.reply == "You said: personal loan beku"
        assert t.spec_used and call.timeline()["speculative"] == {"replies": 1, "cancelled": 0, "used": 1, "replaced": 0,
                                                                       "ignored": 0, "unplayed": 0}
        await _wait(lambda: not call.playing)
        assert len(sink.audio) > greeting and all(len(b) == FRAME for b in sink.audio)   # 20 ms μ-law frames
        assert stt.ref_energy > 0                               # the played audio went to the STT as reference
        assert {"type": "agent_speaking", "on": True} in stt.controls
        assert call.timeline()["turns"][0]["utterance"] == 1
        await call.stop()
    asyncio.run(go())


def test_barge_in_stops_the_agent_and_clears_the_line():
    async def go():
        call, stt, sink = await _call(["first", "second"])
        await _wait(lambda: not call.playing)
        seq = await _feed(call, tone(30), 0)
        seq = await _feed(call, np.zeros(30 * FRAME, np.float32), seq)
        assert await _wait(lambda: call.turns.get(1) and call.turns[1].first_audio_at and call.out)   # the reply, not the ack
        await _feed(call, tone(10), seq)                        # the caller talks over the reply
        assert await _wait(lambda: sink.clears == 1)
        assert not call.out and call.barge_ins
        assert {"type": "agent_speaking", "on": False} in stt.controls
        await call.stop()
    asyncio.run(go())


def test_cancelled_candidate_is_cancelled_in_the_brain():
    async def go():
        call, stt, sink = await _call(["one long turn"])
        seen = []
        handle = call.brain.handle
        call.brain.handle = lambda m: (seen.append(m["type"]) if m["type"] in ("turn", "cancel", "commit") else None,
                                       handle(m))[1]
        await _wait(lambda: not call.playing)
        x = np.concatenate([tone(20), np.zeros(7 * FRAME, np.float32),    # 140 ms pause: a candidate, not the end
                            tone(10), np.zeros(40 * FRAME, np.float32)])  # speaks on: cancelled; then the end
        await _feed(call, x, 0)
        assert await _wait(lambda: call.turns.get(1) and call.turns[1].reply_at)
        # a candidate that was cancelled while still queued never reaches the brain (nor does its cancel)
        assert call.turns[1].cancelled == 1 and seen in (["turn", "cancel", "turn", "commit"], ["turn", "commit"])
        assert call.spec_stats["cancelled"] == 1 and call.spec_stats["used"] == 1
        await call.stop()
    asyncio.run(go())


class EventStt(ScriptedStt):
    """Sends a fixed list of STT events; `step()` releases the next one."""

    def __init__(self, events):
        super().__init__([])
        self.script = list(events)

    async def send(self, mic, ref):
        pass

    async def step(self):
        await self.queue.put(self.script.pop(0))


def test_speculative_reply_is_prepared_never_played_before_commit_and_joined_finals_do_not_commit():
    async def go():
        cand = {"type": "final_candidate", "utterance": 1, "text": "loan beku", "stt_latency_ms": 100}
        stt = EventStt([cand, {"type": "end_of_turn", "utterance": 1, "reason": "silence"},
                        {"type": "final", "utterance": 1, "text": "loan beku"},
                        {"type": "final", "joined": True, "utterances": [0, 1], "text": "hello loan beku"}])
        sink, seen = Sink(), []
        brain = EchoBrain()
        handle = brain.handle
        brain.handle = lambda m: (seen.append(m["type"]), handle(m))[1]
        call = CallSession(CallMeta("t2", synthetic=True), stt, brain, sink.send_audio, tick_s=0.002)
        await call.start()
        call.out.clear()                                        # skip the greeting
        await stt.step()
        assert await _wait(lambda: "u1" in call.spec)
        assert call.spec["u1"]["speech"].n_frames and len(call.out) == call.ack_left   # reply ready; only the ack queued
        assert call.turns[1].cand_stt_latency_ms == 100
        await stt.step()                                        # end_of_turn: still no reply
        await asyncio.sleep(0.02)
        assert "commit" not in seen and call.turns[1].first_audio_at is None and len(call.out) == call.ack_left
        await stt.step()                                        # final: commit, the prepared speech plays
        assert await _wait(lambda: call.turns[1].first_audio_at)
        await stt.step()                                        # joined copy: no second commit / reply
        await asyncio.sleep(0.05)
        assert seen.count("commit") == 1 and call.turns[1].spec_used and 0 not in call.turns
        await call.stop()
    asyncio.run(go())


def test_brain_choice():
    assert isinstance(make_brain("echo"), EchoBrain)
    b = make_brain("auto")
    assert hasattr(b, "handle")
    assert warm_up("echo") >= 0 and warm_up("auto") >= 0      # throwaway synthetic session, speculative only


# ---------------------------------------------------------------- telephony WebSocket adapter
@pytest.mark.parametrize("dialect,codec,out_event", [("twilio", "audio/x-mulaw", "media"),
                                                     ("plivo", "audio/x-mulaw", "playAudio"),
                                                     ("exotel", "audio/x-alaw", "media")])
def test_media_stream_adapter(dialect, codec, out_event):
    from fastapi.testclient import TestClient
    from runamarga_gateway.server import GatewayConfig, create_app
    cfg = GatewayConfig(stt="scripted", scripted_texts=("hello",), brain="echo", audiosocket_port=0, rtp_port=0,
                        tick_s=0.005)
    app = create_app(cfg)
    dec, enc = C.get_codec(codec)
    with TestClient(app) as client, client.websocket_connect(f"/v1/media?dialect={dialect}") as ws:
        ws.send_text(json.dumps({"event": "start", "start": {
            "streamSid": "S1", "callSid": "CALL1", "mediaFormat": {"encoding": codec, "sampleRate": 8000},
            "customParameters": {"consent": "given", "synthetic": "true"}}}))
        first = json.loads(ws.receive_text())                   # the greeting starts at once
        assert first["event"] == out_event
        assert len(dec(base64.b64decode(first["media"]["payload"]))) == FRAME
        x = np.concatenate([tone(30), np.zeros(40 * FRAME, np.float32)])
        for i in range(0, len(x), FRAME):
            ws.send_text(json.dumps({"event": "media", "media": {"timestamp": str(i // FRAME * 20),
                                     "payload": base64.b64encode(enc(x[i:i + FRAME])).decode()}}))
        tl = None
        for _ in range(2000):
            m = json.loads(ws.receive_text())
            tl = client.get("/v1/calls/CALL1/timeline").json()
            if tl["turns"] and tl["turns"][0].get("first_audio_at"):
                break
        assert tl["turns"][0]["reply"] == "You said: hello" and tl["synthetic"] is True
        ws.send_text(json.dumps({"event": "stop"}))
    assert client.get("/health").status_code == 200


def test_media_stream_refuses_wrong_rate():
    from fastapi.testclient import TestClient
    from runamarga_gateway.server import GatewayConfig, create_app
    app = create_app(GatewayConfig(stt="scripted", brain="echo", audiosocket_port=0, rtp_port=0))
    with TestClient(app) as client, client.websocket_connect("/v1/media") as ws:
        ws.send_text(json.dumps({"event": "start", "start": {"mediaFormat": {"encoding": "audio/x-mulaw",
                                                                             "sampleRate": 16000}}}))
        assert json.loads(ws.receive_text())["event"] == "error"


def _ack_call(events, ack=True):
    stt, sink = EventStt(events), Sink()
    brain = EchoBrain()
    handle = brain.handle

    def h(m):
        out = handle(m)
        for o in out:
            if o["type"] == "reply_end":
                o["ack"] = ack
            if o["type"] == "ack_ok":
                o["ok"] = ack
        return out
    brain.handle = h
    return CallSession(CallMeta("t3", synthetic=True), stt, brain, sink.send_audio, sink.send_clear, tick_s=0.02), stt, sink


def test_ack_plays_at_the_candidate_alternates_and_never_twice_in_a_row():
    async def go():
        c = lambda u: {"type": "final_candidate", "utterance": u, "text": "loan beku"}
        call, stt, sink = _ack_call([c(1), {"type": "candidate_cancelled", "utterance": 1}, c(1),
                                     {"type": "end_of_turn", "utterance": 1}, {"type": "final", "utterance": 1,
                                                                               "text": "loan beku more"}, c(2)])
        await call.start()
        call.out.clear()
        await stt.step()                                        # candidate: a clip of ~300 ms after the wait
        assert await _wait(lambda: call.turns.get(1) and call.turns[1].ack_audio_at) and call.acks["played"] == 1
        await stt.step()                                        # the caller went on: the ack stops (clear)
        assert await _wait(lambda: sink.clears == 1) and not call.out and call.acks["stopped"] == 1
        await stt.step()                                        # next candidate: no second ack in a row
        assert await _wait(lambda: call.acks["twice"] == 1) and call.acks["played"] == 1
        await stt.step()
        await stt.step()                                        # commit: the full reply plays
        assert await _wait(lambda: call.turns[1].first_audio_at)
        call.out.clear()
        await stt.step()                                        # after a reply, an ack again (the other word)
        assert await _wait(lambda: call.acks["played"] == 2)
        await call.stop()
    asyncio.run(go())


def _acks_of(turns):
    """The clips played in one call. turns: (STT lang, `hon` on ack_ok or None, the brain's reply text); each turn is a
    candidate, then a final with other words, so a full reply plays in between."""
    async def go():
        events = []
        for u, (lang, _, _) in enumerate(turns, 1):
            events += [{"type": "final_candidate", "utterance": u, "text": "loan beku", "lang": lang},
                       {"type": "final", "utterance": u, "text": "loan beku more", "lang": lang}]
        stt, sink, brain = EventStt(events), Sink(), EchoBrain()
        handle = brain.handle

        def h(m):
            out = handle(m)
            if m["type"] in ("turn", "ack_check"):
                _, hon, text = turns[int(m["turn_id"][1:]) - 1]
                for o in out:
                    if o["type"] == "reply_delta":
                        o["text"] = text
                    if o["type"] in ("reply_end", "ack_ok") and hon is not None:
                        o["hon"] = hon
            return out
        brain.handle = h
        call = CallSession(CallMeta("t-hon", synthetic=True), stt, brain, sink.send_audio, sink.send_clear,
                           tick_s=0.002, ack_wait_s=0.02)
        await call.start()
        for u in range(1, len(turns) + 1):
            call.out.clear()                                    # whatever still plays: the line is free
            assert await _wait(lambda: not call.playing)
            await stt.step()
            assert await _wait(lambda: call.acks["played"] == u)
            await stt.step()
            assert await _wait(lambda: call.turns[u].reply_at)
        await call.stop()
        return [call.turns[u].clip_text for u in range(1, len(turns) + 1)]
    return asyncio.run(go())


def test_a_call_without_an_honorific_never_hears_one():
    plain = ("kn-en", None, "ಸರಿ, ಎಷ್ಟು loan ಬೇಕು?")
    assert _acks_of([plain] * 4) == ["ಹ್ಞೂ", "ಸರಿ", "ಹ್ಞೂ", "ಸರಿ"]
    assert _acks_of([("en", None, "Okay, how much?")] * 2) == ["ಹ್ಞೂ", "Okay"]
    # "sir" in the reply's words is not the honorific field: still neutral
    assert _acks_of([plain, ("kn-en", None, "ಸರಿ sir, ಎಷ್ಟು loan ಬೇಕು?")])[1] == "ಸರಿ"


def test_ack_honorific_comes_from_that_turns_answer_only():
    sir, madam, none = ("kn", "sir", "reply"), ("en", "madam", "reply"), ("kn", None, "reply")
    assert _acks_of([none, sir, none, madam]) == ["ಹ್ಞೂ", "ಸರಿ sir", "ಹ್ಞೂ", "Okay madam"]
    assert _acks_of([sir, none, sir, none]) == ["ಹ್ಞೂ", "ಸರಿ", "ಹ್ಞೂ", "ಸರಿ"]      # not carried over
    assert _acks_of([none, ("kn", "boss", "reply")]) == ["ಹ್ಞೂ", "ಸರಿ"]


def test_no_ack_when_the_brain_answers_a_question():
    async def go():
        call, stt, sink = _ack_call([{"type": "final_candidate", "utterance": 1, "text": "rate eshtu?"}], ack=False)
        await call.start()
        call.out.clear()
        await stt.step()
        assert await _wait(lambda: call.acks["not_allowed"] == 1) and call.acks["played"] == 0 and not call.out
        await call.stop()
    asyncio.run(go())


def test_early_commit_plays_at_the_candidate_and_speech_after_it_is_a_new_turn():
    async def go():
        stt, sink, seen = EventStt([
            {"type": "final_candidate", "utterance": 1, "text": "ಹೌದು"},
            {"type": "candidate_cancelled", "utterance": 1},             # the caller goes on: stop, new turn
            {"type": "final_candidate", "utterance": 1, "text": "ಹೌದು ಆದರೆ ಆರು ಲಕ್ಷ"},
            {"type": "end_of_turn", "utterance": 1}, {"type": "final", "utterance": 1, "text": "ಹೌದು ಆದರೆ ಆರು ಲಕ್ಷ"}]), \
            Sink(), []
        brain = EchoBrain()
        handle = brain.handle

        def h(m):
            seen.append((m["type"], m.get("turn_id"), m.get("text")))
            out = handle(m)
            for o in out:
                if o["type"] == "reply_end":
                    o["commit_early"] = m.get("text") == "ಹೌದು"           # only the short sure answer
            return out
        brain.handle = h
        call = CallSession(CallMeta("t4", synthetic=True), stt, brain, sink.send_audio, sink.send_clear, tick_s=0.02)
        await call.start()
        call.out.clear()
        assert await _wait(lambda: not call.playing)
        await stt.step()                                        # candidate "ಹೌದು": committed and playing at once
        assert await _wait(lambda: call.turns.get(1) and call.turns[1].first_audio_at)
        assert ("commit", "u1", "ಹೌದು") in seen and call.turns[1].early_commit and call.acks["played"] == 0
        await stt.step()                                        # speech resumes: the reply stops
        assert await _wait(lambda: sink.clears == 1) and not call.out and call.early_stats["resumed"] == 1
        for _ in range(3):
            await stt.step()
        assert await _wait(lambda: ("commit", "u1.1", "ಆದರೆ ಆರು ಲಕ್ಷ") in seen)   # a new turn, new words only
        assert sum(1 for m in seen if m[0] == "commit") == 2
        await call.stop()
    asyncio.run(go())


def test_a_slow_brain_never_stalls_the_audio_clock():
    """The brain runs on its own thread: while it works (an LLM call), the 20 ms clock keeps sending frames."""
    import time as _t

    async def go():
        cand = {"type": "final_candidate", "utterance": 1, "text": "loan beku", "stt_latency_ms": 100}
        stt = EventStt([cand])
        ticks = []
        send = stt.send

        async def counting(mic, ref):
            ticks.append(_t.perf_counter())
            await send(mic, ref)
        stt.send = counting
        brain = EchoBrain()
        handle = brain.handle
        brain.handle = lambda m: (_t.sleep(0.3) if m["type"] == "turn" else None, handle(m))[1]
        call = CallSession(CallMeta("t-slow", synthetic=True), stt, brain, Sink().send_audio, tick_s=0.02)
        await call.start()
        await stt.step()
        t0 = _t.perf_counter()
        assert await _wait(lambda: "u1" in call.spec)
        during = [t for t in ticks if t0 <= t <= t0 + 0.3]
        gaps = [b - a for a, b in zip(during, during[1:])]
        assert len(during) >= 10 and max(gaps) < 0.1, (len(during), max(gaps or [0]))
        await call.stop()
    asyncio.run(go())


# ---------------------------------------------------------------- where the brain comes from (configs/gateway.yaml)
def _brain_in_fresh_process(brain_src: str, kind: str = "auto") -> dict:
    """make_brain in a new interpreter (sys.modules caches the first import), STT src only on the path."""
    import json
    import os
    import subprocess
    import sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    code = ("import json, sys; sys.path.insert(0, sys.argv[1]);"
            "from runamarga_gateway.brain import make_brain, brain_kind, brain_src;"
            "b = make_brain(sys.argv[2]); out = b.handle({'type': 'start', 'call_id': 'SYNTH-gw', 'consent': 'given',"
            "'ai_disclosed': True, 'synthetic': True});"
            "print(json.dumps({'kind': brain_kind(b), 'src': str(brain_src()), 'replies': sum(1 for m in out if "
            "m.get('type') == 'reply_delta' and m.get('text')), "
            "'module': (sys.modules.get('runamarga_brain').__file__ if 'runamarga_brain' in sys.modules else None)}))")
    env = {**os.environ, "RUNAMARGA_BRAIN_SRC": brain_src, "RUNAMARGA_LLM": "off"}
    env.pop("PYTHONPATH", None)
    r = subprocess.run([sys.executable, "-X", "utf8", "-c", code, str(root / "src"), kind], capture_output=True,
                       text=True, encoding="utf-8", env=env, cwd=str(root), timeout=300)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_brain_from_brain_src():
    from pathlib import Path

    from runamarga_gateway.brain import brain_src
    src = brain_src()
    if src is None or not (src / "runamarga_brain").is_dir():
        pytest.skip("the brain repo (configs/gateway.yaml brain_src) is not on this machine")
    res = _brain_in_fresh_process(str(src))
    assert res["kind"] == "dialog" and res["replies"] >= 1       # the real brain greets the caller
    assert Path(res["module"]).resolve().is_relative_to(src.resolve())   # imported from brain_src, not STT


def test_echo_brain_when_brain_src_is_missing(tmp_path):
    res = _brain_in_fresh_process(str(tmp_path / "no_brain_here"))
    assert res["kind"] == "echo" and res["replies"] >= 1
