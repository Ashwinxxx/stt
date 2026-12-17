"""Echo cancellation worker (WebRTC AEC3, livekit APM) for the service front end (configs/service.yaml
frontend.echo: aec / aec+gate) and the benchmark. Runs in .venv-ns (the AEC venv; to be rebuilt as .venv-aec, without the old noise-suppression
packages, once downloads are approved):

    .venv-ns\\Scripts\\python.exe scripts\\run\\aec_worker.py

Methods (causal, frame by frame; nothing from the internet). The noise suppressors (RNNoise, DeepFilterNet3, DTLN,
WebRTC NS) were removed 2026-11-21 (STT cleanup; git tag stt-pre-cleanup):
  aec       WebRTC AEC3 echo canceller + high-pass, with the far-end (agent) reference (16 kHz)
  aec_stream  the live service's AEC: AEC3 + high-pass at 8 kHz (no resampling, no delay), state kept per session
            ("sid" in the header) across calls; chunks of any length (10 ms frames, the remainder waits for the next
            call, so a reply can be up to 9 ms shorter or longer than its request); {"close": true} frees the state
Audio in and out is 8 kHz float32 (the telephone stream); each method resamples to its own rate and back. The
output is re-aligned to the input (the method's delay is found by cross-correlation and removed) and the delay is
reported as algo_delay_ms, so speech timing stays comparable and the added latency is explicit.
cpu_ms_per_20ms = compute time of the method itself, single thread, high-resolution clock (resampling excluded) / number of 20 ms input frames.

Protocol (binary, stdin / stdout): request = u32 header length, JSON header {"method", "ref": bool}, u32 n, n float32
samples (mic), and when ref: u32 m, m float32 samples (the agent reference, same clock). Reply = u32 header length,
JSON header {"ok", "cpu_ms_per_20ms", "algo_delay_ms", "error"?}, u32 n, n float32 samples.
"""
import json
import os
import struct
import sys
import time
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[2]
IN, OUT = sys.stdin.buffer, sys.stdout.buffer
proto_out = os.fdopen(os.dup(1), "wb")
os.dup2(2, 1)  # library prints go to stderr, stdout is the protocol

import numpy as np  # noqa: E402
import soxr  # noqa: E402

SR = 8000


def rs(x, a, b):
    return soxr.resample(np.asarray(x, np.float32), a, b, quality="HQ").astype(np.float32) if a != b else x


class Methods:
    def __init__(self):
        self.cache = {}
        self.streams = {}   # sid -> [apm, pending mic, pending ref]

    def aec_stream(self, x, ref, sid, close=False):
        from livekit import rtc
        if close:
            self.streams.pop(sid, None)
            return np.zeros(0, np.float32), 0.0
        if sid not in self.streams:
            apm = rtc.AudioProcessingModule(echo_cancellation=True, noise_suppression=False, high_pass_filter=True)
            apm.set_stream_delay_ms(0)
            self.streams[sid] = [apm, np.zeros(0, np.float32), np.zeros(0, np.float32)]
        st = self.streams[sid]
        r = np.zeros(len(x), np.float32) if ref is None else np.asarray(ref, np.float32)[:len(x)]
        r = np.pad(r, (0, len(x) - len(r)))
        st[1], st[2] = np.concatenate([st[1], x]), np.concatenate([st[2], r])
        n = 80
        k = len(st[1]) // n * n
        a = np.clip(st[1][:k] * 32767, -32768, 32767).astype(np.int16)
        b = np.clip(st[2][:k] * 32767, -32768, 32767).astype(np.int16)
        st[1], st[2] = st[1][k:], st[2][k:]
        out = np.zeros(k, np.int16)
        t0 = time.perf_counter()
        for i in range(0, k, n):
            st[0].process_reverse_stream(rtc.AudioFrame(b[i:i + n].tobytes(), SR, 1, n))
            fr = rtc.AudioFrame(a[i:i + n].tobytes(), SR, 1, n)
            st[0].process_stream(fr)
            out[i:i + n] = np.frombuffer(bytes(fr.data), np.int16)
        return out.astype(np.float32) / 32768, time.perf_counter() - t0

    def aec(self, x, ref=None):
        """Offline AEC3 + high-pass at 16 kHz over a whole clip (the benchmark's barge-in conditions)."""
        from livekit import rtc
        apm = rtc.AudioProcessingModule(echo_cancellation=True, noise_suppression=False, high_pass_filter=True)
        apm.set_stream_delay_ms(0)
        sr, n = 16000, 160
        a = np.clip(rs(x, SR, sr) * 32767, -32768, 32767).astype(np.int16)
        r = np.clip(rs(ref, SR, sr) * 32767, -32768, 32767).astype(np.int16) if ref is not None else None
        out = np.zeros(len(a) // n * n, np.int16)
        t0 = time.perf_counter()
        for i in range(0, len(out), n):
            rf = r[i:i + n] if r is not None and i + n <= len(r) else np.zeros(n, np.int16)
            apm.process_reverse_stream(rtc.AudioFrame(rf.tobytes(), sr, 1, n))
            fr = rtc.AudioFrame(a[i:i + n].tobytes(), sr, 1, n)
            apm.process_stream(fr)
            out[i:i + n] = np.frombuffer(bytes(fr.data), np.int16)
        cpu = time.perf_counter() - t0
        return rs(out.astype(np.float32) / 32768, sr, SR), cpu


def align(x, y, max_ms=120):
    """Delay of y behind x (samples) by cross-correlation of the envelopes; returns (y re-aligned, delay)."""
    y = y[:len(x)] if len(y) >= len(x) else np.concatenate([y, np.zeros(len(x) - len(y), np.float32)])
    k = int(SR * max_ms / 1000)
    n = len(x) - k
    if n <= SR // 4:
        return y, 0
    ex, ey = np.abs(x), np.abs(y)
    d = int(np.argmax([float(np.dot(ex[:n], ey[j:j + n])) for j in range(k)]))
    return np.concatenate([y[d:], np.zeros(d, np.float32)]).astype(np.float32), d


def read_exact(n):
    b = b""
    while len(b) < n:
        c = IN.read(n - len(b))
        if not c:
            raise EOFError
        b += c
    return b


def main():
    m = Methods()
    proto_out.write(struct.pack("<I", 0))  # ready
    proto_out.flush()
    while True:
        try:
            h = json.loads(read_exact(struct.unpack("<I", read_exact(4))[0]))
            x = np.frombuffer(read_exact(4 * struct.unpack("<I", read_exact(4))[0]), np.float32).copy()
            ref = np.frombuffer(read_exact(4 * struct.unpack("<I", read_exact(4))[0]), np.float32).copy() if h.get("ref") else None
        except EOFError:
            return
        try:
            if h["method"] == "aec_stream":
                y, cpu = m.aec_stream(x, ref, h["sid"], h.get("close", False))
                d = 0
            else:
                y, cpu = getattr(m, h["method"])(x, ref)
                y, d = align(x, np.asarray(y, np.float32))
            rep = {"ok": True, "cpu_ms_per_20ms": round(1000 * cpu / max(1, len(x) / (0.02 * SR)), 4),
                   "algo_delay_ms": round(1000 * d / SR, 1)}
        except Exception as e:  # noqa: BLE001
            y, rep = x, {"ok": False, "error": f"{type(e).__name__}: {e}"}
        hb = json.dumps(rep).encode()
        proto_out.write(struct.pack("<I", len(hb)) + hb + struct.pack("<I", len(y)) + np.asarray(y, np.float32).tobytes())
        proto_out.flush()


if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]):   # answer --help without doing any work (tests/unit/test_script_help_safety.py)
        print(__doc__)
        sys.exit(0)
    main()
