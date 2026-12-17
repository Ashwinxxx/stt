"""Preprocessing must stay well under 50 ms per request (the voice tool once showed 7691 ms on a 33 s clip: PyAV's
first import, ~1-8 s on Windows, was counted inside "prep"; it now happens at start-up via audio.warm_up())."""
import sys
import time

import numpy as np

from kanglish_stt.audio import load_mono, save_wav16, to_clean16k, to_tel8k_16k, warm_up

LIMIT_MS = 50.0


def best_ms(fn, n=3):
    best = float("inf")
    for _ in range(n):
        t0 = time.perf_counter()
        fn()
        best = min(best, time.perf_counter() - t0)
    return 1000 * best


def test_warm_up_loads_the_decoder():
    warm_up()
    assert "av" in sys.modules


def test_resample_33s_under_limit():
    x = (0.1 * np.random.default_rng(0).standard_normal(33 * 48000)).astype(np.float32)
    warm_up()
    assert best_ms(lambda: to_clean16k(x, 48000)) < LIMIT_MS
    assert best_ms(lambda: to_tel8k_16k(x, 48000)) < LIMIT_MS


def test_wav_read_plus_resample_33s_under_limit(tmp_path):
    x = (0.1 * np.random.default_rng(1).standard_normal(33 * 48000)).astype(np.float32)
    p = tmp_path / "long.wav"
    save_wav16(p, x, 48000)
    warm_up()

    def prep():
        s, sr = load_mono(p)
        to_clean16k(s, sr)
    assert best_ms(prep) < LIMIT_MS
