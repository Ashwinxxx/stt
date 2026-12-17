"""G.711 μ-law / A-law <-> float32 PCM (-1..1), 8 kHz, plus PCM16 helpers. Pure numpy (audioop left Python 3.13).

    ulaw_decode(bytes) -> float32 array      ulaw_encode(float array) -> bytes
    alaw_decode(bytes) -> float32 array      alaw_encode(float array) -> bytes
    get_codec("ulaw" | "alaw" | "slin16") -> (decode, encode)
"""
from __future__ import annotations

import numpy as np

FRAME_MS = 20
RATE = 8000
FRAME = RATE * FRAME_MS // 1000          # 160 samples per 20 ms frame


def _ulaw_table() -> np.ndarray:
    u = ~np.arange(256, dtype=np.uint8)
    sign = u & 0x80
    exp = (u >> 4) & 0x07
    mant = u & 0x0F
    mag = ((mant.astype(np.int32) << 3) + 0x84) << exp
    val = np.where(sign != 0, 0x84 - mag, mag - 0x84)
    return (val / 32768.0).astype(np.float32)


def _alaw_table() -> np.ndarray:
    a = np.arange(256, dtype=np.uint8) ^ 0x55
    sign = a & 0x80
    exp = (a >> 4) & 0x07
    mant = (a & 0x0F).astype(np.int32)
    mag = np.where(exp == 0, (mant << 4) + 8, ((mant << 4) + 0x108) << np.maximum(exp.astype(np.int32) - 1, 0))
    val = np.where(sign != 0, mag, -mag)
    return (val / 32768.0).astype(np.float32)


_ULAW = _ulaw_table()
_ALAW = _alaw_table()


def ulaw_decode(data: bytes) -> np.ndarray:
    return _ULAW[np.frombuffer(data, dtype=np.uint8)]


def alaw_decode(data: bytes) -> np.ndarray:
    return _ALAW[np.frombuffer(data, dtype=np.uint8)]


def _to_int16(x: np.ndarray) -> np.ndarray:
    return np.clip(np.round(np.asarray(x, dtype=np.float64) * 32768.0), -32768, 32767).astype(np.int32)


_SEG_UEND = np.array([0x3F, 0x7F, 0xFF, 0x1FF, 0x3FF, 0x7FF, 0xFFF, 0x1FFF])
_SEG_AEND = np.array([0x1F, 0x3F, 0x7F, 0xFF, 0x1FF, 0x3FF, 0x7FF, 0xFFF])


def ulaw_encode(x: np.ndarray) -> bytes:
    """ITU G.711 reference (Sun g711.c, as CPython's audioop): 14-bit, bias 0x21, segment search."""
    v = _to_int16(x) >> 2
    mask = np.where(v < 0, 0x7F, 0xFF)
    v = np.minimum(np.abs(v), 8159) + 0x21
    seg = np.searchsorted(_SEG_UEND, v)            # first segment end >= v
    u = np.where(seg >= 8, 0x7F, (seg << 4) | ((v >> (np.minimum(seg, 7) + 1)) & 0x0F))
    return ((u ^ mask) & 0xFF).astype(np.uint8).tobytes()


def alaw_encode(x: np.ndarray) -> bytes:
    """ITU G.711 reference (Sun g711.c, as CPython's audioop): 13-bit, negatives as -v - 1."""
    v = _to_int16(x) >> 3
    mask = np.where(v >= 0, 0xD5, 0x55)
    v = np.where(v >= 0, v, -v - 1)
    seg = np.searchsorted(_SEG_AEND, v)
    a = np.where(seg >= 8, 0x7F, (seg << 4) | np.where(seg < 2, (v >> 1) & 0x0F, (v >> np.maximum(seg, 1)) & 0x0F))
    return ((a ^ mask) & 0xFF).astype(np.uint8).tobytes()


def slin_decode(data: bytes) -> np.ndarray:
    return np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768.0


def slin_encode(x: np.ndarray) -> bytes:
    return np.clip(_to_int16(x), -32768, 32767).astype("<i2").tobytes()


CODECS = {"ulaw": (ulaw_decode, ulaw_encode), "alaw": (alaw_decode, alaw_encode), "slin16": (slin_decode, slin_encode)}
ALIASES = {"audio/x-mulaw": "ulaw", "mulaw": "ulaw", "pcmu": "ulaw", "audio/x-alaw": "alaw", "pcma": "alaw",
           "audio/x-l16": "slin16", "l16": "slin16"}


def get_codec(name: str):
    n = (name or "ulaw").lower()
    return CODECS[ALIASES.get(n, n)]


def bytes_per_frame(codec: str) -> int:
    return FRAME * (2 if ALIASES.get(codec, codec) == "slin16" else 1)
