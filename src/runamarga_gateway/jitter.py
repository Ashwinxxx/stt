"""Jitter buffer with packet-loss concealment, 20 ms frames.

    jb = JitterBuffer(depth_frames=3)
    jb.push(seq, pcm_frame)        # any order; duplicates and late frames are dropped
    frame = jb.pop()               # every 20 ms: the next frame in order, or a concealment frame, or None (pre-fill)

Playout starts once `depth_frames` are buffered (60 ms by default). A missing frame is concealed: the last frame
again at half level once, then silence. A frame that arrives after its slot was played is late and dropped.
`stats` counts received / duplicate / late / reordered / concealed / lost / caught_up.
A burst (a slow call start, a network stall) leaves more than `depth_frames` waiting; `behind()` says how many frames to
take extra in this tick, so that the caller's audio does not stay late for the rest of the call and nothing is dropped.
"""
from __future__ import annotations

import numpy as np

from runamarga_gateway.codecs import FRAME


class JitterBuffer:
    def __init__(self, depth_frames: int = 3, max_frames: int = 250):
        self.depth, self.max = depth_frames, max_frames
        self.buf: dict[int, np.ndarray] = {}
        self.next: int | None = None          # next sequence number to play
        self.started = False
        self.last: np.ndarray | None = None
        self.concealed_run = 0
        self.highest = -1
        self.stats = {"received": 0, "duplicate": 0, "late": 0, "reordered": 0, "concealed": 0, "lost": 0,
                      "played": 0, "caught_up": 0}

    def push(self, seq: int, frame: np.ndarray) -> None:
        if self.started and seq < self.next:
            self.stats["late"] += 1
            return
        if seq in self.buf:
            self.stats["duplicate"] += 1
            return
        if seq < self.highest:
            self.stats["reordered"] += 1
        self.highest = max(self.highest, seq)
        self.stats["received"] += 1
        self.buf[seq] = np.asarray(frame, dtype=np.float32)
        if self.next is None:
            self.next = seq
        elif seq < self.next:
            self.next = seq
        while len(self.buf) > self.max:             # overflow: skip ahead (counts as lost)
            self.stats["lost"] += 1
            self.buf.pop(min(self.buf))
            self.next = min(self.buf)

    def ready(self) -> bool:
        return self.started or len(self.buf) >= self.depth

    def pop(self) -> np.ndarray | None:
        if self.next is None or not self.ready():
            return None
        self.started = True
        frame = self.buf.pop(self.next, None)
        if frame is None and not self.buf and self.next > self.highest:
            return None                               # nothing sent yet for this slot: wait (stream paused / ended)
        self.next += 1
        if frame is not None:
            self.last, self.concealed_run = frame, 0
            self.stats["played"] += 1
            return frame
        self.stats["lost"] += 1
        self.stats["concealed"] += 1
        self.concealed_run += 1
        if self.last is not None and self.concealed_run == 1:
            return self.last * 0.5                   # repeat once at half level, then silence
        return np.zeros(FRAME, dtype=np.float32)

    def behind(self) -> int:
        """Extra frames to take now: 0 while the delay is normal (depth + 3 frames: network jitter), else 1, or 3 when it is
        more than half a second."""
        if not self.started or self.next is None:
            return 0
        over = self.highest - self.next + 1 - (self.depth + 3)
        return 0 if over <= 0 else min(over, 3 if over > 25 else 1)

    def drain(self):
        while self.buf:
            f = self.pop()
            if f is None:
                break
            yield f
