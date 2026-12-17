"""The barge-in gate of the STT front end (frontend.barge_gate, aec_when_measured; docs/ECHO_OPTIONS.md). Synthetic audio, the
fake recogniser: no GPU, no AEC worker (a stand-in)."""
import importlib.util
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from kanglish_stt.service import frontend as F
from kanglish_stt.service.frontend import BargeGate, EchoFront, FrontendConfig
from kanglish_stt.service.pipeline import Postprocessor, ServiceConfig, StreamSession
from kanglish_stt.service.recognizers import FakeRecognizer

ROOT = Path(__file__).resolve().parents[2]
SR, N = 8000, 160
ON = FrontendConfig(barge_gate=True)


def voice(seconds, level=0.2, seed=0):
    """Speech-like: noise with a 4 Hz envelope."""
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    return (level * rng.standard_normal(n) * 0.5 * (1 - np.cos(2 * np.pi * 4 * np.arange(n) / SR))).astype(np.float32)


def line(n, seed=9, level=0.0008):
    return (level * np.random.default_rng(seed).standard_normal(n)).astype(np.float32)


def call(echo_db=-18, delay_ms=200, caller_at=None, caller_level=0.2, play_s=6.0, total_s=8.0, seed=1):
    """(mic, ref): the agent plays from 0.5 s; the caller speaks 1.5 s from caller_at on (None: never)."""
    n = int(total_s * SR) // N * N
    ref, mic = np.zeros(n, np.float32), line(n)
    p = voice(play_s, 0.2, seed)
    a = SR // 2
    ref[a:a + len(p)] = p
    d = int(delay_ms * SR / 1000)
    e = ref * 10 ** (echo_db / 20)
    mic[d:] += e[:n - d]
    if caller_at is not None:
        c = voice(1.5, caller_level, seed + 1)
        i = int(caller_at * SR)
        mic[i:i + len(c)] += c
    return mic, ref


def session(fe=ON, **kw):
    cfg = ServiceConfig(turn_mode="candidate", frontend=fe, **kw)
    return StreamSession(cfg, FakeRecognizer(), Postprocessor(False, True), SR)


def run(s, mic, ref, chunk=N):
    out = []
    for i in range(0, len(mic), chunk):
        for e in s.feed(mic[i:i + chunk], None if ref is None else ref[i:i + chunk]):
            out.append({**e, "t": (i + chunk) / SR})
    return out + [{**e, "t": len(mic) / SR} for e in s.close()]


def starts(ev):
    return [e["t"] for e in ev if e["type"] == "speech_start"]


# ------------------------------------------------------------------------------------------------ off by default
def test_off_by_default_everywhere():
    for fe in (FrontendConfig(), ServiceConfig().frontend, ServiceConfig.load(ROOT / "configs/service.yaml").frontend):
        assert fe.barge_gate is False and fe.aec_when_measured is False
    s = session(FrontendConfig())
    assert s.front is None and s.ep.gate is None


def test_off_changes_nothing_in_the_events():
    mic, ref = call(caller_at=4)
    ev = run(session(FrontendConfig()), mic, ref)
    assert ev and not any("echo" in e for e in ev)


# ------------------------------------------------------------------------------------------------ what it does
@pytest.mark.parametrize("echo_db", [-18, -25, -35])
@pytest.mark.parametrize("delay_ms", [0, 40, 200, 500])
def test_the_agents_own_echo_opens_no_turn(echo_db, delay_ms):
    mic, ref = call(echo_db, delay_ms)
    assert starts(run(session(), mic, ref)) == []
    if echo_db == -18:
        assert starts(run(session(FrontendConfig()), mic, ref))      # without the gate it does


@pytest.mark.parametrize("echo_db", [-120, -48, -30, -18])
def test_the_caller_is_heard_over_the_agent_once_the_echo_is_known(echo_db):
    mic, ref = call(echo_db, 200, caller_at=4.0)
    got = starts(run(session(), mic, ref))
    assert len(got) == 1 and 4.0 <= got[0] <= 4.45


def test_a_soft_caller_is_heard_on_a_line_without_echo():
    mic, ref = call(-120, 200, caller_at=4.0, caller_level=0.02)     # 20 dB under the agent
    assert len(starts(run(session(), mic, ref))) == 1


def test_careful_in_the_first_seconds_of_playback_and_free_before_and_after_it():
    mic, ref = call(-120, 200, caller_at=1.0, caller_level=0.02)     # soft, 0.5 s into the first playback: not yet
    assert starts(run(session(), mic, ref)) == []
    mic, ref = call(-120, 200, caller_at=1.0, caller_level=0.6)      # as loud as that: yes
    assert len(starts(run(session(), mic, ref))) == 1
    mic, ref = call(-18, 200, play_s=2.0, caller_at=5.0, caller_level=0.02)    # the agent is silent: everything counts
    assert len(starts(run(session(), mic, ref))) == 1


def test_without_the_playback_reference_the_gate_does_nothing():
    mic, _ = call(-120, caller_at=4.0)
    assert starts(run(session(), mic, None)) == starts(run(session(FrontendConfig()), mic, None)) != []


def test_chunks_of_any_length_give_the_same_turns():
    mic, ref = call(-18, 200, caller_at=4.0)
    want = [(e["type"], e["utterance"], e.get("start")) for e in run(session(), mic, ref) if e["type"] in ("speech_start", "final")]
    assert len(want) == 2
    for chunk in (37, 80, 240, 400, 1600):
        got = [(e["type"], e["utterance"], e.get("start")) for e in run(session(), mic, ref, chunk)
               if e["type"] in ("speech_start", "final")]
        assert [g[:2] for g in got] == [w[:2] for w in want]
        assert all(abs(g[2] - w[2]) <= 0.02 for g, w in zip(got, want))


def test_the_last_samples_of_a_stream_reach_the_recogniser():
    """A stream that ends between two 20 ms blocks."""
    heard = []

    class Rec(FakeRecognizer):
        def transcribe(self, a):
            heard.append(len(a))
            return super().transcribe(a)
    for extra, want in ((0, 0), (150, 150)):
        heard.clear()
        s = StreamSession(ServiceConfig(turn_mode="silence", frontend=ON), Rec(), Postprocessor(False, True), SR)
        x = np.concatenate([line(1600), voice(1.0, 0.3, 5), 0.3 * np.ones(extra, np.float32)])[:9600 + extra]
        s.feed(x, np.zeros(len(x), np.float32))
        assert len(s.front.mic) == want
        s.close()
        assert len(s.front.mic) == 0 and heard
    assert heard[-1] >= 2 * (9600 - 1600)


def test_no_sample_is_lost_or_added():
    mic, ref = call(-18, 200)
    f = EchoFront(ON, SR)
    out = []
    for i in range(0, len(mic), 123):
        out += [b for b, _ in f.process(mic[i:i + 123], ref[i:i + 123])]
    out += [b for b, _ in f.flush()]
    assert np.array_equal(np.concatenate(out), mic[:sum(len(b) for b in out)]) and sum(len(b) for b in out) == len(mic)
    f.process(mic[:50], ref[:50])
    assert [len(b) for b, _ in f.flush()] == [50] and f.flush() == []


def test_the_measured_echo_is_in_the_finals():
    for echo_db, lo, hi in ((-18, -30, -15), (-120, -61, -55)):
        mic, ref = call(echo_db, 200, caller_at=4.0)
        e = next(e for e in run(session(), mic, ref) if e["type"] == "final")["echo"]
        assert lo <= e["echo_db"] <= hi and e["aec"] is False
    mic, ref = call(-18, 200, caller_at=1.0, caller_level=0.6, play_s=2.0)
    e = next(e for e in run(session(), mic, ref) if e["type"] == "final")["echo"]
    assert e["echo_db"] is None                                      # not enough playback yet


def test_the_margin_and_the_window_come_from_the_settings():
    mic, ref = call(-18, 200, caller_at=4.0, caller_level=0.06)
    assert len(starts(run(session(replace(ON, barge_margin_db=3)), mic, ref))) == 1
    assert starts(run(session(replace(ON, barge_margin_db=30)), mic, ref)) == []
    mic, ref = call(-8, 900)
    assert starts(run(session(replace(ON, barge_window_ms=1400)), mic, ref)) == []
    assert BargeGate(replace(ON, barge_learn_s=0.5)).learn == 25


def test_other_sample_rates():
    s = StreamSession(ServiceConfig(turn_mode="candidate", frontend=ON), FakeRecognizer(), Postprocessor(False, True), 16000)
    s.feed(np.zeros(320, np.float32), np.zeros(320, np.float32))
    assert s.front.block == 320
    s.close()


# ------------------------------------------------------------------------------------------------ AEC when measured
class FakeAEC:
    """Takes the (known, 200 ms) echo out of the mic; counts its calls."""
    made = []

    def __init__(self, sr):
        self.line, self.calls, self.closed = np.zeros(1600, np.float32), 0, False
        FakeAEC.made.append(self)

    def process(self, mic, ref):
        self.calls += 1
        both = np.concatenate([self.line, ref])
        late, self.line = both[:len(ref)], both[len(ref):]
        return (mic - late * 10 ** (-12 / 20)).astype(np.float32), ref

    def close(self):
        self.closed = True


AUTO = replace(ON, aec_when_measured=True)


def test_the_canceller_is_used_only_where_echo_is_measured(monkeypatch):
    monkeypatch.setattr(F, "StreamAEC", FakeAEC)
    for echo_db, on in ((-12, True), (-120, False), (-48, False)):
        FakeAEC.made.clear()
        mic, ref = call(echo_db, 200, caller_at=5.0)
        s = session(AUTO)
        got = []
        for i in range(0, len(mic), N):
            s.feed(mic[i:i + N], ref[i:i + N])
            got.append(s.front.aec_on)
        assert got[-1] is on and got[:60] == [False] * 60             # never before it is measured
        s.close()
        assert FakeAEC.made[0].calls == len(mic) // N and FakeAEC.made[0].closed   # always fed: converged when needed


def test_the_cleaned_line_is_what_the_recogniser_gets(monkeypatch):
    monkeypatch.setattr(F, "StreamAEC", FakeAEC)
    f = EchoFront(AUTO, SR)
    mic, ref = call(-12, 200)
    late = []
    for i in range(0, len(mic), N):
        for b, _ in f.process(mic[i:i + N], ref[i:i + N]):
            if f.aec_on:
                late.append((np.abs(b).max(), np.abs(mic[i:i + N]).max()))
    assert len(late) > 50 and np.mean([a for a, _ in late]) < 0.2 * np.mean([b for _, b in late])
    f.close()


def test_with_the_canceller_the_caller_is_heard_over_loud_echo(monkeypatch):
    monkeypatch.setattr(F, "StreamAEC", FakeAEC)
    mic, ref = call(-12, 200, caller_at=5.0, caller_level=0.06)
    assert starts(run(session(), mic, ref)) == []                     # the gate alone: too soft against the echo
    got = starts(run(session(AUTO), mic, ref))
    assert len(got) == 1 and 5.0 <= got[0] <= 5.5


def test_a_missing_canceller_leaves_the_gate(monkeypatch):
    class Broken:
        def __init__(self, sr):
            pass

        def process(self, mic, ref):
            raise RuntimeError("no .venv-ns here")

        def close(self):
            raise AssertionError("never opened")
    monkeypatch.setattr(F, "StreamAEC", Broken)
    mic, ref = call(-18, 200, caller_at=4.0)
    ev = run(session(AUTO), mic, ref)
    assert len(starts(ev)) == 1
    assert next(e for e in ev if e["type"] == "final")["echo"]["aec_error"] == "RuntimeError"


def test_wrong_combinations_are_refused():
    for fe in (FrontendConfig(aec_when_measured=True), replace(ON, echo="gate"), replace(ON, echo="aec")):
        with pytest.raises(ValueError):
            session(fe)
    with pytest.raises(ValueError):
        StreamSession(ServiceConfig(frontend=AUTO), FakeRecognizer(), Postprocessor(False, True), 16000)


def test_each_session_learns_for_itself():
    a, b = session(), session()
    mic, ref = call(-18, 200)
    run(a, mic, ref)
    assert a.front.gate.learned and not b.front.gate.learned


# ------------------------------------------------------------------------------------------------ the same as studied
def test_the_gate_is_the_one_of_the_study():
    spec = importlib.util.spec_from_file_location("echo_options", ROOT / "scripts/bench/echo_options.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    for echo_db in (-120, -30, -18, -8):
        for at in (None, 1.0, 4.0):
            mic, ref = call(echo_db, 200, caller_at=at)
            old, new = m.Barge(6, 1000), BargeGate(ON)
            for i in range(0, len(mic), N):
                assert old(mic[i:i + N], ref[i:i + N]) == new.step(mic[i:i + N], ref[i:i + N])
            assert old.echo_db() == pytest.approx(new.echo_db())
