"""A reply as the gateway plays it: clause by clause, so that it knows which words the caller has heard.

`Speech` is the interface to a TTS: a list of clauses, each with its 20 ms frames. A TTS that has everything at once (the
mock) returns a closed one; a streaming TTS returns an open one, adds each clause when its audio is there (`add`) and
closes it (`close`); it may play before it is complete. `cancelled` tells the TTS to stop: nobody will hear the rest.
Call add / close on the gateway's event loop (from another thread: loop.call_soon_threadsafe).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

# a clause ends at punctuation followed by a space (so "5,00,000" and "3.5" stay whole), or at a line break
_CLAUSE = re.compile(r"(?<=[.,;:?!।॥…])\s+|\s*\n+\s*")


def split_clauses(text: str) -> list[str]:
    """The words are never changed: " ".join(split_clauses(t)) is t with single spaces."""
    return [c for c in (" ".join(p.split()) for p in _CLAUSE.split(text or "")) if c]


@dataclass
class Clause:
    text: str
    frames: list


class Speech:
    def __init__(self, text: str):
        self.text = text                           # the whole reply, as the brain said it
        self.clauses: list[Clause] = []
        self.closed = False
        self.cancelled = False
        self.on_change = None                      # set while it is being played

    def add(self, text: str, frames) -> None:
        if self.closed or self.cancelled:
            return
        self.clauses.append(Clause(text, list(frames)))
        self._changed()

    def close(self) -> None:
        if not self.closed:
            self.closed = True
            self._changed()

    def cancel(self) -> None:
        self.cancelled = self.closed = True
        self.on_change = None

    def _changed(self) -> None:
        if self.on_change is not None:
            self.on_change()

    @property
    def n_frames(self) -> int:
        return sum(len(c.frames) for c in self.clauses)

    def heard(self, n_frames: int) -> list[str]:
        """The whole clauses inside the first n_frames. A clause that was cut counts as not heard."""
        out, end = [], 0
        for c in self.clauses:
            end += len(c.frames)
            if not c.frames or end > n_frames:
                break
            out.append(c.text)
        return out

    def __bool__(self) -> bool:
        return bool(self.clauses) or not self.closed


def speak(tts, text: str, lang: str | None = None) -> Speech:
    """tts.speak(text) if the TTS has it (streaming), else one synthesize() per clause. lang: only for a reply in another
    language than the call's (reply_end `lang`); the TTS names its voices in `langs`."""
    kw = {"lang": lang} if lang else {}
    if text and hasattr(tts, "speak"):
        return tts.speak(text, **kw)
    s = Speech(text)
    for c in split_clauses(text):
        s.add(c, tts.synthesize(c, **kw))
    s.close()
    return s
