"""Gateway: disclosure before any clip, data deletion requests, silence at delete_confirm, the Hindi handoff; with stand-in
brains, and with the real brain of configs/gateway.yaml (rules only) when it is on this machine. CPU only, synthetic texts."""
import asyncio
import json

import pytest

from runamarga_gateway.brain import brain_src, make_brain
from runamarga_gateway.call import NO_CLIP_BEFORE, CallMeta, CallSession
from runamarga_gateway.mock_tts import MockTTS
from test_gateway import EventStt, Sink, _wait
from test_gateway_acks import AckBrain
from test_gateway_turns import StepBrain, cand, final, start


class B(AckBrain):
    """`segments` / `lang` of the replies by text; `actions` of the commit by text; `at_end`: the answer to `end`."""

    def __init__(self, first=(), segments=None, langs=None, actions=None, at_end=(), **kw):
        super().__init__(**kw)
        self.first, self.seg, self.langs, self.act, self.at_end = first, segments or {}, langs or {}, actions or {}, at_end
        self.texts = {}

    def handle(self, m):
        out = super().handle(m)
        text = m.get("text")
        if m["type"] == "turn":
            self.texts[m["turn_id"]] = text
        for o in out:
            if o["type"] == "reply_end":
                if m["type"] == "start":
                    o["segments"] = list(self.first)
                elif text in self.seg:
                    o["segments"] = list(self.seg[text])
                if text in self.langs:
                    o["lang"] = self.langs[text]
        if m["type"] == "commit":
            out += [{"type": "action", "turn_id": m["turn_id"], **a} for a in self.act.get(text, ())]
        if m["type"] == "end":
            out = [{"type": "ack"}, *({"type": "action", **a} for a in self.at_end)]
        return out


async def call_of(events, brain, quiet=True, tts=None, **kw):
    stt, sink, rows = EventStt(events), Sink(), []
    kw.setdefault("ack_wait_s", 0.02)
    call = CallSession(CallMeta("SYNTH-c", consent="given", ai_disclosed=True, synthetic=True), stt, brain, sink.send_audio,
                       sink.send_clear, sink.hangup, tts=tts, tick_s=kw.pop("tick_s", 0.002), on_action=rows.append, **kw)
    await call.start()
    if quiet:
        assert await _wait(lambda: not call.playing)
    return call, stt, sink, rows


# ---------------------------------------------------------------------------------------------- disclosure
@pytest.mark.parametrize("segment", ["disclosure", "consent"])
def test_no_clip_before_the_disclosure_has_been_heard(segment):
    async def go():
        brain = B(first=[segment, "ask.loan_type"])
        call, stt, sink, _ = await call_of([start(1), cand(1), final(1)], brain, quiet=False, tick_s=0.02)
        assert call.playing and not call.disclosed
        await stt.step()                                        # the caller talks over it: it was not heard
        assert await _wait(lambda: sink.clears == 1)
        await stt.step()
        assert await _wait(lambda: call.acks["not_allowed"] == 1) and call.acks["played"] == 0
        assert call.turns[1].ack_ok is True                     # the brain's rules alone would have allowed it
        await call.stop()
        call, stt, sink, _ = await call_of([cand(1)], B(first=[segment, "ask.loan_type"]))
        assert call.disclosed                                   # heard to its end
        await stt.step()
        assert await _wait(lambda: call.acks["played"] == 1)
        await call.stop()
    asyncio.run(go())


def test_how_much_of_an_interrupted_disclosure_was_heard_reaches_the_brain_before_the_callers_words():
    async def go():
        for frames, text in ((0, ""), (1, "Hello,")):                         # cut inside the first clause / after it
            brain, order = B(first=["disclosure", "ask.loan_type"]), []
            handle = brain.handle
            brain.handle = lambda m: (order.append((m["type"], m.get("turn_id"))), handle(m))[1]
            call, stt, sink, _ = await call_of([start(1), cand(1), final(1)], brain, quiet=False, tick_s=0.01)
            n = len(call.speaking[0].speech.clauses[0].frames)
            assert await _wait(lambda: call.speaking[0].sent >= (n + 2 if frames else 2))
            for _ in range(3):
                await stt.step()
            assert await _wait(lambda: call.turns.get(1) and call.turns[1].first_audio_at)
            assert [m for m in brain.spoken() if m[0] == "start"] == [("start", text, False)] and not call.disclosed
            at = [k for k in order if k[0] in ("spoken", "turn", "commit")]
            assert at.index(("spoken", "start")) < at.index(("turn", "u1"))
            await call.stop()
    asyncio.run(go())


def test_a_disclosure_reported_while_the_brain_still_decides_waits_its_turn_but_comes_before_the_commit_of_those_words():
    """`spoken` goes through the same queue as `turn` / `commit`: whatever the order of the events, the brain has it in order."""
    async def go():
        brain = B(first=["disclosure", "ask.loan_type"])
        order, handle = [], brain.handle
        brain.handle = lambda m: (order.append((m["type"], m.get("turn_id"))), handle(m))[1]
        call, stt, sink, _ = await call_of([start(1), cand(1), final(1)], brain, quiet=False, tick_s=0.02)
        assert await _wait(lambda: call.speaking[0].sent >= 2)
        for _ in range(3):
            await stt.step()                                                  # all three before the brain has answered anything
        assert await _wait(lambda: ("commit", "u1") in order)
        assert order.index(("spoken", "start")) < order.index(("turn", "u1")) < order.index(("commit", "u1"))
        await call.stop()
    asyncio.run(go())


def test_the_whole_disclosure_is_reported_as_complete():
    async def go():
        brain = B(first=["disclosure", "ask.loan_type"])
        call, *_ = await call_of([], brain)
        assert await _wait(lambda: brain.spoken() == [("start", "Hello, this is a test line.", True)]) and call.disclosed
        await call.stop()
    asyncio.run(go())


@pytest.mark.parametrize("segment", ["disclosure", "disclosure_short", "consent"])
@pytest.mark.parametrize("cut", [False, True])
def test_clips_come_back_once_the_repeated_disclosure_has_been_heard(segment, cut):
    async def go():
        brain = B(first=["disclosure", "ask.loan_type"], segments={"hello": [segment, "ask.loan_type"]})
        call, stt, sink, _ = await call_of([start(1), cand(1, "hello"), final(1, "hello"), start(2), cand(2), final(2)], brain,
                                           quiet=False, tick_s=0.01, ack_wait_s=0.05)
        for _ in range(3):
            await stt.step()                                                  # the first one is interrupted; the brain repeats it
        assert await _wait(lambda: call.turns.get(1) and call.turns[1].first_audio_at) and not call.disclosed
        assert call.turns[1].clip is None                                     # and no clip stands before the repetition
        if cut:
            await stt.step()
            assert await _wait(lambda: len(call.barge_ins) == 2)
        else:
            assert await _wait(lambda: call.disclosed and not call.playing)
            await stt.step()
        await stt.step()
        assert await _wait(lambda: call.acks["not_allowed" if cut else "played"] >= (2 if cut else 1))
        assert call.disclosed is not cut and call.acks["played"] == (not cut)
        await call.stop()
    asyncio.run(go())


def test_no_clip_while_the_first_reply_is_still_being_decided():
    async def go():
        brain = B(first=["disclosure"])
        brain.hold("start", None)
        stt, sink = EventStt([start(1), cand(1)]), Sink()
        call = CallSession(CallMeta("SYNTH-c", synthetic=True), stt, brain, sink.send_audio, sink.send_clear, sink.hangup,
                           tick_s=0.002, ack_wait_s=0.02)
        task = asyncio.create_task(call.start())
        assert await _wait(brain.started.is_set)
        await stt.step()
        await stt.step()
        assert await _wait(lambda: call.acks["not_allowed"] == 1) and not sink.audio
        brain.release()
        await task
        await call.stop()
    asyncio.run(go())


@pytest.mark.parametrize("segment", sorted(NO_CLIP_BEFORE))
def test_no_clip_before_the_fixed_sentences_whatever_ack_says(segment):
    async def go():
        brain = B(segments={"loan beku": [segment]}, end={"ack": True})
        call, stt, sink, _ = await call_of([cand(1)], brain)
        await stt.step()
        assert await _wait(lambda: call.acks["not_allowed"] == 1) and call.acks["played"] == 0
        await call.stop()
    asyncio.run(go())


# ---------------------------------------------------------------------------------------------- deletion requests
DELETE = {"name": "data_deletion_request", "args": {"confirmed": True}}
END = {"name": "end_call", "args": {"reason": "data_deletion_request"}}


@pytest.mark.parametrize("actions", [[DELETE, END], [DELETE], [END]])
def test_a_deletion_request_ends_the_call_after_the_reply_as_do_not_call(actions):
    async def go():
        brain = B(segments={"yes": ["delete_recorded"]}, actions={"yes": actions})
        call, stt, sink, rows = await call_of([cand(1, "yes"), final(1, "yes")], brain, ack_wait_s=5)
        await stt.step()
        await stt.step()
        assert await _wait(lambda: sink.hangups == 1)
        assert call.turns[1].first_audio_at and call.turns[1].spoken == "all"         # the sentence was said first
        tl = call.timeline()
        assert tl["do_not_call"] and tl["ended"] and [a["name"] for a in tl["actions"]] == [a["name"] for a in actions]
        assert tl["data_deletion"] == ({"confirmed": True} if DELETE in actions else None)
        assert [r["name"] for r in rows] == [a["name"] for a in actions]
        assert all(r["call_id"] == "SYNTH-c" and r["synthetic"] and r["do_not_call"] for r in rows)
        assert "yes" not in json.dumps(rows) and "You said" not in json.dumps(rows)    # no words of the call
    asyncio.run(go())


def test_a_deletion_request_that_comes_as_the_answer_to_end_is_logged():
    async def go():
        a = {"name": "data_deletion_request", "args": {"confirmed": False}}
        call, stt, sink, rows = await call_of([], B(at_end=[a]))
        await call.stop()                                       # the caller hung up at the confirmation
        assert await _wait(lambda: rows)
        assert rows[0]["name"] == "data_deletion_request" and rows[0]["args"] == {"confirmed": False}
        assert call.timeline()["do_not_call"] and call.timeline()["data_deletion"] == {"confirmed": False}
    asyncio.run(go())


def test_a_confirmed_request_is_not_made_unconfirmed_by_a_later_one():
    async def go():
        again = {"name": "data_deletion_request", "args": {"confirmed": False}}
        brain = B(actions={"yes": [DELETE, END]}, at_end=[again])
        call, stt, sink, rows = await call_of([cand(1, "yes"), final(1, "yes")], brain, ack_wait_s=5)
        await stt.step()
        await stt.step()
        assert await _wait(lambda: len(rows) == 3)
        assert call.data_deletion == {"confirmed": True}
    asyncio.run(go())


@pytest.mark.parametrize("reason,dnc", [("do_not_call", True), ("not_interested", False), ("consent_refused", False)])
def test_do_not_call_is_kept_for_the_other_reasons_as_they_mean_it(reason, dnc):
    async def go():
        brain = B(actions={"bye": [{"name": "end_call", "args": {"reason": reason}}]})
        call, stt, sink, rows = await call_of([cand(1, "bye"), final(1, "bye")], brain, ack_wait_s=5)
        await stt.step()
        await stt.step()
        assert await _wait(lambda: sink.hangups == 1)
        assert call.do_not_call is dnc and len(rows) == dnc and call.data_deletion is None
    asyncio.run(go())


def test_a_failing_log_does_not_end_the_call_and_is_seen():
    async def go():
        def full(row):
            raise OSError("disk full")
        stt, sink = EventStt([cand(1, "yes"), final(1, "yes")]), Sink()
        call = CallSession(CallMeta("SYNTH-c", synthetic=True), stt, B(actions={"yes": [DELETE, END]}), sink.send_audio,
                           sink.send_clear, sink.hangup, tick_s=0.002, ack_wait_s=5, on_action=full)
        await call.start()
        assert await _wait(lambda: not call.playing)
        await stt.step()
        await stt.step()
        assert await _wait(lambda: sink.hangups == 1)
        assert call.do_not_call and {"in": "on_action", "error": "OSError"} in [e["data"] for e in call.log if e["kind"] == "error"]
    asyncio.run(go())


def test_the_gateway_writes_the_log_one_line_per_action(tmp_path):
    from runamarga_gateway.server import Gateway, GatewayConfig

    async def go():
        f = tmp_path / "logs" / "actions.jsonl"
        gw = Gateway(GatewayConfig(stt="scripted", brain="echo", audiosocket_port=0, rtp_port=0, actions_log=str(f)))
        sinks = [Sink() for _ in range(5)]
        calls = [gw.new_call(CallMeta(f"SYNTH-{i}", synthetic=True), s.send_audio) for i, s in enumerate(sinks)]
        await asyncio.gather(*(asyncio.to_thread(c._action, {"type": "action", **DELETE}) for c in calls))
        rows = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines()]
        assert sorted(r["call_id"] for r in rows) == [f"SYNTH-{i}" for i in range(5)]
        assert all(r["name"] == "data_deletion_request" and r["time"] and r["do_not_call"] for r in rows)
    asyncio.run(go())
    assert GatewayConfig.load(stt="scripted").actions_log == "logs/gateway_actions.jsonl"
    f = tmp_path / "gateway.yaml"
    f.write_text("actions_log: 5", encoding="utf-8")
    with pytest.raises(ValueError):
        GatewayConfig.load(f)


# ---------------------------------------------------------------------------------------------- silence at delete_confirm
class DeleteBrain(StepBrain):
    def __init__(self, segment="delete_confirm"):
        super().__init__()
        self.segment, self.open = segment, False

    def handle(self, m):
        out, text = super().handle(m), m.get("text")
        for o in out:
            if o["type"] == "reply_end" and m["type"] == "turn":
                o["segments"] = [self.segment] if text == "delete my data" else ["delete_recorded"] if text == "" else ["ok"]
        if m["type"] == "commit":
            if text == "" and self.open:
                out += [{"type": "action", "turn_id": m["turn_id"], "name": "data_deletion_request", "args": {"confirmed": False}},
                        {"type": "action", "turn_id": m["turn_id"], **END}]
            self.open = text == "delete my data"
        return out


def test_silence_at_the_deletion_confirmation_sends_the_empty_turn():
    async def go():
        brain = DeleteBrain()
        call, stt, sink, rows = await call_of([cand(1, "delete my data"), final(1, "delete my data")], brain,
                                              refusal_silence_s=0.15, ack_wait_s=5)
        await stt.step()
        await stt.step()
        assert await _wait(lambda: call.turns.get(1) and call.turns[1].first_audio_at) and call.refusal_open
        assert await _wait(lambda: sink.hangups == 1)
        assert [m[:2] for m in brain.seen if m[2] == ""] == [("turn", "s0"), ("commit", "s0")]
        assert call.timeline()["refusal_timeouts"] == 1 and call.data_deletion == {"confirmed": False} and call.do_not_call
        assert [r["name"] for r in rows] == ["data_deletion_request", "end_call"]
    asyncio.run(go())


def test_an_answer_at_the_deletion_confirmation_is_an_ordinary_turn():
    async def go():
        brain = DeleteBrain()
        call, stt, sink, rows = await call_of([cand(1, "delete my data"), final(1, "delete my data"), start(2),
                                               cand(2, "no"), final(2, "no")], brain, refusal_silence_s=0.3, ack_wait_s=5)
        for _ in range(2):
            await stt.step()
        assert await _wait(lambda: call.turns.get(1) and call.turns[1].first_audio_at and not call.playing)
        for _ in range(3):
            await stt.step()
        assert await _wait(lambda: call.turns.get(2) and call.turns[2].first_audio_at)
        await asyncio.sleep(0.5)
        assert not call.refusal_open and not rows and not call.done.is_set() and not [m for m in brain.seen if m[2] == ""]
        await call.stop()
    asyncio.run(go())


# ---------------------------------------------------------------------------------------------- Hindi
HANDOFF = {"name": "handoff", "args": {"reason": "unsupported_language"}}


class Voices(MockTTS):
    def __init__(self, langs):
        super().__init__()
        self.langs, self.said = langs, []

    def synthesize(self, text, lang=None):
        self.said.append((text, lang))
        return super().synthesize(text, lang)


def test_the_language_of_the_reply_goes_to_the_tts():
    async def go():
        tts = Voices(("kn", "en", "hi"))
        call, stt, sink, rows = await call_of([cand(1, "hindi"), final(1, "hindi")],
                                              B(langs={"hindi": "hi"}, actions={"hindi": [HANDOFF]}), tts=tts, ack_wait_s=5)
        for _ in range(2):
            await stt.step()
        assert await _wait(lambda: sink.hangups == 1)
        assert [x for x in tts.said if x[1]] == [("You said:", "hi"), ("hindi", "hi")] and tts.said[0][1] is None
        assert call.turns[1].spoken == "all" and call.turns[1].no_voice is None and not rows
    asyncio.run(go())


@pytest.mark.parametrize("actions", [[HANDOFF], []])
def test_without_a_hindi_voice_nothing_is_said_it_is_logged_and_handed_off(actions):
    async def go():
        tts, brain = Voices(("kn", "en")), B(langs={"hindi": "hi"}, actions={"hindi": actions})
        call, stt, sink, rows = await call_of([cand(1, "hindi"), final(1, "hindi")], brain, tts=tts, ack_wait_s=5)
        before = len(sink.audio)
        for _ in range(2):
            await stt.step()
        assert await _wait(lambda: sink.hangups == 1)
        assert len(sink.audio) == before and all(lang is None for _, lang in tts.said)      # no Hindi words in another voice
        t = call.turns[1]
        assert t.no_voice == "hi" and t.spoken == "nothing" and t.first_audio_at is None
        assert [a["name"] for a in call.actions] == ["handoff"] and len(call.actions) == 1
        assert call.actions[0]["args"]["reason"] == ("unsupported_language" if actions else "no_voice:hi")
        assert [(r["name"], r["args"]) for r in rows] == [("no_voice", {"lang": "hi"})] and not call.do_not_call
        assert await _wait(lambda: ("u1", "", False) in brain.spoken())
    asyncio.run(go())


def test_a_fresh_reply_in_hindi_on_commit_counts_too():
    async def go():
        class Fresh(B):
            def handle(self, m):
                out = super().handle(m)
                if m["type"] == "commit":
                    for o in out:
                        if o["type"] == "reply_end":
                            o["lang"] = "hi"
                return out
        call, stt, sink, rows = await call_of([cand(1, "a"), final(1, "a b")], Fresh(), tts=Voices(("kn", "en")), ack_wait_s=5)
        for _ in range(2):
            await stt.step()
        assert await _wait(lambda: sink.hangups == 1) and call.turns[1].no_voice == "hi"
    asyncio.run(go())


# ---------------------------------------------------------------------------------------------- the real brain (rules only)
def _real():
    src = brain_src()
    if src is None or not (src / "runamarga_brain").is_dir():
        pytest.skip("the brain (configs/gateway.yaml brain_src) is not on this machine")
    return make_brain("dialog")


def _real_call(text, **kw):
    from kanglish_stt.lang import turn_language             # the language fields as the STT sends them

    async def go():
        brain = _real()
        f = {"confidence": 0.95, **turn_language(text)}
        ev = [cand(1, text) | f, final(1, text, **f)]
        call, stt, sink, rows = await call_of(ev, brain, **kw)
        disclosed = call.disclosed
        for _ in ev[:2]:
            await stt.step()
            await asyncio.sleep(0.15)
        await _wait(lambda: call.turns[1].spoken)
        return call, stt, sink, rows, brain, disclosed
    return go


def test_real_brain_first_reply_is_a_disclosure():
    brain = _real()
    out = brain.handle({"type": "start", "call_id": "SYNTH-d", "consent": "given", "ai_disclosed": True, "synthetic": True})
    end = next(o for o in out if o["type"] == "reply_end")
    assert "disclosure" in end["segments"] and not end["ack"]


@pytest.mark.parametrize("text", ["are you a robot?", "will it be approved?", "how long will it take?", "delete my data"])
def test_real_brain_no_clip_before_the_callers_own_questions(text):
    async def go():
        call, _, _, _, _, disclosed = await _real_call(text, ack_wait_s=0.02)()
        assert disclosed and call.acks["played"] == 0 and call.turns[1].clip is None
        await call.stop()
    asyncio.run(go())


def test_real_brain_silence_at_the_deletion_confirmation():
    async def go():
        call, stt, sink, rows, brain, _ = await _real_call("delete my data", refusal_silence_s=0.2)()
        assert await _wait(lambda: sink.hangups == 1)
        assert call.do_not_call and call.data_deletion is not None and call.refusal_timeouts == 1
        assert "data_deletion_request" in [r["name"] for r in rows]
    asyncio.run(go())


def test_real_brain_hanging_up_at_the_deletion_confirmation():
    async def go():
        call, stt, sink, rows, brain, _ = await _real_call("delete my data", refusal_silence_s=30)()
        assert call.refusal_open
        await call.stop()
        assert await _wait(lambda: rows)
        assert rows[0]["name"] == "data_deletion_request" and rows[0]["args"] == {"confirmed": False} and call.do_not_call
    asyncio.run(go())


def test_real_brain_hindi_is_handed_off_without_a_word_in_another_voice():
    async def go():
        call, stt, sink, rows, brain, _ = await _real_call("मुझे लोन चाहिए")()
        assert await _wait(lambda: sink.hangups == 1)
        assert "handoff" in [a["name"] for a in call.actions]
        return call, rows
    call, rows = asyncio.run(go())
    if call.turns[1].no_voice:                                  # the brain sent lang: "hi"
        assert call.turns[1].spoken == "nothing" and rows[0]["name"] == "no_voice"
    else:
        pytest.fail("the brain did not mark its Hindi sentence with lang")
