"""Acknowledgement clips ("ಹ್ಞೂ", "ಸರಿ", "Okay"): short recordings in the agent's own voice, played while the reply is being
prepared. No TTS at call time.

Real clips: a folder (configs/gateway.yaml `ack_clips`) with `clips.yaml` and the WAV files it names (8 kHz, mono, 16-bit
PCM, 0.2-0.4 s):

    clips:
      - {id: kn1, lang: kn, text: "ಹ್ಞೂ", file: kn1.wav}
      - {id: kn2, lang: kn, text: "ಸರಿ", file: kn2.wav}
      - {id: kn7, lang: kn, text: "ಸರಿ sir", hon: sir, file: kn7.wav}

At least MIN_PER_LANG clips without an honorific per language; `hon` (sir / madam) clips are optional. A text that says an
honorific must declare it. A folder that breaks a rule is refused when it is loaded, never in a call. Recordings are audio:
keep the folder out of git (data/ is ignored).

Without a folder: PLACEHOLDER clips (tones, no voice), marked as such in every clip id, in /health and in the timeline.
"""
from __future__ import annotations

import re
import wave
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from runamarga_gateway.codecs import FRAME, RATE

LANGS = ("kn", "en")
HONORIFICS = ("sir", "madam")
MIN_PER_LANG = 6
MIN_S, MAX_S = 0.2, 0.4
PLACEHOLDER = "PLACEHOLDER"
_SAYS_HON = re.compile(r"(?i)\b(sir|madam|ma'?am)\b|ಸರ್|ಸಾರ್|ಮೇಡಂ|ಮೇಡಮ್|ಮ್ಯಾಡಂ|ಮ್ಯಾಡಮ್")


@dataclass(frozen=True)
class Clip:
    id: str
    lang: str
    text: str
    hon: str | None
    frames: tuple
    placeholder: bool = False

    @property
    def word(self) -> str:
        return self.text.removesuffix(f" {self.hon}") if self.hon else self.text


class ClipBank:
    """The clips of one gateway (shared by its calls; nothing in it changes)."""

    def __init__(self, clips: list[Clip]):
        self.clips = list(clips)
        self._check()

    def _check(self) -> None:
        ids = [c.id for c in self.clips]
        if len(set(ids)) != len(ids):
            raise ValueError("ack clips: an id is used twice")
        for c in self.clips:
            if c.lang not in LANGS:
                raise ValueError(f"ack clip {c.id}: lang must be one of {LANGS}")
            if c.hon not in (None, *HONORIFICS):
                raise ValueError(f"ack clip {c.id}: hon must be sir, madam or left out")
            if not c.text.strip():
                raise ValueError(f"ack clip {c.id}: no text")
            if _SAYS_HON.search(c.text) and c.hon is None:
                raise ValueError(f"ack clip {c.id}: its text says an honorific, so it needs `hon`")
            if not MIN_S - 1e-6 <= len(c.frames) * FRAME / RATE <= MAX_S + 1e-6:
                raise ValueError(f"ack clip {c.id}: must be {MIN_S}-{MAX_S} s long")
        for lang in LANGS:
            n = sum(c.lang == lang and c.hon is None for c in self.clips)
            if n < MIN_PER_LANG:
                raise ValueError(f"ack clips: {n} neutral clips for {lang}, at least {MIN_PER_LANG} needed")

    @property
    def placeholder(self) -> bool:
        return any(c.placeholder for c in self.clips)

    def summary(self) -> dict:
        return {"placeholder": self.placeholder, **{lang: sum(c.lang == lang for c in self.clips) for lang in LANGS}}

    def pool(self, lang: str, hon: str | None) -> list[Clip]:
        """What may be played: the language's neutral clips, and those that say exactly `hon`. A word that exists with the
        caller's honorific is not also said without it."""
        mine = [c for c in self.clips if c.lang == lang and (c.hon is None or (hon is not None and c.hon == hon))]
        with_hon = {c.word for c in mine if c.hon}
        return [c for c in mine if c.hon or c.word not in with_hon]

    @classmethod
    def load(cls, folder: str | Path | None) -> "ClipBank":
        return cls.placeholders() if folder is None else cls(_read(Path(folder)))

    @classmethod
    def placeholders(cls) -> "ClipBank":
        out = []
        for lang, words in (("kn", ("ಹ್ಞೂ", "ಸರಿ")), ("en", ("ಹ್ಞೂ", "Okay"))):
            rows = [(words[i % 2], None) for i in range(MIN_PER_LANG)]
            rows += [(f"{words[1]} {h}", h) for h in HONORIFICS for _ in range(3)]
            for i, (text, hon) in enumerate(rows):
                out.append(Clip(f"{PLACEHOLDER}-{lang}-{i + 1}", lang, text, hon, _tone(440 + 40 * i), True))
        return cls(out)


class Rotation:
    """One call's clips: the least recently played one that may be said, never the same clip or the same word twice in a
    row (another take of the word only when nothing else is there)."""

    def __init__(self, bank: ClipBank):
        self.bank, self.used, self.last, self.n = bank, {}, None, 0

    def next(self, lang: str, hon: str | None) -> Clip:
        pool = self.bank.pool(lang if lang in LANGS else "kn", hon if hon in HONORIFICS else None)
        if self.last is not None:
            pool = [c for c in pool if c.word != self.last.word] or [c for c in pool if c.id != self.last.id]
        clip = min(pool, key=lambda c: self.used.get(c.id, 0))     # ties: the folder's order
        self.n += 1
        self.used[clip.id], self.last = self.n, clip
        return clip


def _tone(hz: float, seconds: float = 0.3, level: float = 0.06) -> tuple:
    """A plain beep: nobody takes it for a recording."""
    n = int(seconds * RATE) // FRAME * FRAME
    x = level * np.sin(2 * np.pi * hz * np.arange(n) / RATE) * np.hanning(n)
    return _frames(x.astype(np.float32))


def _frames(x: np.ndarray) -> tuple:
    x = np.concatenate([x, np.zeros(-len(x) % FRAME, np.float32)])
    out = tuple(x[i:i + FRAME] for i in range(0, len(x), FRAME))
    for f in out:
        f.setflags(write=False)
    return out


def _read(folder: Path) -> list[Clip]:
    import yaml
    doc = yaml.safe_load((folder / "clips.yaml").read_text(encoding="utf-8")) or {}
    out = []
    for r in doc.get("clips") or []:
        missing = [k for k in ("id", "lang", "text", "file") if not isinstance(r.get(k), str)]
        if missing:
            raise ValueError(f"ack clip {r.get('id')}: {', '.join(missing)} missing")
        if r["id"].startswith(PLACEHOLDER):
            raise ValueError(f"ack clip {r['id']}: {PLACEHOLDER} is only for the built-in tones")
        out.append(Clip(r["id"], r["lang"], r["text"], r.get("hon"), _wav(r["id"], folder / r["file"])))
    return out


def _wav(cid: str, path: Path) -> tuple:
    with wave.open(str(path), "rb") as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (RATE, 1, 2):
            raise ValueError(f"ack clip {cid}: must be {RATE} Hz, mono, 16-bit PCM")
        n = w.getnframes()
        if not MIN_S <= n / RATE <= MAX_S:
            raise ValueError(f"ack clip {cid}: must be {MIN_S}-{MAX_S} s long, is {n / RATE:.2f} s")
        x = np.frombuffer(w.readframes(n), "<i2").astype(np.float32) / 32768.0
    return _frames(x)
