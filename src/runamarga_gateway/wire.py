"""Wire formats: RTP (RFC 3550, Asterisk ExternalMedia) and Asterisk AudioSocket frames.

RTP: 12-byte header (V=2, no CSRC / extension used), payload type 0 = PCMU (μ-law), 8 = PCMA (A-law), 8 kHz.
AudioSocket: 1-byte kind + 2-byte big-endian length + payload. Kinds: 0x00 hangup, 0x01 UUID (16 bytes),
0x03 DTMF, 0x10 audio (signed linear 16-bit, 8 kHz, mono), 0xff error.
"""
from __future__ import annotations

import struct
import uuid
from dataclasses import dataclass

PT_CODEC = {0: "ulaw", 8: "alaw"}
CODEC_PT = {"ulaw": 0, "alaw": 8}


@dataclass
class RtpPacket:
    seq: int
    timestamp: int
    ssrc: int
    payload_type: int
    payload: bytes
    marker: bool = False


def rtp_parse(data: bytes) -> RtpPacket | None:
    if len(data) < 12 or data[0] >> 6 != 2:
        return None
    cc = data[0] & 0x0F
    ext = data[0] & 0x10
    m_pt, seq, ts, ssrc = data[1], *struct.unpack("!HII", data[2:12])
    off = 12 + 4 * cc
    if ext:
        if len(data) < off + 4:
            return None
        off += 4 + 4 * struct.unpack("!H", data[off + 2:off + 4])[0]
    payload = data[off:]
    if data[0] & 0x20 and payload:                 # padding
        payload = payload[:-payload[-1]]
    return RtpPacket(seq, ts, ssrc, m_pt & 0x7F, payload, bool(m_pt & 0x80))


def rtp_build(p: RtpPacket) -> bytes:
    return struct.pack("!BBHII", 0x80, (0x80 if p.marker else 0) | p.payload_type, p.seq & 0xFFFF,
                       p.timestamp & 0xFFFFFFFF, p.ssrc & 0xFFFFFFFF) + p.payload


class SeqUnwrap:
    """16-bit RTP sequence numbers -> a growing integer (wrap-around safe)."""

    def __init__(self):
        self.base: int | None = None
        self.last = 0

    def __call__(self, seq: int) -> int:
        if self.base is None:
            self.base, self.last = seq, seq
            return seq
        delta = (seq - (self.last & 0xFFFF) + 0x8000) % 0x10000 - 0x8000
        self.last += delta
        return self.last


AS_HANGUP, AS_UUID, AS_DTMF, AS_AUDIO, AS_ERROR = 0x00, 0x01, 0x03, 0x10, 0xFF


def as_frame(kind: int, payload: bytes = b"") -> bytes:
    return struct.pack("!BH", kind, len(payload)) + payload


def as_uuid_frame(call_uuid: str) -> bytes:
    return as_frame(AS_UUID, uuid.UUID(call_uuid).bytes)


async def as_read(reader) -> tuple[int, bytes]:
    head = await reader.readexactly(3)
    kind, n = struct.unpack("!BH", head)
    return kind, (await reader.readexactly(n) if n else b"")
