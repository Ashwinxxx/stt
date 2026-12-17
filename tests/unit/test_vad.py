import numpy as np

from kanglish_stt.vad import SR, split


def tone(seconds, amp=0.3, f=220.0):
    t = np.arange(int(SR * seconds)) / SR
    return (amp * np.sin(2 * np.pi * f * t)).astype(np.float32)


def quiet(seconds, amp=0.001, seed=0):
    return (amp * np.random.default_rng(seed).standard_normal(int(SR * seconds))).astype(np.float32)


def test_three_utterances_separated_by_pauses():
    x = np.concatenate([quiet(0.5), tone(2.0), quiet(1.0, seed=1), tone(1.5), quiet(0.8, seed=2), tone(3.0), quiet(0.5, seed=3)])
    segs = split(x)
    assert len(segs) == 3
    starts = [a / SR for a, _ in segs]
    assert abs(starts[0] - 0.3) < 0.1 and abs(starts[1] - 3.3) < 0.1  # 0.2 s padding before each onset


def test_short_pause_does_not_split():
    x = np.concatenate([quiet(0.5), tone(1.0), quiet(0.2, seed=1), tone(1.0), quiet(0.5, seed=2)])
    assert len(split(x)) == 1


def test_long_speech_is_capped():
    x = np.concatenate([quiet(0.3)] + [np.concatenate([tone(4.0), quiet(0.15, seed=i)]) for i in range(10)])
    segs = split(x, max_seconds=20.0)
    assert len(segs) >= 2 and all((b - a) / SR <= 20.0 + 1e-6 for a, b in segs)
    assert segs[0][0] < segs[-1][1] and sum(b - a for a, b in segs) >= int(0.95 * 40 * SR)


def test_silence_gives_nothing_and_steady_signal_one_segment():
    assert split(np.zeros(SR, dtype=np.float32)) == []
    assert split(tone(2.0)) == [(0, 2 * SR)]
