"""The STT side of a call: the STT service's /v1/stream (docs/STT_API.md), or a scripted stand-in for tests.

Both take 20 ms frames of caller audio plus the agent playback of the same 20 ms (the echo reference, ref=1) and
yield the service's events (speech_start, partial, final_candidate, candidate_cancelled, end_of_turn, final,
turn_discarded).
"""
from __future__ import annotations

import asyncio
import json
from urllib.parse import urlencode

import numpy as np

from runamarga_gateway.codecs import FRAME, RATE


def stereo_pcm16(mic: np.ndarray, ref: np.ndarray | None) -> bytes:
    ref = np.zeros_like(mic) if ref is None else ref
    both = np.empty(2 * len(mic), dtype=np.float32)
    both[0::2], both[1::2] = mic, ref
    return np.clip(np.round(both * 32768.0), -32768, 32767).astype("<i2").tobytes()


class ServiceStt:
    """WebSocket client of the STT service. Recording parameters (call_id, consent=yes) are sent only for a consented,
    non-synthetic call, so test calls are never stored as real calls."""

    def __init__(self, url: str = "ws://127.0.0.1:8091/v1/stream", slots: bool = True):
        self.url, self.slots = url, slots
        self.ws = None
        self.queue: asyncio.Queue = asyncio.Queue()
        self.reader: asyncio.Task | None = None

    def query(self, meta) -> dict:
        q = {"sample_rate": RATE, "ref": 1, "partials": 0}   # the gateway uses no partials: none decoded for it
        if self.slots:
            q["slots"] = 1
        if meta.consent == "given" and not meta.synthetic:
            q.update(call_id=meta.call_id, side="customer", consent="yes",
                     ai_disclosed="yes" if meta.ai_disclosed else "no")
        return q

    async def open(self, meta) -> None:
        import websockets
        self.ws = await websockets.connect(f"{self.url}?{urlencode(self.query(meta))}", max_size=None,
                                           ping_interval=None)
        self.reader = asyncio.create_task(self._read())

    async def _read(self) -> None:
        try:
            async for msg in self.ws:
                if isinstance(msg, str):
                    await self.queue.put(json.loads(msg))
        except Exception as e:  # noqa: BLE001
            await self.queue.put({"type": "error", "message": f"stt connection: {e}"})
        finally:
            await self.queue.put(None)

    async def send(self, mic: np.ndarray, ref: np.ndarray | None) -> None:
        await self.ws.send(stereo_pcm16(mic, ref))

    async def control(self, msg: dict) -> None:
        await self.ws.send(json.dumps(msg))

    async def events(self):
        while True:
            ev = await self.queue.get()
            if ev is None:
                return
            yield ev

    async def close(self) -> None:
        if self.ws is not None:
            try:
                await self.ws.send("end")
                await asyncio.wait_for(self.reader, timeout=3)
            except Exception:  # noqa: BLE001
                pass
            await self.ws.close()


class ScriptedStt:
    """Offline stand-in (tests, no GPU): energy start / end on the caller channel, the STT service's timings
    (candidate after 100 ms of silence, end of turn after 450 ms) and texts taken in order from `texts`."""

    def __init__(self, texts: list[str], threshold: float = 0.02, candidate_ms: int = 100, end_ms: int = 450):
        self.texts, self.thr = list(texts), threshold
        self.cand_f, self.end_f = candidate_ms // 20, end_ms // 20
        self.queue: asyncio.Queue = asyncio.Queue()
        self.in_speech, self.silence, self.utt, self.frames = False, 0, 0, 0
        self.candidate_sent = False
        self.controls: list[dict] = []
        self.ref_energy = 0.0

    async def open(self, meta) -> None:
        await self.queue.put({"type": "ready", "model": "scripted", "sample_rate": RATE})

    async def send(self, mic: np.ndarray, ref: np.ndarray | None) -> None:
        self.frames += 1
        if ref is not None:
            self.ref_energy += float(np.sqrt(np.mean(ref ** 2)))
        loud = float(np.sqrt(np.mean(mic ** 2))) > self.thr
        now = self.frames * FRAME / RATE
        if loud:
            if not self.in_speech:
                self.in_speech, self.utt = True, self.utt + 1
                await self.queue.put({"type": "speech_start", "utterance": self.utt, "start": now})
            elif self.candidate_sent:
                self.candidate_sent = False
                await self.queue.put({"type": "candidate_cancelled", "utterance": self.utt})
            self.silence = 0
            return
        if not self.in_speech:
            return
        self.silence += 1
        text = self.texts[0] if self.texts else ""
        if self.silence == self.cand_f and not self.candidate_sent:
            self.candidate_sent = True
            await self.queue.put({"type": "final_candidate", "utterance": self.utt, "text": text, "confidence": 0.9,
                                  "lang": "kn-en", "stt_latency_ms": 0})
        if self.silence == self.end_f:
            self.in_speech, self.candidate_sent = False, False
            if self.texts:
                self.texts.pop(0)
            await self.queue.put({"type": "end_of_turn", "utterance": self.utt, "reason": "silence"})
            await self.queue.put({"type": "final", "utterance": self.utt, "text": text, "confidence": 0.9,
                                  "lang": "kn-en", "end": now - self.silence * 0.02})

    async def control(self, msg: dict) -> None:
        self.controls.append(msg)

    async def events(self):
        while True:
            ev = await self.queue.get()
            if ev is None:
                return
            yield ev

    async def close(self) -> None:
        await self.queue.put(None)
