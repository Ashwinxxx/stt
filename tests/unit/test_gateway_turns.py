"""Gateway: STT events never wait for the brain (cancel, barge-in, ignored results), the silence timeout after a refusal
confirmation, the lead's honorific in `start`. Scripted STT events and brains: no GPU, no network, no STT service."""
import asyncio
import threading
import time

import pytest

from runamarga_gateway import call as call_mod
from runamarga_gateway.brain import EchoBrain
from runamarga_gateway.call import CallMeta, CallSession, lead_honorific
from test_gateway import EventStt, Sink, _wait


class StepBrain(EchoBrain):
    """EchoBrain whose calls can be held: `hold(kind, text)` blocks the next such message until `release()`."""

    def __init__(self, early=()):
        super().__init__()
        self.seen, self.held, self.active, self.max_active, self.early = [], None, 0, 0, set(early)
        self.side = []                                          # ack_check / spoken: beside the turns
        self.started, self.go = threading.Event(), threading.Event()

    def hold(self, kind, text):
        self.held = (kind, text)
        self.started.clear()
        self.go.clear()

    def release(self):
        self.go.set()

    def handle(self, m):
        if m["type"] in ("ack_check", "spoken"):
            self.side.append(m)
            return super().handle(m)
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        try:
            self.seen.append((m["type"], m.get("turn_id"), m.get("text")))
            if self.held == (m["type"], m.get("text")):
                self.held = None
                self.started.set()
                assert self.go.wait(5)
            out = super().handle(m)
            for o in out:
                if o["type"] == "reply_end" and m.get("text") in self.early:
                    o["commit_early"] = True
            return out
        finally:
            self.active -= 1

    def kinds(self):
        return [k for k, _, _ in self.seen if k in ("turn", "cancel", "commit")]


def cand(u, text="loan beku"):
    return {"type": "final_candidate", "utterance": u, "text": text}


def final(u, text="loan beku", **kw):
    return {"type": "final", "utterance": u, "text": text, **kw}


def start(u):
    return {"type": "speech_start", "utterance": u}


def cancelled(u):
    return {"type": "candidate_cancelled", "utterance": u}


async def _session(events, brain, tick_s=0.002, quiet=True, **kw):
    stt, sink = EventStt(events), Sink()
    kw.setdefault("ack_wait_s", 0.02)
    call = CallSession(CallMeta("SYNTH-t", synthetic=True), stt, brain, sink.send_audio, sink.send_clear, sink.hangup,
                       tick_s=tick_s, **kw)
    await call.start()
    if quiet:
        assert await _wait(lambda: not call.playing)            # the greeting has played
    return call, stt, sink


# ---------------------------------------------------------------- nothing waits behind a running brain call
def test_a_cancel_acts_while_the_brain_still_works_and_its_result_is_ignored():
    async def go():
        brain = StepBrain(early=["five lakh"])                  # it would even have been committed early
        brain.hold("turn", "five lakh")
        call, stt, sink = await _session([cand(1, "five lakh"), cancelled(1)], brain)
        await stt.step()
        assert await _wait(brain.started.is_set)
        await stt.step()                                        # the caller goes on: at once, the brain is still busy
        assert await _wait(lambda: call.turns[1].cancelled == 1) and not brain.go.is_set()
        brain.release()
        assert await _wait(lambda: call.spec_stats["ignored"] == 1 and "cancel" in brain.kinds())
        await asyncio.sleep(0.05)
        assert brain.kinds() == ["turn", "cancel"]              # in order, and no commit
        assert not call.spec and not call.out and call.acks["played"] == 0 and call.early_stats["committed"] == 0
        assert call.spec_stats == {"replies": 0, "cancelled": 1, "used": 0, "replaced": 0, "ignored": 1,
                                   "unplayed": 0}
        await call.stop()
    asyncio.run(go())


def test_a_candidate_cancelled_in_the_queue_never_reaches_the_brain():
    async def go():
        brain = StepBrain()
        brain.hold("turn", "one")
        call, stt, sink = await _session([cand(1, "one"), cancelled(1), cand(1, "one two"), cancelled(1),
                                          cand(1, "one two three"), final(1, "one two three")], brain)
        await stt.step()
        assert await _wait(brain.started.is_set)
        for _ in range(5):
            await stt.step()
        assert await _wait(lambda: call.turns[1].final_at)
        assert len(brain.seen) == 2                             # start, and the turn that is still running
        brain.release()
        assert await _wait(lambda: call.turns[1].first_audio_at)
        assert [m for m in brain.seen if m[0] != "start"] == [
            ("turn", "u1", "one"), ("cancel", "u1", None), ("turn", "u1", "one two three"),
            ("commit", "u1", "one two three")]
        assert brain.max_active == 1                            # never two brain calls at a time
        assert call.turns[1].reply == "You said: one two three" and call.turns[1].spec_used
        await call.stop()
    asyncio.run(go())


def test_barge_in_acts_while_the_brain_works():
    async def go():
        brain = StepBrain()
        brain.hold("turn", "hello")
        call, stt, sink = await _session([cand(1, "hello"), start(2)], brain, tick_s=0.02, quiet=False)
        assert call.playing and call.out                        # the agent is speaking (greeting)
        await stt.step()
        assert await _wait(brain.started.is_set)
        t0 = time.perf_counter()
        await stt.step()
        assert await _wait(lambda: sink.clears == 1) and time.perf_counter() - t0 < 0.5
        assert not call.out and not brain.go.is_set()
        brain.release()
        assert await _wait(lambda: call.spec_stats["replies"] == 1)
        await asyncio.sleep(0.05)
        assert call.acks["played"] == 0                         # no ack over the caller's new speech
        await call.stop()
    asyncio.run(go())


def test_a_final_during_the_turn_waits_for_it_and_commits_once():
    async def go():
        for early in ((), ["five lakh"]):                       # also when the late answer says commit_early
            brain = StepBrain(early=early)
            brain.hold("turn", "five lakh")
            call, stt, sink = await _session([cand(1, "five lakh"), final(1, "five lakh")], brain)
            await stt.step()
            assert await _wait(brain.started.is_set)
            await stt.step()
            assert await _wait(lambda: call.turns[1].final_at)
            brain.release()
            assert await _wait(lambda: call.turns[1].first_audio_at)
            assert brain.kinds() == ["turn", "commit"] and call.turns[1].spec_used and not call.turns[1].early_commit
            await call.stop()
    asyncio.run(go())


def test_a_reply_ready_after_the_caller_spoke_again_is_not_played():
    async def go():
        brain = StepBrain()
        brain.hold("commit", "hello")
        call, stt, sink = await _session([start(1), cand(1, "hello"), final(1, "hello"), start(2), cand(2, "more"),
                                          final(2, "more")], brain)
        for _ in range(3):
            await stt.step()
        assert await _wait(brain.started.is_set)
        await stt.step()                                        # the caller speaks again, the commit still runs
        assert await _wait(lambda: call.speech_seq == 2)
        brain.release()
        assert await _wait(lambda: call.turns[1].reply_at)
        assert call.turns[1].first_audio_at is None and call.spec_stats["unplayed"] == 1
        for _ in range(2):
            await stt.step()
        assert await _wait(lambda: call.turns[2].first_audio_at) and call.turns[2].reply == "You said: more"
        await call.stop()
    asyncio.run(go())


@pytest.mark.parametrize("noise", [{"type": "turn_discarded", "utterance": 2}, final(2, "")])
@pytest.mark.parametrize("before", [True, False])
def test_a_reply_held_back_because_of_noise_is_played(noise, before):
    """The caller coughs while the brain works; the noise ends before or after the reply is ready."""
    async def go():
        brain = StepBrain()
        brain.hold("commit", "hello")
        call, stt, sink = await _session([start(1), cand(1, "hello"), final(1, "hello"), start(2), noise], brain)
        for _ in range(3):
            await stt.step()
        assert await _wait(brain.started.is_set)
        await stt.step()
        assert await _wait(lambda: call.speech_seq == 2)
        if before:
            await stt.step()
            assert await _wait(lambda: call.speech_seq == 1)
            brain.release()
        else:
            brain.release()
            assert await _wait(lambda: call.held is not None) and call.turns[1].first_audio_at is None
            await stt.step()
        assert await _wait(lambda: call.turns[1].first_audio_at)
        assert call.spec_stats["unplayed"] == 0 and call.held is None
        await call.stop()
    asyncio.run(go())


def test_going_on_while_an_early_commit_runs_drops_its_reply_and_makes_a_new_turn():
    async def go():
        brain = StepBrain(early=["ಹೌದು"])
        brain.hold("commit", "ಹೌದು")
        call, stt, sink = await _session([cand(1, "ಹೌದು"), cancelled(1), cand(1, "ಹೌದು ಆದರೆ ಆರು ಲಕ್ಷ"),
                                          final(1, "ಹೌದು ಆದರೆ ಆರು ಲಕ್ಷ")], brain)
        await stt.step()
        assert await _wait(brain.started.is_set)                # committed early, the brain still works on it
        await stt.step()
        assert await _wait(lambda: call.early_stats["resumed"] == 1)
        for _ in range(2):
            await stt.step()
        brain.release()
        assert await _wait(lambda: ("commit", "u1.1", "ಆದರೆ ಆರು ಲಕ್ಷ") in brain.seen)
        assert await _wait(lambda: call.turns[(1, 1)].first_audio_at)
        assert call.turns[1].first_audio_at is None             # the early reply was never heard
        assert brain.kinds().count("commit") == 2 and "cancel" not in brain.kinds()
        await call.stop()
    asyncio.run(go())


def test_a_failing_brain_call_does_not_end_the_brains_work():
    async def go():
        class Fails(StepBrain):
            def handle(self, m):
                if m.get("text") == "bad":
                    raise RuntimeError("secret words")
                return super().handle(m)
        call, stt, sink = await _session([cand(1, "bad"), cand(2, "good"), final(2, "good")], Fails())
        for _ in range(3):
            await stt.step()
        assert await _wait(lambda: call.turns.get(2) and call.turns[2].first_audio_at)
        errors = sorted((e["data"] for e in call.log if e["kind"] == "error"), key=lambda d: d["in"])
        assert errors == [{"in": k, "error": "RuntimeError"} for k in ("_speculate", "ack_check")]   # no customer text
        await call.stop()
    asyncio.run(go())


def test_the_agents_hang_up_closes_the_stt_connection():
    """The audio clock hangs up after the last reply: it must not cancel itself before the STT is closed."""
    async def go():
        class SlowClose(EventStt):
            closed = False

            async def close(self):
                await asyncio.sleep(0.02)
                await super().close()
                self.closed = True

        class Ends(EchoBrain):
            def handle(self, m):
                out = super().handle(m)
                return out + [{"type": "action", "name": "end_call", "args": {}}] if m["type"] == "commit" else out
        stt, sink = SlowClose([cand(1), final(1)]), Sink()
        call = CallSession(CallMeta("SYNTH-t", synthetic=True), stt, Ends(), sink.send_audio, sink.send_clear, sink.hangup,
                           tick_s=0.002)
        await call.start()
        await stt.step()
        await stt.step()
        assert await _wait(lambda: stt.closed) and sink.hangups == 1
        assert call.log[-1]["reason"] == "agent_ended"
        assert await _wait(lambda: all(t.done() for t in call.tasks))          # nothing left running
        assert not [t for t in call.tasks if not t.cancelled() and t.exception()]
    asyncio.run(go())


# ---------------------------------------------------------------- silence after a refusal confirmation
class RefusalBrain(StepBrain):
    """"maybe not" -> the refusal confirmation; an empty turn while it is open -> closing + end_call (do_not_call);
    anything else is an ordinary answer. As the Dialog API says: decided on `turn`, applied on `commit`."""

    def __init__(self):
        super().__init__()
        self.open, self.decided, self.langs = False, {}, []

    def handle(self, m):
        out, text = super().handle(m), m.get("text")
        if m["type"] == "turn":
            if text == "maybe not":
                self.decided[m["turn_id"]] = "ask"
            elif text == "":
                self.langs.append(m.get("lang"))
                self.decided[m["turn_id"]] = "end" if self.open else "repeat"
            else:
                self.decided[m["turn_id"]] = "answer"
            for o in out:
                if o["type"] == "reply_end":
                    o["segments"] = ["refusal_confirm"] if self.decided[m["turn_id"]] == "ask" else ["other"]
        if m["type"] == "commit":
            what = self.decided.pop(m["turn_id"])
            self.open = what == "ask"
            if what == "end":
                out.append({"type": "action", "turn_id": m["turn_id"], "name": "end_call",
                            "args": {"reason": "do_not_call"}})
        return out

    def empties(self):
        return [m for m in self.seen if m[0] in ("turn", "commit") and m[2] == ""]


ASK = [start(1), cand(1, "maybe not"), final(1, "maybe not", lang="kn-en")]


async def _asked(more=(), silence=0.15, **kw):
    brain = RefusalBrain()
    call, stt, sink = await _session(ASK + list(more), brain, refusal_silence_s=silence, **kw)
    for _ in ASK:
        await stt.step()
    assert await _wait(lambda: call.refusal_open)
    return call, stt, sink, brain


def test_silence_after_the_refusal_confirmation_ends_the_call_as_do_not_call():
    async def go():
        call, stt, sink, brain = await _asked()
        assert await _wait(lambda: call.turns[1].first_audio_at)
        assert not brain.empties() and call.refusal_timer is None             # not while it is being said
        assert await _wait(lambda: not call.playing)
        said = time.perf_counter()
        assert await _wait(lambda: brain.empties())
        assert time.perf_counter() - said >= 0.1                              # counted from the end of the playback
        assert await _wait(lambda: sink.hangups == 1)
        assert brain.empties() == [("turn", "s0", ""), ("commit", "s0", "")] and brain.langs == ["kn-en"]
        assert call.actions[-1]["name"] == "end_call" and call.actions[-1]["args"] == {"reason": "do_not_call"}
        assert call.timeline()["refusal_timeouts"] == 1 and call.timeline()["ended"]
        assert call.outbound_frames and call.log[-1]["reason"] == "agent_ended"
    asyncio.run(go())


def test_an_answer_before_the_timeout_is_an_ordinary_turn():
    async def go():
        call, stt, sink, brain = await _asked([start(2), cand(2, "go on"), final(2, "go on")])
        assert await _wait(lambda: not call.playing)
        for _ in range(3):
            await stt.step()
        assert await _wait(lambda: call.turns.get(2) and call.turns[2].reply_at)
        assert not call.refusal_open
        await _wait(lambda: not call.playing)
        await asyncio.sleep(0.4)                                              # well past the timeout
        assert not brain.empties() and sink.hangups == 0 and call.refusal_timer is None
        await call.stop()
    asyncio.run(go())


@pytest.mark.parametrize("noise", [
    [start(2), {"type": "turn_discarded", "utterance": 2, "reason": "no words"}],
    [start(2), final(2, "")],
    [start(2), cand(2, "uh"), cancelled(2), {"type": "turn_discarded", "utterance": 2, "reason": "too short"}]])
def test_noise_does_not_keep_the_call_open(noise):
    async def go():
        call, stt, sink, brain = await _asked(noise)
        assert await _wait(lambda: not call.playing)
        for _ in noise:
            await stt.step()
        assert await _wait(lambda: sink.hangups == 1) and len(brain.empties()) == 2
    asyncio.run(go())


def test_noise_over_the_confirmation_itself_does_not_keep_the_call_open():
    async def go():
        call, stt, sink, brain = await _asked([start(2), {"type": "turn_discarded", "utterance": 2}])
        assert await _wait(lambda: call.playing and call.out)
        await stt.step()                                                      # barge-in: the confirmation stops
        assert await _wait(lambda: sink.clears >= 1 and not call.out)
        await stt.step()                                                      # it was nothing
        assert await _wait(lambda: sink.hangups == 1) and len(brain.empties()) == 2
    asyncio.run(go())


def test_the_confirmation_is_heard_before_the_silence_counts_even_after_noise():
    async def go():
        brain = RefusalBrain()
        brain.hold("commit", "maybe not")
        call, stt, sink = await _session(ASK + [start(2), {"type": "turn_discarded", "utterance": 2}], brain,
                                         refusal_silence_s=0.15)
        for _ in ASK:
            await stt.step()
        assert await _wait(brain.started.is_set)
        await stt.step()                                                      # noise while the brain works
        await stt.step()
        brain.release()
        assert await _wait(lambda: call.turns[1].first_audio_at)              # the question is said
        assert await _wait(lambda: sink.hangups == 1) and len(brain.empties()) == 2
    asyncio.run(go())


def test_speech_is_not_cut_off_by_the_timeout_but_is_bounded(monkeypatch):
    async def go():
        call, stt, sink, brain = await _asked([start(2)], silence=0.1)
        monkeypatch.setattr(call_mod, "UTTERANCE_MAX_S", 0.5)
        assert await _wait(lambda: not call.playing)
        await stt.step()                                                      # speaks, and no event ever ends it
        await asyncio.sleep(0.3)
        assert not brain.empties()                                            # longer than the timeout: not cut
        assert await _wait(lambda: sink.hangups == 1) and len(brain.empties()) == 2
    asyncio.run(go())


def test_speech_while_the_empty_turn_is_decided_wins():
    async def go():
        brain_turn = [start(2), cand(2, "go on"), final(2, "go on")]
        call, stt, sink, brain = await _asked(brain_turn)
        brain.hold("turn", "")
        assert await _wait(brain.started.is_set)                              # timed out, the brain decides
        await stt.step()
        assert await _wait(lambda: call.speech_seq == 2)
        brain.release()
        for _ in range(2):
            await stt.step()
        assert await _wait(lambda: call.turns.get(2) and call.turns[2].reply_at)
        assert ("cancel", "s0", None) in brain.seen and ("commit", "s0", "") not in brain.seen
        assert call.refusal_timeouts == 0 and sink.hangups == 0 and not call.refusal_open
        await call.stop()
    asyncio.run(go())


def test_a_failing_brain_does_not_leave_the_confirmation_open():
    async def go():
        call, stt, sink, brain = await _asked([start(2), final(2, "boom")])
        assert await _wait(lambda: not call.playing)
        handle = brain.handle

        def h(m):
            if m.get("text") == "boom":
                raise RuntimeError
            return handle(m)
        brain.handle = h
        await stt.step()
        await stt.step()
        assert await _wait(lambda: sink.hangups == 1) and len(brain.empties()) == 2
    asyncio.run(go())


def test_no_empty_turn_without_a_refusal_confirmation_and_none_after_the_caller_hung_up():
    async def go():
        brain = RefusalBrain()
        call, stt, sink = await _session([cand(1, "hello"), final(1, "hello")], brain, refusal_silence_s=0.05)
        await stt.step()
        await stt.step()
        assert await _wait(lambda: call.turns.get(1) and call.turns[1].first_audio_at)
        assert await _wait(lambda: not call.playing)
        await asyncio.sleep(0.2)
        assert not brain.empties() and sink.hangups == 0
        await call.stop()

        call, stt, sink, brain = await _asked()
        assert await _wait(lambda: not call.playing)
        await call.stop()                                                     # the caller hangs up first
        await asyncio.sleep(0.3)
        assert not brain.empties() and call.refusal_timer is None
    asyncio.run(go())


# ---------------------------------------------------------------- the lead's honorific
class StartBrain(EchoBrain):
    def __init__(self):
        super().__init__()
        self.start = None

    def handle(self, m):
        if m["type"] == "start":
            self.start = m
        return super().handle(m)


@pytest.mark.parametrize("value,sent", [("sir", "sir"), ("madam", "madam"), (" Sir ", "sir"), ("MADAM", "madam"),
                                        (None, None), ("", None), ("mr", None), ("ma'am", None), ("sir madam", None),
                                        (True, None), (1, None), (["sir"], None), ({"a": "sir"}, None)])
def test_start_carries_the_leads_honorific_only_when_known(value, sent):
    assert lead_honorific(value) == sent

    async def go():
        brain = StartBrain()
        call = CallSession(CallMeta("SYNTH-t", synthetic=True, honorific=value), EventStt([]), brain, Sink().send_audio,
                           tick_s=0.002)
        await call.start()
        await call.stop()
        assert brain.start.get("honorific") == sent and ("honorific" in brain.start) == (sent is not None)
    asyncio.run(go())


def test_honorific_comes_from_the_call_metadata_of_every_transport(monkeypatch):
    import json

    from fastapi.testclient import TestClient
    from runamarga_gateway import brain as brain_mod
    from runamarga_gateway import server
    monkeypatch.setattr(brain_mod, "make_brain", lambda kind: StartBrain())   # the pool builds them (2026-12-01)
    monkeypatch.setattr(server, "make_brain", lambda kind: StartBrain())
    cfg = server.GatewayConfig(stt="scripted", brain="echo", audiosocket_port=0, rtp_port=0, tick_s=0.005)
    app = server.create_app(cfg)
    with TestClient(app) as client:
        for given, sent in (("madam", "madam"), (None, None), ("boss", None)):
            params = {"synthetic": "true", **({"honorific": given} if given else {})}
            with client.websocket_connect("/v1/media?dialect=twilio") as ws:
                ws.send_text(json.dumps({"event": "start", "start": {
                    "streamSid": "S1", "callSid": f"C-{given}", "customParameters": params,
                    "mediaFormat": {"encoding": "audio/x-mulaw", "sampleRate": 8000}}}))
                ws.receive_text()                                             # the greeting: start has been sent
                assert app.state.gateway.calls[f"C-{given}"].brain.start.get("honorific") == sent
                ws.send_text(json.dumps({"event": "stop"}))
    # AudioSocket and RTP: the details posted before the audio
    gw = server.Gateway(cfg)
    gw.meta["a-1"] = {"call_id": "a-1", "honorific": "sir"}
    gw.meta["ssrc:7"] = {"rtp_ssrc": 7, "call_id": "r-1", "honorific": "madam"}
    assert gw.meta_for("a-1", "a-1", "slin16", "audiosocket").honorific == "sir"
    assert gw.meta_for("ssrc:7", "rtp-7", "ulaw", "rtp").honorific == "madam"
    assert gw.meta_for("ssrc:8", "rtp-8", "ulaw", "rtp").honorific is None


# ---------------------------------------------------------------------------------------------- settings file
def test_the_refusal_silence_comes_from_the_settings_file(tmp_path):
    from runamarga_gateway.server import GatewayConfig
    assert GatewayConfig.load().refusal_silence_s == 6.0                      # the repo's own configs/gateway.yaml
    f = tmp_path / "gateway.yaml"
    assert GatewayConfig.load(f).refusal_silence_s == 6.0                     # no file: the default
    f.write_text("refusal_silence_s: 4", encoding="utf-8")
    assert GatewayConfig.load(f).refusal_silence_s == 4.0
    assert GatewayConfig.load(f, refusal_silence_s=9.0, http_port=1).refusal_silence_s == 9.0
    for bad in ("0", "-1", "soon", ".inf", ".nan", "true", ""):
        f.write_text(f"refusal_silence_s: {bad}", encoding="utf-8")
        with pytest.raises(ValueError):
            GatewayConfig.load(f)
