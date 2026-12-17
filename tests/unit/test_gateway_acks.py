"""Gateway: acknowledgement clips on ack_ok, the clip folder and its rotation, clause-by-clause playback with `spoken`, the
abort hook, per-turn timings. Scripted STT events and brains: no GPU, no network, no STT service, no model."""
import asyncio
import threading
import time
import wave

import numpy as np
import pytest

from runamarga_gateway.brain import EchoBrain
from runamarga_gateway.clips import MIN_PER_LANG, Clip, ClipBank, Rotation
from runamarga_gateway.codecs import FRAME
from runamarga_gateway.mock_tts import MockTTS
from runamarga_gateway.speech import Speech, speak, split_clauses
from test_gateway import _wait
from test_gateway_turns import RefusalBrain, StepBrain, cancelled, cand, final, start, _session


class AckBrain(StepBrain):
    """`ack`: fields of ack_ok (None: the brain does not know ack_check). `end`: fields of the speculative reply_end."""

    def __init__(self, ack=(), end=(), reply=None, **kw):
        super().__init__(**kw)
        self.ack, self.end, self.reply = None if ack is None else dict(ack), dict(end), reply

    def handle(self, m):
        out = super().handle(m)
        if m["type"] == "ack_check":
            return [{**out[0], **self.ack}] if self.ack is not None else [{"type": "error", "message": "unknown"}]
        for o in out:
            if o["type"] == "reply_end" and m["type"] == "turn":
                o.update(self.end)
            if o["type"] == "reply_delta" and m["type"] == "turn" and self.reply:
                o["text"] = self.reply
        return out

    def spoken(self):
        return [(m["turn_id"], m["text"], m["complete"]) for m in self.side if m["type"] == "spoken"]


# ---------------------------------------------------------------------------------------------- when a clip plays
def test_the_clip_plays_on_ack_ok_while_the_brain_still_decides_with_its_lang_and_honorific():
    async def go():
        brain = AckBrain(ack={"lang": "en", "hon": "madam"})
        brain.hold("turn", "loan beku")
        call, stt, sink = await _session([cand(1), final(1)], brain, ack_wait_s=0.05)
        t0 = time.perf_counter()
        await stt.step()
        assert await _wait(lambda: call.acks["played"] == 1) and not brain.go.is_set()     # the turn still runs
        assert time.perf_counter() - t0 >= 0.03                                            # not before the wait
        t = call.turns[1]
        assert t.ack_ok is True and t.clip_text in ("ಹ್ಞೂ", "Okay madam") and "-en-" in t.clip
        assert await _wait(lambda: t.ack_audio_at and not call.playing)
        brain.release()
        await stt.step()
        assert await _wait(lambda: t.first_audio_at) and t.ack_ok_at <= t.ack_audio_at <= t.first_audio_at
        await call.stop()
    asyncio.run(go())


def test_the_honorific_of_the_clip_is_the_one_of_ack_ok():
    async def go():
        for ack, words in (({"hon": "sir"}, {"ಹ್ಞೂ", "ಸರಿ sir"}), ({"hon": "boss"}, {"ಹ್ಞೂ", "ಸರಿ"}), ({}, {"ಹ್ಞೂ", "ಸರಿ"})):
            brain = AckBrain(ack=ack, end={"hon": "madam"})     # the clip never takes it from somewhere else
            call, stt, sink = await _session([cand(1), final(1), cand(2), final(2)], brain)
            for u in (1, 2):
                await stt.step()
                assert await _wait(lambda: call.acks["played"] == u)
                await stt.step()
                assert await _wait(lambda: call.turns.get(u) and call.turns[u].first_audio_at and not call.playing)
            assert {call.turns[1].clip_text, call.turns[2].clip_text} == words
            await call.stop()
    asyncio.run(go())


@pytest.mark.parametrize("ack,end", [({"ok": False, "reason": "refusal"}, {}), ({"ok": False}, {"ack": True}),
                                     ({"ok": None}, {}), ({"ok": "yes"}, {}), ({}, {"ack": False}),
                                     (None, {"ack": False}), (None, {"ack": None})])
def test_no_clip_when_either_answer_says_no(ack, end):
    async def go():
        brain = AckBrain(ack=ack, end=end)
        call, stt, sink = await _session([cand(1), final(1)], brain, ack_wait_s=0.06)
        await stt.step()
        assert await _wait(lambda: call.acks["not_allowed"] == 1)
        assert call.acks["played"] == 0 and call.turns[1].ack_skipped == "not_allowed" and call.turns[1].clip is None
        assert call.turns[1].ack_reason == (ack or {}).get("reason")
        await stt.step()
        assert await _wait(lambda: call.turns.get(1) and call.turns[1].first_audio_at) and call.turns[1].ack_audio_at is None
        await call.stop()
    asyncio.run(go())


def test_a_brain_without_ack_check_decides_with_its_reply_as_before():
    async def go():
        for brain in (AckBrain(ack=None, end={"ack": True, "hon": "sir"}), AckBrain(ack={"turn_id": "u9"}),
                      AckBrain(ack={"type": "ack"})):
            brain.hold("turn", "loan beku")
            call, stt, sink = await _session([cand(1)], brain)
            await stt.step()
            assert await _wait(brain.started.is_set)
            await asyncio.sleep(0.08)
            assert call.acks["played"] == 0                     # it does not know yet
            brain.release()
            assert await _wait(lambda: call.acks["played"] == 1) and call.turns[1].ack_ok is None
            await call.stop()
    asyncio.run(go())


def test_no_clip_when_the_reply_is_there_within_the_wait():
    async def go():
        call, stt, sink = await _session([cand(1), final(1)], AckBrain(), ack_wait_s=0.2)
        await stt.step()
        await stt.step()                                        # the end of the turn comes before the wait is over
        assert await _wait(lambda: call.turns.get(1) and call.turns[1].first_audio_at)
        assert await _wait(lambda: call.acks["ready"] == 1) and call.acks["played"] == 0
        await call.stop()
    asyncio.run(go())


@pytest.mark.parametrize("skip", [False, True])
def test_a_prepared_reply_that_waits_for_the_end_of_the_turn(skip):
    """Prepared is not played: without the clip the caller would hear nothing until the turn's end."""
    async def go():
        call, stt, sink = await _session([cand(1)], AckBrain(), ack_wait_s=0.06, ack_skip_prepared=skip)
        await stt.step()
        assert await _wait(lambda: call.acks["ready" if skip else "played"] == 1)
        assert call.acks["played"] == (not skip) and "u1" in call.spec
        await call.stop()
    asyncio.run(go())


def test_no_clip_when_the_caller_goes_on_during_the_wait():
    async def go():
        call, stt, sink = await _session([cand(1), cancelled(1), cand(1, "loan beku ri")], AckBrain(), ack_wait_s=0.1)
        await stt.step()
        await stt.step()
        assert await _wait(lambda: call.acks["cancelled"] == 1)
        assert call.acks["played"] == 0 and sink.clears == 0    # nothing was cut either
        await stt.step()
        assert await _wait(lambda: call.acks["played"] == 1)    # the next pause
        await call.stop()
    asyncio.run(go())


def test_no_clip_when_the_caller_speaks_again_before_it():
    async def go():
        call, stt, sink = await _session([start(1), cand(1), start(2)], AckBrain(), ack_wait_s=0.1)
        for _ in range(3):
            await stt.step()
        assert await _wait(lambda: call.acks["busy"] == 1) and call.acks["played"] == 0
        await call.stop()
    asyncio.run(go())


def test_no_clip_while_the_agent_speaks_and_never_two_in_a_row():
    async def go():
        call, stt, sink = await _session([cand(1), cand(2), cand(3)], AckBrain(), tick_s=0.02, quiet=False)
        assert call.playing and call.out                        # the greeting
        await stt.step()
        assert await _wait(lambda: call.acks["busy"] == 1) and call.acks["played"] == 0
        call.out.clear()
        assert await _wait(lambda: not call.playing)
        await stt.step()
        assert await _wait(lambda: call.acks["played"] == 1 and not call.playing)
        await stt.step()
        assert await _wait(lambda: call.acks["twice"] == 1) and call.acks["played"] == 1
        await call.stop()
    asyncio.run(go())


def test_no_clip_before_an_early_commit():
    async def go():
        brain = AckBrain(ack={"ok": False, "reason": "early_commit"}, end={"commit_early": True})
        call, stt, sink = await _session([cand(1)], brain, ack_wait_s=0.05)
        await stt.step()
        assert await _wait(lambda: call.turns.get(1) and call.turns[1].first_audio_at)
        await asyncio.sleep(0.1)
        assert call.acks["played"] == 0 and call.turns[1].early_commit
        await call.stop()
        brain = AckBrain(end={"commit_early": True})            # even when ack_ok had said yes
        call, stt, sink = await _session([cand(1)], brain, ack_wait_s=0.05)
        await stt.step()
        assert await _wait(lambda: call.acks["ready"] == 1) and call.acks["played"] == 0
        await call.stop()
    asyncio.run(go())


def test_no_clip_while_an_early_commit_is_still_running():
    async def go():
        brain = AckBrain(end={"commit_early": True})
        brain.hold("commit", "loan beku")
        call, stt, sink = await _session([cand(1)], brain, ack_wait_s=0.1)
        await stt.step()
        assert await _wait(brain.started.is_set)                # the reply is about to be played
        assert await _wait(lambda: call.acks["ready"] == 1) and call.acks["played"] == 0
        brain.release()
        assert await _wait(lambda: call.turns[1].first_audio_at)
        await call.stop()
    asyncio.run(go())


def test_ack_ok_for_other_words_is_not_used():
    async def go():
        brain = AckBrain()
        brain.hold("turn", "loan beku")
        call, stt, sink = await _session([cand(1), final(1, "loan beda")], brain, ack_wait_s=0.1)
        await stt.step()
        await stt.step()                                        # the final says something else (a refusal, perhaps)
        assert await _wait(lambda: call.acks["ready"] == 1) and call.acks["played"] == 0
        brain.release()
        assert await _wait(lambda: call.turns.get(1) and call.turns[1].first_audio_at) and call.turns[1].reply == "You said: loan beda"
        await call.stop()
    asyncio.run(go())


def test_the_clip_stops_when_the_caller_goes_on_and_the_time_is_kept():
    async def go():
        call, stt, sink = await _session([cand(1), cancelled(1)], AckBrain(), tick_s=0.02, ack_wait_s=0.0, quiet=False)
        call.out.clear()
        assert await _wait(lambda: not call.playing)
        await stt.step()
        assert await _wait(lambda: call.turns.get(1) and call.turns[1].ack_audio_at)
        await stt.step()
        assert await _wait(lambda: sink.clears == 1)
        t = call.turns[1]
        assert not call.out and call.acks["stopped"] == 1 and t.clip_stopped_at >= t.ack_audio_at and t.clip
        await call.stop()
    asyncio.run(go())


def test_parallel_calls_share_the_clips_but_not_the_rotation():
    async def go():
        bank = ClipBank.placeholders()
        calls = [await _session([cand(1), final(1), cand(2)], AckBrain(), clips=bank) for _ in range(6)]
        for u in (1, 2):
            for call, stt, _ in calls:
                await stt.step()
            for call, stt, _ in calls:
                assert await _wait(lambda: call.acks["played"] == u)
                if u == 1:
                    await stt.step()
                    assert await _wait(lambda: call.turns[1].first_audio_at and not call.playing)
        clips = [(c.turns[1].clip, c.turns[2].clip) for c, _, _ in calls]
        assert len(set(clips)) == 1 and clips[0][0] != clips[0][1]       # every call starts its own round
        for call, _, _ in calls:
            await call.stop()
    asyncio.run(go())


# ---------------------------------------------------------------------------------------------- the clips
def test_placeholder_clips_are_marked_and_complete():
    bank = ClipBank.load(None)
    assert bank.placeholder and bank.summary()["placeholder"] is True
    assert all(c.id.startswith("PLACEHOLDER-") and c.placeholder for c in bank.clips)
    for lang in ("kn", "en"):
        assert len(bank.pool(lang, None)) >= MIN_PER_LANG and all(c.hon is None for c in bank.pool(lang, None))
    assert all(len(f) == FRAME for c in bank.clips for f in c.frames)


@pytest.mark.parametrize("lang,hon", [("kn", None), ("en", None), ("kn", "sir"), ("en", "madam"), ("xx", "boss")])
def test_rotation_never_the_same_clip_or_word_twice_in_a_row_and_uses_all(lang, hon):
    r = Rotation(ClipBank.placeholders())
    got = [r.next(lang, hon) for _ in range(60)]
    assert all(a.id != b.id and a.word != b.word for a, b in zip(got, got[1:]))
    assert {c.id for c in got} == {c.id for c in r.bank.pool("kn" if lang == "xx" else lang, None if hon == "boss" else hon)}
    assert {c.hon for c in got} <= {None, hon if hon != "boss" else None}


def test_rotation_over_a_change_of_language_and_honorific():
    r, rng = Rotation(ClipBank.placeholders()), np.random.default_rng(1)
    last = None
    for _ in range(300):
        lang, hon = str(rng.choice(["kn", "en"])), [None, "sir", "madam"][int(rng.integers(3))]
        c = r.next(lang, hon)
        assert c.lang == lang and c.hon in (None, hon) and (last is None or (c.id != last.id and c.word != last.word))
        last = c


def test_rotation_with_one_word_only_still_changes_the_recording():
    frames = ClipBank.placeholders().clips[0].frames
    bank = ClipBank([Clip(f"{lang}{i}", lang, "ಹ್ಞೂ", None, frames) for lang in ("kn", "en") for i in range(6)])
    r = Rotation(bank)
    got = [r.next("kn", None).id for _ in range(20)]
    assert all(a != b for a, b in zip(got, got[1:])) and len(set(got)) == 6


def _wav(path, seconds=0.3, rate=8000, channels=1):
    x = (3000 * np.sin(np.arange(int(seconds * rate) * channels) / 5)).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels), w.setsampwidth(2), w.setframerate(rate), w.writeframes(x.tobytes())


def _folder(tmp_path, change=None, **wav):
    rows = []
    for lang in ("kn", "en"):
        for i in range(6):
            rows.append({"id": f"{lang}{i}", "lang": lang, "text": "ಹ್ಞೂ" if i % 2 else "ಸರಿ", "file": f"{lang}{i}.wav"})
            _wav(tmp_path / f"{lang}{i}.wav", **wav)
    rows.append({"id": "kn-sir", "lang": "kn", "text": "ಸರಿ sir", "hon": "sir", "file": "kn0.wav"})
    if change:
        change(rows)
    import yaml
    (tmp_path / "clips.yaml").write_text(yaml.safe_dump({"clips": rows}, allow_unicode=True), encoding="utf-8")
    return tmp_path


def test_recorded_clips_are_loaded_from_a_folder(tmp_path):
    bank = ClipBank.load(_folder(tmp_path, seconds=0.25))
    assert not bank.placeholder and bank.summary() == {"placeholder": False, "kn": 7, "en": 6}
    clip = bank.pool("kn", "sir")[-1]
    assert clip.hon == "sir" and len(clip.frames) == 13 and max(np.abs(np.concatenate(clip.frames))) == pytest.approx(3000 / 32768, abs=0.01)
    assert all(c.hon is None for c in bank.pool("kn", "madam"))


@pytest.mark.parametrize("change", [
    lambda rows: rows.pop(0),                                   # five Kannada ones
    lambda rows: rows[0].update(id="kn1"),                      # an id twice
    lambda rows: rows[0].update(text="ಸರಿ sir"),                 # says an honorific without declaring it
    lambda rows: rows[0].update(text="ಸರಿ ಸರ್"),
    lambda rows: rows[0].update(hon="boss"),
    lambda rows: rows[0].update(lang="hi"),
    lambda rows: rows[0].update(text=" "),
    lambda rows: rows[0].update(file="missing.wav"),
    lambda rows: rows[0].pop("file"),
    lambda rows: rows[0].update(id="PLACEHOLDER-kn-1"),
])
def test_a_bad_clip_folder_is_refused_when_it_is_loaded(tmp_path, change):
    with pytest.raises((ValueError, FileNotFoundError)):
        ClipBank.load(_folder(tmp_path, change))


@pytest.mark.parametrize("wav", [{"rate": 16000}, {"channels": 2}, {"seconds": 0.1}, {"seconds": 0.5}])
def test_a_wrong_recording_is_refused(tmp_path, wav):
    with pytest.raises(ValueError):
        ClipBank.load(_folder(tmp_path, **wav))


def test_the_gateway_takes_its_clips_and_settings_from_the_settings_file(tmp_path):
    from fastapi.testclient import TestClient
    from runamarga_gateway.server import GatewayConfig, create_app
    off = {"stt": "scripted", "brain": "echo", "audiosocket_port": 0, "rtp_port": 0}
    repo = GatewayConfig.load(**off)
    assert (repo.ack_wait_ms, repo.ack_skip_prepared, repo.ack_clips, repo.brain_abort) == (150.0, False, None, "abort")
    with TestClient(create_app(repo)) as c:
        assert c.get("/health").json()["ack_clips"]["placeholder"] is True
    (tmp_path / "c").mkdir()
    f = tmp_path / "gateway.yaml"
    f.write_text(f"ack_clips: '{_folder(tmp_path / 'c').as_posix()}'\nack_wait_ms: 0\nack_skip_prepared: true\nbrain_abort: stop_it\n",
                 encoding="utf-8")
    cfg = GatewayConfig.load(f, **off)
    app = create_app(cfg)
    with TestClient(app) as c:
        assert c.get("/health").json()["ack_clips"] == {"placeholder": False, "kn": 7, "en": 6}
    call = app.state.gateway.new_call(__import__("runamarga_gateway.call", fromlist=["CallMeta"]).CallMeta("SYNTH-c"), None)
    assert (call.ack_wait_s, call.ack_skip_prepared, call.abort_message) == (0, True, "stop_it")
    assert call.clips.bank is app.state.gateway.clips
    with pytest.raises(FileNotFoundError):
        create_app(GatewayConfig(ack_clips=str(tmp_path / "none"), **off))
    for bad in ("ack_wait_ms: -1", "ack_wait_ms: fast", "ack_skip_prepared: 1", "ack_clips: 5", "brain_abort: true"):
        f.write_text(bad, encoding="utf-8")
        with pytest.raises(ValueError):
            GatewayConfig.load(f)


# ---------------------------------------------------------------------------------------------- clauses and `spoken`
def test_split_clauses_keeps_every_word():
    assert split_clauses("ಸರಿ sir, ಐದು lakh. ನಿಮ್ಮ salary ಎಷ್ಟು?") == ["ಸರಿ sir,", "ಐದು lakh.", "ನಿಮ್ಮ salary ಎಷ್ಟು?"]
    assert split_clauses("5,00,000 at 10.5 percent; ok") == ["5,00,000 at 10.5 percent;", "ok"]
    assert split_clauses("") == split_clauses(None) == split_clauses("  ") == []
    for t in ("a", " one,  two\nthree? ", "...", "ಹೌದು! ಸರಿ… then", "a , b"):
        assert " ".join(split_clauses(t)) == " ".join(t.split())


def test_heard_counts_whole_clauses_only():
    s = Speech("one, two, three")
    for c in ("one,", "two,", "three"):
        s.add(c, [0] * 10)
    assert [len(s.heard(n)) for n in (0, 9, 10, 19, 20, 29, 30, 99)] == [0, 0, 1, 1, 2, 2, 3, 3]


def test_the_brain_hears_what_was_played_of_every_committed_reply():
    async def go():
        brain = AckBrain(reply="One part, and two. Three?")
        call, stt, sink = await _session([cand(1), final(1), cand(2, "more"), final(2, "more")], brain)
        assert await _wait(lambda: brain.spoken() == [("start", "Hello, this is a test line.", True)])
        for u in (1, 2):
            await stt.step()
            await stt.step()
            assert await _wait(lambda: call.turns.get(u) and call.turns[u].spoken)
        assert await _wait(lambda: brain.spoken()[1:] == [(u, "One part, and two. Three?", True) for u in ("u1", "u2")])
        assert call.turns[1].spoken == "all" and call.timeline()["spoken"] == {"all": 3, "part": 0, "nothing": 0}
        await call.stop()
    asyncio.run(go())


def test_a_barge_in_reports_the_whole_clauses_heard_before_the_next_turn():
    async def go():
        brain = AckBrain(reply="One part, and two. Three is a longer part of this reply?")
        order = []
        handle = brain.handle
        brain.handle = lambda m: (order.append((m["type"], m.get("turn_id"))), handle(m))[1]
        call, stt, sink = await _session([cand(1), final(1), start(2), cand(2, "more"), final(2, "more")], brain,
                                         tick_s=0.005, ack_wait_s=5)
        await stt.step()
        await stt.step()
        assert await _wait(lambda: call.speaking and call.speaking[0].sent)
        p = call.speaking[0]
        n = [len(c.frames) for c in p.speech.clauses]
        assert len(n) == 3 and await _wait(lambda: p.sent >= n[0] + 2)
        for _ in range(3):
            await stt.step()
        assert await _wait(lambda: call.turns.get(2) and call.turns[2].reply_at)
        assert await _wait(lambda: call.turns[2].first_audio_at)
        heard = [m for m in brain.spoken() if m[0] == "u1"]
        assert heard in ([("u1", "One part,", False)], [("u1", "One part, and two.", False)])
        assert call.turns[1].spoken == "part" and p.speech.cancelled
        at = [k for k in order if k[0] in ("turn", "commit", "spoken")]
        assert at.index(("spoken", "u1")) < at.index(("turn", "u2"))
        await call.stop()
    asyncio.run(go())


def test_a_reply_cut_before_its_first_clause_is_over_was_not_heard():
    async def go():
        brain = AckBrain(reply="A long first clause that is cut")
        call, stt, sink = await _session([cand(1), final(1), start(2)], brain, tick_s=0.02, ack_wait_s=5, quiet=False)
        call.out.clear()
        assert await _wait(lambda: not call.playing)
        for _ in range(2):
            await stt.step()
        assert await _wait(lambda: call.turns.get(1) and call.turns[1].first_audio_at)
        await stt.step()
        assert await _wait(lambda: sink.clears == 1)
        assert await _wait(lambda: ("u1", "", False) in brain.spoken()) and call.turns[1].spoken == "nothing"
        await call.stop()
    asyncio.run(go())


def test_a_clip_is_not_a_reply():
    async def go():
        brain = AckBrain()
        call, stt, sink = await _session([cand(1), cancelled(1)], brain)
        await stt.step()
        assert await _wait(lambda: call.turns.get(1) and call.turns[1].ack_audio_at)
        await stt.step()
        assert await _wait(lambda: call.turns.get(1) and call.turns[1].cancelled == 1)
        await asyncio.sleep(0.05)
        assert [m[0] for m in brain.spoken()] == ["start"]
        await call.stop()
    asyncio.run(go())


@pytest.mark.parametrize("words", [True, False])
def test_a_reply_that_is_not_played_is_reported_before_the_callers_next_words(words):
    async def go():
        brain = AckBrain()
        brain.hold("commit", "hello")
        order = []
        handle = brain.handle
        brain.handle = lambda m: (order.append((m["type"], m.get("turn_id"))), handle(m))[1]
        more = [cand(2, "more"), final(2, "more")] if words else [{"type": "turn_discarded", "utterance": 2}]
        call, stt, sink = await _session([start(1), cand(1, "hello"), final(1, "hello"), start(2), *more], brain,
                                         ack_wait_s=5)
        for _ in range(3):
            await stt.step()
        assert await _wait(brain.started.is_set)
        await stt.step()
        assert await _wait(lambda: call.speech_seq == 2)
        brain.release()
        assert await _wait(lambda: call.held)
        for _ in more:
            await stt.step()
            assert await _wait(lambda: not words or ("turn", "u2") in order)
        if words:
            assert await _wait(lambda: call.turns.get(2) and call.turns[2].first_audio_at)
            assert ("u1", "", False) in brain.spoken() and call.turns[1].spoken == "nothing"
            assert order.index(("spoken", "u1")) < order.index(("turn", "u2"))
        else:                                                   # only noise: it is played after all
            assert await _wait(lambda: call.turns.get(1) and call.turns[1].spoken == "all")
            assert await _wait(lambda: [m for m in brain.spoken() if m[0] == "u1"] == [("u1", "You said: hello", True)])
        await call.stop()
    asyncio.run(go())


def test_the_caller_hanging_up_in_a_reply_reports_what_was_heard_before_the_end():
    async def go():
        brain = AckBrain(reply="One part, and a second part that is cut")
        order = []
        handle = brain.handle
        brain.handle = lambda m: (order.append((m["type"], m.get("turn_id"))), handle(m))[1]
        call, stt, sink = await _session([cand(1), final(1)], brain, tick_s=0.005, ack_wait_s=5)
        for _ in range(2):
            await stt.step()
        assert await _wait(lambda: call.speaking and call.speaking[0].sent > len(call.speaking[0].speech.clauses[0].frames))
        await call.stop()
        assert await _wait(lambda: ("end", None) in order)
        assert order[-2:] == [("spoken", "u1"), ("end", None)] and brain.spoken()[-1] == ("u1", "One part,", False)
    asyncio.run(go())


def test_an_agent_hang_up_reports_the_closing_as_heard_before_the_end():
    async def go():
        brain = RefusalBrain()
        order = []
        handle = brain.handle
        brain.handle = lambda m: (order.append((m["type"], m.get("turn_id"))), handle(m))[1]
        call, stt, sink = await _session([start(1), cand(1, "maybe not"), final(1, "maybe not")], brain,
                                         refusal_silence_s=0.1, ack_wait_s=5)
        for _ in range(3):
            await stt.step()
        assert await _wait(lambda: sink.hangups == 1) and await _wait(lambda: ("end", None) in order)
        assert order[-2:] == [("spoken", "s0"), ("end", None)]
        assert [m["complete"] for m in brain.side if m["type"] == "spoken"] == [True, True, True]
    asyncio.run(go())


class StreamTTS(MockTTS):
    """A streaming TTS under the test's control: speak() gives an open Speech."""

    def __init__(self):
        super().__init__(min_s=0.06, ms_per_char=1)
        self.made = []

    def speak(self, text):
        s = Speech(text)
        self.made.append(s)
        return s


def test_a_streaming_tts_plays_clause_by_clause_and_a_gap_is_not_the_end():
    async def go():
        tts, brain = StreamTTS(), AckBrain(reply="One part, and two.")
        call, stt, sink = await _session([cand(1), final(1)], brain, quiet=False, tts=tts, ack_wait_s=5)
        assert call.playing                                     # the greeting has no audio yet
        tts.made[0].add("Hello, this is a test line.", tts.synthesize("x"))
        tts.made[0].close()
        assert await _wait(lambda: not call.playing)
        await stt.step()
        await stt.step()
        assert await _wait(lambda: call.speaking)
        s = tts.made[1]
        assert call.turns[1].first_audio_at is None
        s.add("One part,", tts.synthesize("x"))
        assert await _wait(lambda: call.turns.get(1) and call.turns[1].first_audio_at and not call.out)
        await asyncio.sleep(0.03)
        assert call.playing and call.speaking                   # the TTS is behind: still the agent's turn
        s.add("and two.", tts.synthesize("x"))
        s.close()
        assert await _wait(lambda: not call.playing) and call.turns[1].spoken == "all"
        assert await _wait(lambda: brain.spoken()[-1] == ("u1", "One part, and two.", True))
        await call.stop()
    asyncio.run(go())


def test_a_barge_in_stops_a_streaming_tts():
    async def go():
        tts, brain = StreamTTS(), AckBrain(reply="One part, and two.")
        call, stt, sink = await _session([cand(1), final(1), start(2)], brain, quiet=False, tts=tts, ack_wait_s=5)
        tts.made[0].cancel()
        assert await _wait(lambda: not call.playing)
        await stt.step()
        await stt.step()
        assert await _wait(lambda: call.speaking)
        s = tts.made[1]
        s.add("One part,", tts.synthesize("x"))
        assert await _wait(lambda: call.turns.get(1) and call.turns[1].first_audio_at and not call.out)
        await stt.step()                                        # in the gap: the agent has the floor
        assert await _wait(lambda: sink.clears == 1) and s.cancelled and not call.playing
        s.add("and two.", tts.synthesize("x"))                  # too late: nothing is played
        assert not call.out and await _wait(lambda: brain.spoken()[-1] == ("u1", "One part,", False))
        await call.stop()
    asyncio.run(go())


def test_speech_of_a_cancelled_candidate_stops_its_tts():
    async def go():
        tts = StreamTTS()
        call, stt, sink = await _session([cand(1), cancelled(1)], AckBrain(), quiet=False, tts=tts, ack_wait_s=5)
        tts.made[0].cancel()
        await stt.step()
        assert await _wait(lambda: "u1" in call.spec)
        await stt.step()
        assert await _wait(lambda: tts.made[1].cancelled) and not call.spec
        await call.stop()
    asyncio.run(go())


def test_speak_with_a_tts_that_has_everything_at_once():
    s = speak(MockTTS(), "One part, and two.")
    assert s.closed and [c.text for c in s.clauses] == ["One part,", "and two."] and s.n_frames > 0
    assert not speak(MockTTS(), "").clauses


# ---------------------------------------------------------------------------------------------- abort hook
class AbortBrain(AckBrain):
    """Like the real one: the abort message may come from another thread and ends the turn that is being decided."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.aborts, self.stop = [], threading.Event()

    def handle(self, m):
        if m["type"] == "stop_it":
            self.aborts.append((m["turn_id"], m.get("attempt")))
            self.release()
            return [{"type": "ack", "turn_id": m["turn_id"], "aborted": True}]
        return super().handle(m)


def test_a_cancel_aborts_the_running_turn_so_the_next_candidate_need_not_wait():
    async def go():
        brain = AbortBrain()
        brain.hold("turn", "one")
        call, stt, sink = await _session([cand(1, "one"), cancelled(1), cand(1, "one two"), final(1, "one two")], brain,
                                         abort_message="stop_it")
        await stt.step()
        assert await _wait(brain.started.is_set)
        t0 = time.perf_counter()
        for _ in range(3):
            await stt.step()
        assert await _wait(lambda: call.turns.get(1) and call.turns[1].first_audio_at) and time.perf_counter() - t0 < 2     # held: 5 s
        assert brain.aborts == [("u1", 1)] and call.aborts == 1 and call.timeline()["aborts"] == 1
        assert brain.kinds() == ["turn", "cancel", "turn", "commit"]
        assert call.turns[1].reply == "You said: one two" and call.spec_stats["ignored"] == 1
        await call.stop()
    asyncio.run(go())


def test_the_attempt_is_counted_and_sent_with_the_turn_only_for_a_brain_with_abort():
    async def go():
        for name, want in (("stop_it", [1, 2]), (None, [None, None])):
            brain, got = AbortBrain(), []
            handle = brain.handle
            brain.handle = lambda m: (got.append(m.get("attempt")) if m["type"] == "turn" else None, handle(m))[1]
            call, stt, sink = await _session([cand(1), cancelled(1), cand(1, "x y")], brain, abort_message=name)
            await stt.step()
            assert await _wait(lambda: "u1" in call.spec)
            await stt.step()
            await stt.step()
            assert await _wait(lambda: len(got) == 2) and got == want
            assert not brain.aborts                             # nothing was running: nothing to abort
            await call.stop()
    asyncio.run(go())


def test_no_abort_without_the_name_of_the_message():
    async def go():
        brain = AbortBrain()
        brain.hold("turn", "one")
        call, stt, sink = await _session([cand(1, "one"), cancelled(1)], brain)
        await stt.step()
        assert await _wait(brain.started.is_set)
        await stt.step()
        assert await _wait(lambda: call.turns.get(1) and call.turns[1].cancelled == 1)
        await asyncio.sleep(0.05)
        assert not brain.aborts and call.aborts == 0
        brain.release()
        await call.stop()
    asyncio.run(go())


def test_a_commit_is_never_aborted_by_a_barge_in():
    async def go():
        brain = AbortBrain()
        brain.hold("commit", "hello")
        call, stt, sink = await _session([start(1), cand(1, "hello"), final(1, "hello"), start(2)], brain,
                                         abort_message="stop_it")
        for _ in range(3):
            await stt.step()
        assert await _wait(brain.started.is_set)
        await stt.step()
        assert await _wait(lambda: call.speech_seq == 2)
        await asyncio.sleep(0.05)
        assert not brain.aborts
        brain.release()
        await call.stop()
    asyncio.run(go())


def test_a_hang_up_aborts_what_still_runs():
    async def go():
        brain = AbortBrain()
        brain.hold("turn", "one")
        call, stt, sink = await _session([cand(1, "one")], brain, abort_message="stop_it")
        await stt.step()
        assert await _wait(brain.started.is_set)
        await call.stop()
        assert await _wait(lambda: brain.aborts == [("u1", 1)])
    asyncio.run(go())


def test_a_failing_abort_changes_nothing():
    async def go():
        brain = AbortBrain()
        handle = brain.handle

        def h(m):
            if m["type"] == "stop_it":
                raise RuntimeError("secret words")
            return handle(m)
        brain.handle = h
        brain.hold("turn", "one")
        call, stt, sink = await _session([cand(1, "one"), cancelled(1), cand(1, "one two"), final(1, "one two")], brain,
                                         abort_message="stop_it")
        await stt.step()
        assert await _wait(brain.started.is_set)
        for _ in range(3):
            await stt.step()
        assert await _wait(lambda: any(e["kind"] == "error" for e in call.log))
        brain.release()
        assert await _wait(lambda: call.turns.get(1) and call.turns[1].first_audio_at)
        assert [e["data"] for e in call.log if e["kind"] == "error"] == [{"in": "abort", "error": "RuntimeError"}]
        await call.stop()
    asyncio.run(go())


def test_speech_while_the_empty_turn_is_decided_aborts_it():
    async def go():
        class B(RefusalBrain):
            aborts = []

            def handle(self, m):
                if m["type"] == "stop_it":
                    self.aborts.append(m["turn_id"])
                    self.release()
                    return []
                return super().handle(m)
        brain = B()
        call, stt, sink = await _session([start(1), cand(1, "maybe not"), final(1, "maybe not"), start(2)], brain,
                                         refusal_silence_s=0.1, abort_message="stop_it", ack_wait_s=5)
        for _ in range(3):
            await stt.step()
        assert await _wait(lambda: call.turns.get(1) and call.turns[1].first_audio_at)
        brain.hold("turn", "")
        assert await _wait(brain.started.is_set)
        await stt.step()
        assert await _wait(lambda: brain.aborts == ["s0"]) and sink.hangups == 0
        await call.stop()
    asyncio.run(go())


# ---------------------------------------------------------------------------------------------- timings
def test_the_timeline_has_the_times_of_every_step():
    async def go():
        brain = AckBrain()
        brain.hold("turn", "loan beku")
        call, stt, sink = await _session([start(1), cand(1), {"type": "end_of_turn", "utterance": 1}, final(1),
                                          start(2), cand(2, "no"), final(2, "no")], brain, ack_wait_s=0.06)
        await stt.step()
        await stt.step()
        assert await _wait(lambda: call.turns.get(1) and call.turns[1].ack_audio_at)
        brain.release()
        assert await _wait(lambda: call.turns[1].speculative_reply_at)
        for _ in range(2):
            await stt.step()
        assert await _wait(lambda: call.turns[1].spoken and "spoken" in call.brain_ms)
        tl = call.timeline()
        t = tl["turns"][0]
        steps = ["candidate_at", "ack_ok_at", "ack_audio_at", "speculative_reply_at", "final_at", "commit_at", "reply_at",
                 "first_audio_at"]
        at = [t[k] for k in steps]
        assert None not in at and at == sorted(at)
        assert t["ack_ok"] is True and t["clip"].startswith("PLACEHOLDER-") and t["clip_text"] and t["ack_skipped"] is None
        assert t["turn_ms"] >= 20 > t["ack_check_ms"] >= 0 and t["commit_ms"] >= 0 and t["turn_wait_ms"] >= 0
        assert set(tl["brain_ms"]) >= {"start", "turn", "ack_check", "commit", "spoken"}
        assert tl["brain_ms"]["turn"]["n"] == 1 and tl["brain_ms"]["turn"]["max"] >= tl["brain_ms"]["turn"]["p50"] >= 20
        assert tl["clips"]["placeholder"] is True
        import json
        json.dumps(tl)                                          # /v1/calls/{id}/timeline sends it
        await call.stop()
    asyncio.run(go())


def test_the_waiting_behind_an_earlier_call_is_measured_apart_from_the_brains_own_time():
    async def go():
        brain = StepBrain()
        brain.hold("turn", "one")
        call, stt, sink = await _session([cand(1, "one"), cancelled(1), cand(1, "one two")], brain)
        await stt.step()
        assert await _wait(brain.started.is_set)
        await stt.step()
        await stt.step()
        await asyncio.sleep(0.1)
        brain.release()
        assert await _wait(lambda: "u1" in call.spec)
        assert call.turns[1].turn_wait_ms >= 80 > call.turns[1].turn_ms
        await call.stop()
    asyncio.run(go())


def test_an_old_brain_that_answers_spoken_with_an_error_does_not_matter():
    async def go():
        class Old(EchoBrain):
            def handle(self, m):
                return [{"type": "error", "message": "?"}] if m["type"] in ("spoken", "ack_check") else super().handle(m)
        call, stt, sink = await _session([cand(1), final(1)], Old())
        await stt.step()
        await stt.step()
        assert await _wait(lambda: call.turns.get(1) and call.turns[1].spoken == "all")
        await call.stop()
    asyncio.run(go())


# ---------------------------------------------------------------------------------------------- scripts that use the gateway
@pytest.mark.parametrize("script", ["scripts/run/fake_call.py", "scripts/run/serve_gateway.py"])
def test_what_a_script_imports_from_the_gateway_exists(script):
    """Also the imports inside functions (2026-11-24: fake_call.py imported a removed name, found only when it was run)."""
    import ast
    import importlib
    from pathlib import Path
    tree = ast.parse((Path(__file__).resolve().parents[2] / script).read_text(encoding="utf-8"))
    names = [(n.module, a.name) for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)
             and (n.module or "").startswith("runamarga_gateway") for a in n.names]
    assert names
    for module, name in names:
        assert hasattr(importlib.import_module(module), name), f"{script}: {module}.{name}"
