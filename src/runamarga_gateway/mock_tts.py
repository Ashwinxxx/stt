"""MOCK TTS: a speech-like tone whose length follows the text (about 55 ms per character), 8 kHz, in 20 ms frames.
Stands in for the real TTS so the call path (codec, timing, barge-in, echo reference) can be tested end to end."""
from __future__ import annotations

import numpy as np

from runamarga_gateway.codecs import FRAME, RATE


class MockTTS:
    langs = ("kn", "en")          # its voices (a real TTS: the same attribute)

    def __init__(self, ms_per_char: float = 55.0, min_s: float = 0.4, max_s: float = 12.0, level: float = 0.12):
        self.ms_per_char, self.min_s, self.max_s, self.level = ms_per_char, min_s, max_s, level

    def synthesize(self, text: str, lang: str | None = None) -> list[np.ndarray]:
        """One clause (speech.speak); its length comes from the text."""
        dur = min(self.max_s, max(self.min_s, len(text) * self.ms_per_char / 1000.0))
        n = int(dur * RATE) // FRAME * FRAME
        t = np.arange(n) / RATE
        voice = np.sin(2 * np.pi * 180 * t) + 0.5 * np.sin(2 * np.pi * 360 * t) + 0.25 * np.sin(2 * np.pi * 540 * t)
        syllables = 0.5 * (1 - np.cos(2 * np.pi * 4.0 * t))          # four "syllables" a second
        x = (self.level / 1.75 * voice * syllables).astype(np.float32)
        return [x[i:i + FRAME] for i in range(0, n, FRAME)]
