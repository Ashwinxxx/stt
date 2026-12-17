"""Noise front end of the STT pipeline: optional layers in front of / around the endpointer, each behind a switch in
configs/service.yaml `frontend:` (all OFF by default). Benchmarked one at a time (docs/NOISE_FRONTEND.md).

  echo             none | aec | gate | aec+gate             agent echo: WebRTC AEC3 with the agent playback as the
                                                            reference (scripts/run/aec_worker.py in .venv-ns, the AEC venv),
                                                            and / or "agent speaking" gating
  barge_gate       false | true (2026-11-25, docs/ECHO_OPTIONS.md): while the agent plays, the caller counts only when
                   clearly louder than the expected echo (BargeGate). Needs the playback reference (ref=1); without
                   it the gate does nothing. Not together with `echo`
  aec_when_measured  false | true: with barge_gate, the echo canceller only on a call where echo is really heard
                   (aec_echo_db under the playback); always on it damages the caller's words on a clean line
  loudness_gate_db 0 = off; N: a turn whose speech level is more than N dB below the caller's level is dropped
                   (background speech: TV, people nearby)
  loudness_gate_mode  first_turn (default; the 2026-11-17 gate): the caller's level = the first turn >= enrol_min_s,
                   never updated. adaptive: the caller's level = median of the last gate_history accepted turns; a
                   wider margin (+gate_warmup_db) until gate_warmup_turns levels are known; between the margin and
                   margin + gate_sure_db below the caller a turn is kept when the model is confident it heard speech
                   (mean word confidence >= gate_keep_conf; 0 = off, the default: on the bench TV / chatter speech
                   is decoded as confidently as the caller, so the zone let background through: 38% -> 57% text).
                   If unsure, keep: a lost customer sentence costs more than a little extra text.
  resume_s         0 = off; N: a dropped WebSocket keeps its session N seconds; reconnecting with ?resume=<token>
                   continues the same turn (the service app)
The caller profile (level) comes from enrol() (the benchmark: another clean turn of the same speaker; the live
service: the first accepted turn of the call that is >= enrol_min_s long).
Silero VAD is not here: it is the endpointer's own `vad` setting (energy | silero | hybrid).
"""
import json
import struct
import subprocess
import threading
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]


@dataclass
class FrontendConfig:
    echo: str = "none"
    echo_margin_db: float = 10.0     # gate: while the agent plays, mic speech must be this much above the echo estimate
    barge_gate: bool = False
    barge_margin_db: float = 6.0     # the caller must be this much above the expected echo
    barge_window_ms: int = 1000      # the echo may come this late (round trip + room)
    barge_learn_s: float = 2.0       # playback alone before the measured echo is used; until then careful (-12 dB)
    aec_when_measured: bool = False
    aec_echo_db: float = -38.0       # canceller on when the echo is louder than this under the playback
    loudness_gate_db: float = 0.0
    loudness_gate_mode: str = "first_turn"   # first_turn | adaptive (see the module doc)
    gate_history: int = 5
    gate_warmup_turns: int = 3
    gate_warmup_db: float = 6.0
    gate_sure_db: float = 10.0
    gate_keep_conf: float = 0.0              # 0 = no confidence zone (bench 2026-11-17: background speech decodes confidently too)
    enrol_min_s: float = 1.0
    resume_s: float = 0.0


def active_level_db(x: np.ndarray, sr: int) -> float | None:
    """Speech level: mean power (dB) of the 20 ms frames within 30 dB of the loudest one."""
    n = int(0.02 * sr)
    fr = np.asarray(x[: len(x) // n * n], np.float64).reshape(-1, n)
    if not len(fr):
        return None
    e = np.mean(fr ** 2, axis=1)
    act = e[e > e.max() * 1e-3]
    return float(10 * np.log10(np.mean(act) + 1e-12)) if len(act) else None


# ---------------------------------------------------------------- AEC worker (.venv-ns: the AEC venv, to be rebuilt as .venv-aec)
class AECWorker:
    """Client of scripts/run/aec_worker.py. process(method, x8k, ref) -> (y8k, {cpu_ms_per_20ms, algo_delay_ms})."""
    _inst = None

    def __init__(self):
        log = ROOT / "logs" / f"aec_worker_{time.strftime('%Y%m%d_%H%M%S')}.log"
        log.parent.mkdir(exist_ok=True)
        self.log = open(log, "w", encoding="utf-8")
        self.p = subprocess.Popen([str(ROOT / ".venv-ns/Scripts/python.exe"), str(ROOT / "scripts/run/aec_worker.py")],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.log, cwd=str(ROOT))
        self._read(4)  # ready
        self.lock = threading.Lock()

    @classmethod
    def get(cls) -> "AECWorker":
        if cls._inst is None:
            cls._inst = AECWorker()
        return cls._inst

    def _read(self, n):
        b = b""
        while len(b) < n:
            c = self.p.stdout.read(n - len(b))
            if not c:
                raise RuntimeError("aec_worker stopped; see logs/aec_worker_*.log")
            b += c
        return b

    def process(self, method: str, x: np.ndarray, ref: np.ndarray | None = None, **extra) -> tuple[np.ndarray, dict]:
        h = json.dumps({"method": method, "ref": ref is not None, **extra}).encode()
        x = np.asarray(x, np.float32)
        msg = struct.pack("<I", len(h)) + h + struct.pack("<I", len(x)) + x.tobytes()
        if ref is not None:
            r = np.asarray(ref, np.float32)
            msg += struct.pack("<I", len(r)) + r.tobytes()
        with self.lock:
            self.p.stdin.write(msg)
            self.p.stdin.flush()
            rep = json.loads(self._read(struct.unpack("<I", self._read(4))[0]))
            y = np.frombuffer(self._read(4 * struct.unpack("<I", self._read(4))[0]), np.float32).copy()
        if not rep.get("ok"):
            raise RuntimeError(f"aec_worker {method}: {rep.get('error')}")
        return y, rep


class CallerProfile:
    def __init__(self):
        self.level_db: float | None = None
        self.levels: list[float] = []      # adaptive gate: levels of the caller's accepted turns (newest last)
        self.source = None

    def enrol(self, audio: np.ndarray, sr: int, cfg: FrontendConfig, to16k, source: str = "first turn") -> None:
        lv = active_level_db(audio, sr)
        if cfg.loudness_gate_mode == "adaptive":
            if lv is not None:
                self.levels = (self.levels + [lv])[-max(1, cfg.gate_history):]
                self.level_db = float(np.median(self.levels))
        else:
            self.level_db = lv
        self.source = source

    def accepted(self, audio: np.ndarray, sr: int, cfg: FrontendConfig, to16k) -> None:
        """A turn of the caller was accepted: the adaptive gate follows the caller's level (live level swings:
        Bluetooth, auto gain, distance). The first-turn gate never updates."""
        if cfg.loudness_gate_mode == "adaptive" and len(audio) >= cfg.enrol_min_s * sr:
            self.enrol(audio, sr, cfg, to16k, "accepted turn")

    @property
    def enrolled(self) -> bool:
        return self.level_db is not None

    def check(self, audio: np.ndarray, sr: int, cfg: FrontendConfig, to16k,
              confidence: float | None = None) -> tuple[str | None, dict]:
        """(reason to drop the turn or None, measurements). confidence: the model's mean word confidence for this
        turn (adaptive gate: confident speech is kept unless it is clearly background)."""
        info = {}
        if cfg.loudness_gate_db > 0 and self.level_db is not None:
            lv = active_level_db(audio, sr)
            info["level_db"], info["caller_db"] = None if lv is None else round(lv, 1), round(self.level_db, 1)
            if cfg.loudness_gate_mode == "adaptive":
                margin = cfg.loudness_gate_db + (cfg.gate_warmup_db if len(self.levels) < cfg.gate_warmup_turns else 0)
                info["margin_db"] = margin
                if lv is not None and lv < self.level_db - margin:
                    if lv < self.level_db - margin - cfg.gate_sure_db:
                        return "quieter than the caller", info              # clearly background
                    if confidence is not None:
                        info["confidence"] = round(confidence, 3)
                    if cfg.gate_keep_conf <= 0 or confidence is None or confidence < cfg.gate_keep_conf:
                        return "quieter than the caller", info              # quiet and not confident speech
                    info["kept"] = "quiet but confident speech"
            elif lv is not None and lv < self.level_db - cfg.loudness_gate_db:
                return "quieter than the caller", info
        return None, info


# ---------------------------------------------------------------- agent echo gate
class StreamAEC:
    """The live service's echo canceller: WebRTC AEC3 at 8 kHz in the .venv-ns worker, one state per session.
    process(mic, ref) -> (cleaned mic, the matching ref): both may be up to 9 ms shorter or longer than the input
    (10 ms frames; the remainder waits for the next call). ref None = the agent is silent (zeros)."""

    def __init__(self, sr: int):
        if sr != 8000:
            raise ValueError("frontend echo 'aec' runs on 8 kHz streams only")
        import uuid
        self.sid, self.pend = uuid.uuid4().hex, np.zeros(0, np.float32)
        self.cpu_ms = 0.0

    def process(self, mic: np.ndarray, ref: np.ndarray | None) -> tuple[np.ndarray, np.ndarray]:
        r = np.zeros(len(mic), np.float32) if ref is None else np.asarray(ref, np.float32)[:len(mic)]
        r = np.pad(r, (0, len(mic) - len(r)))
        y, rep = AECWorker.get().process("aec_stream", mic, r, sid=self.sid)
        self.cpu_ms += rep["cpu_ms_per_20ms"] * len(mic) / 160
        self.pend = np.concatenate([self.pend, r])          # the reference that goes with each output sample
        out_ref, self.pend = self.pend[:len(y)], self.pend[len(y):]
        return y, out_ref

    def close(self) -> None:
        try:
            AECWorker.get().process("aec_stream", np.zeros(0, np.float32), None, sid=self.sid, close=True)
        except Exception:  # noqa: BLE001  the worker may already be gone
            pass


class EchoGate:
    """While the agent plays (reference above -50 dBFS), a mic frame counts as speech only when it is echo_margin_db
    above the expected echo: reference level + the echo path loss, learned from frames where only the agent plays
    (the endpointer is idle and the mic follows the reference). Starts at -20 dB (a typical phone echo path).
    Fallback without a reference: while the client says agent_speaking, the expected echo is the mic level learned
    while the agent alone plays (starts at -40 dBFS); real barge-in must be echo_margin_db above it."""

    def __init__(self, cfg: FrontendConfig):
        self.cfg, self.erl = cfg, -20.0
        self.agent_speaking, self.echo_db = False, -40.0

    def allow(self, mic_db: float, ref_db: float | None, idle: bool) -> bool:
        if ref_db is None or ref_db < -50:
            if not self.agent_speaking:
                return True
            if idle and mic_db < self.echo_db + self.cfg.echo_margin_db:  # agent alone: learn its echo level
                self.echo_db += 0.05 * (mic_db - self.echo_db)
            return mic_db >= self.echo_db + self.cfg.echo_margin_db
        expected = ref_db + self.erl
        if idle and mic_db < expected + self.cfg.echo_margin_db:  # agent alone: learn the echo path slowly
            self.erl += 0.05 * ((mic_db - ref_db) - self.erl)
        return mic_db >= expected + self.cfg.echo_margin_db


# ---------------------------------------------------------------- barge-in gate (2026-11-25, docs/ECHO_OPTIONS.md)
def _db(x) -> float:
    return float(10 * np.log10(np.mean(np.asarray(x, np.float64) ** 2) + 1e-10))


class BargeGate:
    """Does the caller speak over the agent? One answer per 20 ms. Tolerant to the delay of the echo: the expected echo is
    the loudest playback of the last barge_window_ms plus the echo loss, and the loss is learned while the agent alone plays
    (95th percentile of the last 3 s; line noise counts as "no echo heard"). The caller must be barge_margin_db above it in
    4 of 5 frames; then 300 ms pass freely. While the agent is silent everything passes."""

    PLAYING_DB, CAREFUL_DB, NO_ECHO_DB = -50.0, -12.0, -60.0
    SUSTAIN, HANG = 4, 15

    def __init__(self, cfg: FrontendConfig):
        self.margin, self.learn = cfg.barge_margin_db, max(1, round(cfg.barge_learn_s / 0.02))
        self.env = deque(maxlen=max(1, cfg.barge_window_ms // 20))
        self.obs, self.noise, self.up, self.left = deque(maxlen=max(150, self.learn)), deque(maxlen=150), deque(maxlen=5), 0

    @property
    def learned(self) -> bool:
        return len(self.obs) >= self.learn

    def echo_db(self) -> float:
        """The echo under the playback, dB."""
        return float(np.percentile(self.obs, 95)) if self.learned else self.CAREFUL_DB

    def step(self, mic: np.ndarray, ref: np.ndarray) -> bool:
        """May this 20 ms block count as the caller's?"""
        self.env.append(_db(ref))
        top, m = max(self.env), _db(mic)
        if top < self.PLAYING_DB:
            if m > -80:
                self.noise.append(m)
            self.up.clear()
            self.left = 0
            return True
        noise = float(np.percentile(self.noise, 20)) if len(self.noise) >= 5 else -62.0
        loud = m >= max(top + self.echo_db() + self.margin, noise + 10)
        self.up.append(loud)
        if sum(self.up) >= self.SUSTAIN:
            self.left = self.HANG
        if self.left > 0:
            self.left -= 1
            return True
        if not loud:
            self.obs.append(m - top if m > noise + 6 else self.NO_ECHO_DB)
        return False


class EchoFront:
    """The barge-in gate (and, when echo is measured, the canceller) in front of a session: 20 ms blocks in, (mic block,
    may it count as the caller's) out. Chunks of any length; a remainder waits for the next call (or flush)."""

    def __init__(self, cfg: FrontendConfig, sr: int):
        if cfg.echo != "none":
            raise ValueError("frontend: barge_gate does not go together with echo (set echo: none)")
        if cfg.aec_when_measured and sr != 8000:
            raise ValueError("frontend aec_when_measured runs on 8 kHz streams only")
        self.cfg, self.block = cfg, int(0.02 * sr)
        self.gate = BargeGate(cfg)                           # on the line as it is
        self.aec = StreamAEC(sr) if cfg.aec_when_measured else None
        self.gate_aec = BargeGate(cfg) if self.aec is not None else None
        self.mic, self.ref = np.zeros(0, np.float32), np.zeros(0, np.float32)
        self.ok, self.aec_on, self.aec_error = True, False, None

    def process(self, mic, ref) -> list[tuple[np.ndarray, bool]]:
        mic = np.asarray(mic, np.float32)
        r = np.zeros(len(mic), np.float32) if ref is None else np.asarray(ref, np.float32)[:len(mic)]
        self.mic = np.concatenate([self.mic, mic])
        self.ref = np.concatenate([self.ref, np.pad(r, (0, len(mic) - len(r)))])
        out, n = [], self.block
        while len(self.mic) >= n:
            out.append(self._block(self.mic[:n], self.ref[:n]))
            self.mic, self.ref = self.mic[n:], self.ref[n:]
        return out

    def flush(self) -> list[tuple[np.ndarray, bool]]:
        rest, self.mic, self.ref = self.mic, self.mic[:0], self.ref[:0]
        return [(rest, self.ok)] if len(rest) else []

    def _block(self, mic, ref) -> tuple[np.ndarray, bool]:
        self.ok = self.gate.step(mic, ref)
        if self.aec is not None:
            try:
                clean, _ = self.aec.process(mic, ref)        # always fed, so that it has converged when it is needed
            except Exception as e:  # noqa: BLE001  no canceller on this machine: the gate alone
                self.aec_error, self.aec, self.aec_on = type(e).__name__, None, False
                return mic, self.ok
            ok = self.gate_aec.step(clean, ref)
            self.aec_on = self.gate.learned and self.gate.echo_db() > self.cfg.aec_echo_db
            if self.aec_on:
                self.ok = ok
                return clean, ok
        return mic, self.ok

    def info(self) -> dict:
        """What was measured on this line (for the events and the first real calls)."""
        return {"echo_db": round(self.gate.echo_db(), 1) if self.gate.learned else None, "aec": self.aec_on,
                **({"aec_error": self.aec_error} if self.aec_error else {})}

    def close(self) -> None:
        if self.aec is not None:
            self.aec.close()
            self.aec = None
