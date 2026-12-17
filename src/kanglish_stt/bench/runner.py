"""Run audio through the service's streaming pipeline and turn the events into bench rows.

One response = one clip (or variant) through a fresh StreamSession (configs/service.yaml settings; offline overrides
from configs/bench.yaml). Fed in 20 ms frames; every event is stamped with its stream time. Per turn:
  speech start / end (stream s), final_candidate_ms (the candidate's STT latency: end of speech -> usable text),
  end_of_turn_ms, VAD ms (endpointer CPU time attributed to the turn), model ms, clean-up ms, slots ms.
Turn text = the final events (not joined), in order; the response's text is their concatenation (as the gate does).
"""
import threading
import time
from dataclasses import replace
from pathlib import Path

import numpy as np
import yaml

from kanglish_stt.bench import ROOT
from kanglish_stt.bench import metrics as M
from kanglish_stt.service.pipeline import Postprocessor, ServiceConfig, StreamSession

FRAME = 160  # 20 ms at 8 kHz


def bench_config() -> dict:
    return yaml.safe_load((ROOT / "configs/bench.yaml").read_text(encoding="utf-8"))


def parse_overrides(items: list[str] | None) -> dict:
    """["frontend.loudness_gate_db=10", "endpointer.vad=hybrid", "partial_interval=0.2"] -> {dotted key: typed value}."""
    out = {}
    for it in items or []:
        k, _, v = it.partition("=")
        if not k or not _:
            raise ValueError(f"--set expects key=value, got {it!r}")
        low = v.strip().lower()
        if low in ("true", "false"):
            val = low == "true"
        else:
            try:
                val = int(v) if v.strip().lstrip("-").isdigit() else float(v)
            except ValueError:
                val = v.strip()
        out[k.strip()] = val
    return out


def apply_overrides(cfg: ServiceConfig, overrides: dict) -> ServiceConfig:
    """Dotted keys into the service config (one level of nesting: endpointer.*, frontend.*); unknown keys fail."""
    for k, v in (overrides or {}).items():
        if "." in k:
            sec, key = k.split(".", 1)
            sub = getattr(cfg, sec)
            if key not in sub.__dataclass_fields__:
                raise ValueError(f"unknown setting {k}")
            cfg = replace(cfg, **{sec: replace(sub, **{key: v})})
        else:
            if k not in cfg.__dataclass_fields__:
                raise ValueError(f"unknown setting {k}")
            cfg = replace(cfg, **{k: v})
    return cfg


class Engine:
    """A loaded model + the service pipeline settings. `run` serialises model calls like the service app does."""

    def __init__(self, rec, offline: bool = True, overrides: dict | None = None):
        from kanglish_stt.bench.engines import Counted
        self.rec = Counted(rec)
        base = apply_overrides(ServiceConfig.load(ROOT / "configs/service.yaml"), overrides or {})
        self.overrides = overrides or {}
        self.service_cfg = base
        self.cfg = replace(base, **bench_config()["offline"]) if offline else base
        self.post = Postprocessor(self.cfg.postprocess, rec.writes_latin_english)
        self.lock = threading.Lock()
        self.turns_done = 0
        # warm the slot extractors and review flags (lexicons load on first use), like the service's warm-up
        from kanglish_stt.realcalls import RealCallsConfig, flag_turns
        from kanglish_stt.slots import SLOTS
        for f in SLOTS.values():
            try:
                f("ನನಗೆ ಎರಡು lakh home loan ಬೇಕು Mysore ಒಂದು ಎರಡು ಮೂರು ನಾಲ್ಕು ಐದು ಆರು")
            except Exception:  # noqa: BLE001
                pass
        flag_turns([{"side": "customer", "text": "loan ಬೇಕು", "confidence": 0.9, "low_confidence_words": [],
                     "forced_cut": False, "slots": {}}], RealCallsConfig())

    def run(self, f, *a):
        with self.lock:
            return f(*a)


def stream_clip(engine: Engine, x: np.ndarray, sr: int = 8000, cfg: ServiceConfig | None = None,
                slots: bool = True, ref: np.ndarray | None = None, enrol: np.ndarray | None = None,
                agent_flag: bool = False) -> dict:
    """Feed x (float32) through a new session. Returns finals, all events (with 't' stream seconds), timing rows.
    ref: the agent's playback on the same clock (echo gate); enrol: known caller audio (loudness gate)."""
    cfg = cfg or engine.cfg
    engine.rec.reset()
    s = StreamSession(cfg, engine.rec, engine.post, sr, engine.run, slots=slots)
    if enrol is not None and cfg.frontend.loudness_gate_db > 0:
        for e in (enrol if isinstance(enrol, list) else [enrol]):   # list: the caller's earlier turns, oldest first
            s.enrol(e, "the caller's earlier turn")
    vad_acc = [0.0]
    ep_feed = s.ep.feed

    def timed_feed(chunk, ref=None):
        t0 = time.perf_counter()
        out = ep_feed(chunk, ref)
        vad_acc[0] += 1000 * (time.perf_counter() - t0)
        return out
    s.ep.feed = timed_feed
    events, vad_at_final = [], []
    pos = 0
    for i in range(0, len(x), FRAME):
        chunk = x[i:i + FRAME]
        pos += len(chunk)
        r = None if ref is None else ref[i:i + FRAME]
        if agent_flag:   # the orchestrator sends only "agent_speaking" (no playback reference)
            s.set_agent_speaking(bool(np.any(r != 0)))
            r = None
        for e in s.feed(chunk, r):
            e["t"] = pos / sr
            events.append(e)
            if e["type"] == "final" and not e.get("joined"):
                vad_at_final.append(vad_acc[0])
    aec_cpu = s.aec.cpu_ms if s.aec is not None else None
    for e in s.close():
        e["t"] = pos / sr
        events.append(e)
        if e["type"] == "final" and not e.get("joined"):
            vad_at_final.append(vad_acc[0])
    finals = [e for e in events if e["type"] == "final" and not e.get("joined")]
    cands = {}
    cancelled = {}
    for e in events:
        if e["type"] == "final_candidate":
            cands[e["utterance"]] = e
        elif e["type"] == "candidate_cancelled":
            cancelled[e["utterance"]] = cancelled.get(e["utterance"], 0) + 1
    timings, prev_vad = [], 0.0
    pad = cfg.endpointer.end_pad
    for k, f in enumerate(finals):
        c = cands.get(f["utterance"])
        vad = vad_at_final[k] - prev_vad if k < len(vad_at_final) else None
        prev_vad = vad_at_final[k] if k < len(vad_at_final) else prev_vad
        engine.turns_done += 1
        timings.append({
            "turn_idx": k, "speech_start_s": f["start"], "speech_end_s": round(max(f["start"], f["end"] - pad), 3),
            "final_candidate_ms": (c or {}).get("stt_latency_ms", f.get("stt_latency_ms")),
            "end_of_turn_ms": f.get("eot_latency_ms", f.get("endpoint_wait_ms", 0) + f["model_ms"]),
            "vad_ms": round(vad, 2) if vad is not None else None, "model_ms": f["model_ms"],
            "cleanup_ms": f["post_ms"], "slots_ms": f.get("slots_ms"), "endpoint_wait_ms": f.get("endpoint_wait_ms"),
            "first_turn": k == 0, "run_cold": engine.turns_done == 1, "streams": 1, "realtime": False,
            "candidate_cancelled": cancelled.get(f["utterance"], 0), "forced_cut": bool(f.get("forced_cut")),
            "reason": (f.get("end_of_turn") or {}).get("reason")})
    conf = [f["confidence"] for f in finals if f.get("confidence") is not None]
    flags = sorted({fl for f in finals for fl in (f.get("flags") or [])})
    return {"finals": finals, "events": events, "timings": timings,
            "raw": " ".join(f["raw"] for f in finals if f["raw"]),
            "text": " ".join(f["text"] for f in finals if f["text"]),
            "confidence": round(sum(conf) / len(conf), 3) if conf else None,
            "low_conf_words": [w for f in finals for w in f.get("low_confidence_words") or []],
            "flags": flags, "model_calls": engine.rec.calls, "model_ms_total": round(engine.rec.ms, 1),
            "dropped": s.dropped, "aec_cpu_ms": aec_cpu,
            "rtf": round(engine.rec.ms / 1000 / max(len(x) / sr, 1e-6), 4)}


def recovery(events: list[dict], gap_end_s: float) -> float:
    """Gap / outage recovery: 0 when the turn simply continued (no turn closed during the gap); otherwise the stream
    time from the gap's end to the next speech_start."""
    closed = [e for e in events if e["type"] in ("final", "turn_discarded") and e.get("reason") != "too short"
              and e["t"] >= gap_end_s - 0.6
              and e["t"] <= gap_end_s + 0.5]
    if not closed:
        return 0.0
    nxt = [e for e in events if e["type"] == "speech_start" and e["t"] >= gap_end_s - 0.02]
    return round(1000 * (nxt[0]["start"] - gap_end_s), 1) if nxt else None


def response_row(out: dict, ref: str | None, meta: dict) -> dict:
    """bench_responses row: metadata + outputs + metrics."""
    m = M.score(ref, out["text"])
    return {**meta, "reference": ref, "raw_output": out["raw"], "cleaned_output": out["text"],
            "confidence": out["confidence"], "low_conf_words": out["low_conf_words"], "turns": len(out["finals"]),
            "flags": out["flags"], "rtf": out["rtf"], "model_calls": out["model_calls"],
            "model_ms_total": out["model_ms_total"], **m}


def save_wav(path: Path, x: np.ndarray, sr: int = 8000) -> Path:
    import soundfile as sf
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(path), np.asarray(x, np.float32), sr, subtype="PCM_16")
    return path
