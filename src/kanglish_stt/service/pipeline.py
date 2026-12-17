"""Service configuration, post-processing and the per-call stream session.

Session events (dicts, sent as JSON on the WebSocket):
  {"type": "speech_start", "utterance": i, "start": s}
  {"type": "partial", "utterance": i, "text": ..., "audio_seconds": ...}       every partial_interval s of speech
  {"type": "final", "utterance": i, "start": s, "end": s, "text": ..., "raw": ..., "confidence": ...,
   "low_confidence_words": [...], "forced_cut": bool, "model_ms": ..., "post_ms": ..., "endpoint_wait_ms": ...,
   "model": "name version"}     (+ "slots", "flags", "slots_ms" when the session was opened with slots=True)
Post-processing for a model that writes English in Latin (sv1_*): place names, then back-translit with the
natural-Kannada guard (only words it left in Kannada script that are English). Otherwise: back-translit, default list.
"""
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from kanglish_stt.lang import turn_language
from kanglish_stt.service.endpointer import Endpointer, EndpointerConfig, Segment
from kanglish_stt.service.frontend import CallerProfile, EchoFront, EchoGate, FrontendConfig, StreamAEC, active_level_db

ROOT = Path(__file__).resolve().parents[3]


@dataclass
class ServiceConfig:
    model: str = "sv1_D"      # STT v1 (configs/service.yaml sets it too)
    dtype: str = "float32"
    host: str = "127.0.0.1"
    port: int = 8091
    partial_interval: float = 0.0  # seconds of speech between partial results; 0 = finals only
    low_conf: float = 0.6
    postprocess: bool = True
    warmup_seconds: list[float] = field(default_factory=lambda: [1.0, 2.0, 4.0, 8.0])
    join_window: float = 1.0  # speech that starts within this many seconds (stream time) of the previous final
                              # also yields a joined final ("joined": true, both texts); originals still sent. 0 = off
    # turn end (2026-11-13, scripts/bench/turn_analyse.py): "silence" = a turn ends after endpointer.min_silence;
    # "candidate" = usable text after candidate_silence_ms ("final_candidate"), the end of the turn after
    # eot_fallback_ms of silence ("end_of_turn" + "final"); speech in between -> "candidate_cancelled"
    turn_mode: str = "silence"
    candidate_silence_ms: int = 100
    eot_fallback_ms: int = 450
    decode_budget_ms: int = 60       # the speculative decode starts at candidate_silence_ms - this (decode p90 ~56 ms)
    candidate_min_speech_ms: int = 0  # no candidate before this much speech in the turn (fewer cancellations)
    endpointer: EndpointerConfig = field(default_factory=EndpointerConfig)
    frontend: FrontendConfig = field(default_factory=FrontendConfig)   # noise front end, all off by default

    @classmethod
    def load(cls, path: Path | None = None, **override) -> "ServiceConfig":
        import yaml
        raw = {}
        if path is not None and Path(path).exists():
            raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        raw.update({k: v for k, v in override.items() if v is not None})
        ep = EndpointerConfig(**(raw.pop("endpointer", None) or {}))
        fe = FrontendConfig(**(raw.pop("frontend", None) or {}))
        unknown = set(raw) - set(cls.__dataclass_fields__)
        if unknown:
            raise ValueError(f"unknown service config keys: {sorted(unknown)}")
        return cls(endpointer=ep, frontend=fe, **raw)

    def public(self) -> dict:
        return asdict(self)


class Postprocessor:
    def __init__(self, enabled: bool, latin_english_model: bool):
        self.enabled, self.latin = enabled, latin_english_model
        self._bt = None

    def __call__(self, text: str) -> str:
        if not self.enabled or not text:
            return text
        from kanglish_stt.placefix import correct
        if self._bt is None:
            from kanglish_stt.backtranslit import NATURAL_KANNADA, BackTransliterator
            self._bt = BackTransliterator.from_config(natural_kannada=self.latin and NATURAL_KANNADA.exists())
        if self.latin:
            from kanglish_stt.unitfix import fix_units  # 2026-11-13: "two crows" -> "two crores" (after a number only)
            text = fix_units(correct(text)[0])[0]
        return self._bt.convert(text)[0]


LANG_KEYS = ("lang", "lang_confidence", "lang_shares", "other_script")   # kanglish_stt.lang


class StreamSession:
    """One call: feed raw PCM (any sample rate); get events. Model calls go through `run` (serialised by the app)."""

    def __init__(self, cfg: ServiceConfig, recognizer, post: Postprocessor, sample_rate: int, run=None,
                 slots: bool = False):
        self.cfg, self.rec, self.post, self.sr = cfg, recognizer, post, sample_rate
        self.slots, self.history = slots, []  # slots: add slots + review flags to every final (live demo UI)
        self.mode = cfg.turn_mode
        ep_cfg = cfg.endpointer
        if self.mode == "candidate":
            from dataclasses import replace as _replace  # the endpointer's own silence limit becomes the fallback
            ep_cfg = _replace(ep_cfg, min_silence=cfg.eot_fallback_ms / 1000)
        self.ep = Endpointer(sample_rate, ep_cfg)
        self.fe = cfg.frontend
        self.caller = CallerProfile()          # loudness gate (frontend)
        self.dropped: list[dict] = []          # turns the frontend dropped (reason, measurements)
        self.echo_gate = EchoGate(self.fe) if "gate" in self.fe.echo else None
        if self.echo_gate is not None:
            self.ep.gate = self.echo_gate.allow
        self.aec = StreamAEC(sample_rate) if "aec" in self.fe.echo else None  # echo canceller on the mic, before VAD
        if self.fe.aec_when_measured and not self.fe.barge_gate:
            raise ValueError("frontend: aec_when_measured needs barge_gate")
        self.front = EchoFront(self.fe, sample_rate) if self.fe.barge_gate else None   # barge-in gate (off by default)
        self.caller_ok = True
        if self.front is not None:
            self.ep.gate = lambda mic_db, ref_db, idle: self.caller_ok
        self.spec = None          # speculative decode at the pause onset (candidate mode)
        self.cand_sent = False
        self.run = run or (lambda f, *a: f(*a))
        self.n = 0
        self.cancels = 0          # candidates cancelled in the turn in progress (their words stay in this turn)
        self.since_partial = 0.0
        self.was_speech = False
        self.prev = None  # (stream seconds when the last final was sent, joined run: [final events])

    def _to16k(self, x: np.ndarray) -> np.ndarray:
        if self.sr == 16000:
            return x
        from kanglish_stt.audio import to_clean16k
        return to_clean16k(x, self.sr).astype(np.float32)

    # ------------------------------------------------------------ frontend: caller profile, dropped turns
    def enrol(self, audio: np.ndarray, source: str = "enrol") -> None:
        """Set the caller's level from known caller audio (the benchmark: another turn of the same speaker)."""
        self.caller.enrol(np.asarray(audio, np.float32), self.sr, self.fe, self._to16k, source)

    def _check(self, audio: np.ndarray, conf=None) -> tuple[str | None, dict]:
        if not self.fe.loudness_gate_db > 0 or not self.caller.enrolled:
            return None, {}
        c = float(np.mean(conf)) if conf else None
        return self.caller.check(audio, self.sr, self.fe, self._to16k, c)

    def _discard(self, seg: Segment, reason: str, info: dict, heard: str = "") -> list[dict]:
        """A turn the frontend dropped. The event says why, with the measurements and the words that were heard, so a
        client can show the turn as dropped instead of making it disappear."""
        if reason != "no words":   # self.dropped = frontend drops only (the bench's false-drop metric)
            self.dropped.append({"utterance": self.n, "reason": reason, **info,
                                 "start": round(seg.start / self.sr, 2), "end": round(seg.end / self.sr, 2)})
        self.n += 1
        self.since_partial, self.was_speech = 0.0, False
        self.spec, self.cand_sent, self.cancels = None, False, 0
        return [{"type": "turn_discarded", "utterance": self.n - 1, "reason": reason, "text": heard,
                 "gate_db": self.fe.loudness_gate_db or None, **info,
                 "start": round(seg.start / self.sr, 2), "end": round(seg.end / self.sr, 2)}]

    def _level(self, audio: np.ndarray) -> dict:
        lv = active_level_db(audio, self.sr)
        out = {"level_db": None if lv is None else round(lv, 1)}
        if self.caller.enrolled:
            out["caller_db"] = round(self.caller.level_db, 1)
        return out

    def _final(self, seg: Segment, raw=None, conf=None, ms=None, extra=None) -> list[dict]:
        if raw is not None and self.spec is not None and self.spec.get("reject"):
            return self._discard(seg, self.spec["reject"], self.spec.get("check") or {}, self.spec.get("heard", ""))
        if raw is None:
            t0 = time.perf_counter()
            raw, conf = self.run(self.rec.transcribe, self._to16k(seg.audio))
            ms = 1000 * (time.perf_counter() - t0)
            reason, info = self._check(seg.audio, conf)
            if reason:  # the client shows what was dropped, with the words heard
                return self._discard(seg, reason, info, self.post(raw))
        words = raw.split()
        low = [w for w, c in zip(words, conf or []) if c < self.cfg.low_conf]
        t1 = time.perf_counter()
        text = self.post(raw)
        post_ms = 1000 * (time.perf_counter() - t1)
        if not text.strip():  # noise / breath that got through the VAD: no turn (no empty bubble, no slots)
            return self._discard(seg, "no words", {**self._level(seg.audio), "raw": raw})
        # stream time from the end of speech (segment end minus its kept end_pad) to the moment the turn closed
        wait = (self.ep.pos - seg.end) / self.sr + self.cfg.endpointer.end_pad
        ev = {"type": "final", "utterance": self.n, "start": round(seg.start / self.sr, 2),
              "end": round(seg.end / self.sr, 2), "text": text, "raw": raw,
              "confidence": round(sum(conf) / len(conf), 3) if conf else None, "low_confidence_words": low,
              "forced_cut": seg.forced, "model_ms": round(ms, 1), "post_ms": round(post_ms, 1),
              "endpoint_wait_ms": round(1000 * max(0.0, wait), 1), "model": f"{self.rec.name} {self.rec.version}",
              "merged_pauses": self.cancels, **self._level(seg.audio), **turn_language(text)}
        ev.update(extra or {})
        if self.front is not None:
            ev["echo"] = self.front.info()
        if self.slots:
            self._add_slots(ev)
        if self.fe.loudness_gate_db > 0 and not self.caller.enrolled and \
                len(seg.audio) >= self.fe.enrol_min_s * self.sr:
            self.enrol(seg.audio, "first turn")  # live call: the first accepted turn is the caller
        elif self.caller.enrolled:
            self.caller.accepted(seg.audio, self.sr, self.fe, self._to16k)   # adaptive gate: follow the caller's level
        self.n += 1
        self.since_partial, self.was_speech = 0.0, False
        self.spec, self.cand_sent, self.cancels = None, False, 0
        return [ev] + self._join(ev)

    # ------------------------------------------------------------ candidate mode
    def _speculate(self) -> None:
        """At the first silent frame after speech: decode the turn so far (the text a candidate will carry)."""
        audio = self.ep.active_audio[:-self.ep.hop]
        t0 = time.perf_counter()
        raw, conf = self.run(self.rec.transcribe, self._to16k(audio))
        dec = 1000 * (time.perf_counter() - t0)
        text = heard = self.post(raw)
        t1 = time.perf_counter()
        reject, check = self.run(self._check, audio, conf)   # frontend loudness gate: counts as decode time
        dec += 1000 * (time.perf_counter() - t1)
        if reject:
            text = ""                                  # no candidate; the end of turn discards it
        self.spec = {"raw": raw, "conf": conf, "text": text, "heard": heard, "decode_ms": dec,
                     "reject": reject, "check": check,
                     "start_ms": self.ep.silence * self.ep.hop * 1000 / self.sr}

    def _end_of_turn(self, seg, reason: str, silence_ms: float, p=None) -> list[dict]:
        sp, s_ms = self.spec, self.cfg.candidate_silence_ms
        if sp is not None and sp.get("stale"):
            sp = None    # the speculative text missed sound after it (energy still heard it): decode the whole turn
        if seg.forced:
            # max-length cut: the segment is only the part up to the cut, while the speculative text (and its gate
            # check) covered all the audio up to the pause, past the cut. Reusing it repeated the next turn's words
            # and gated the wrong audio (owner's live session, 2026-11-17): decode and check the segment itself.
            sp = self.spec = None
            self.cand_sent = False
        eot = {"type": "end_of_turn", "utterance": self.n, "reason": reason, "silence_ms": round(silence_ms),
               "p_end": None if p is None else round(p, 3)}
        if sp is not None:  # the speculative text covers the whole turn: no second decode
            eot["eot_latency_ms"] = round(max(silence_ms, sp["start_ms"] + sp["decode_ms"]), 1)
            extra = {"stt_latency_ms": round(max(s_ms, sp["start_ms"] + sp["decode_ms"]), 1),
                     "eot_latency_ms": eot["eot_latency_ms"],
                     "end_of_turn": {k: eot[k] for k in ("reason", "p_end", "eot_latency_ms")}}
            out = self._final(seg, sp["raw"], sp["conf"], sp["decode_ms"], extra)
            if out[0]["type"] == "final":
                eot.update({k: out[0][k] for k in LANG_KEYS})
            return [eot] + out if out[0]["type"] == "final" else out
        out = self._final(seg)
        if out[0]["type"] != "final":
            return out  # turn_discarded: no end of turn either
        eot["eot_latency_ms"] = round(silence_ms + out[0]["model_ms"], 1)
        eot.update({k: out[0][k] for k in LANG_KEYS})
        out[0].update(eot_latency_ms=eot["eot_latency_ms"], stt_latency_ms=eot["eot_latency_ms"],
                      end_of_turn={k: eot[k] for k in ("reason", "p_end", "eot_latency_ms")})
        return [eot] + out

    def _turn_step(self) -> list[dict]:
        ep = self.ep
        if not ep.in_speech:
            return []
        if ep.silence == 0:  # speech (again)
            out = []
            if self.cand_sent:  # the speaker went on: the candidate's words stay in this turn (one final for all of it)
                self.cancels += 1
                out = [{"type": "candidate_cancelled", "utterance": self.n, "merged_into": self.n}]
            self.spec, self.cand_sent = None, False
            return out
        sil_ms = ep.silence * ep.hop * 1000 / self.sr
        if self.spec is not None and getattr(ep, "raw_silence", 1) == 0:
            self.spec["stale"] = True   # a pause only Silero hears: the audio still grows (a soft word), re-decode at the end
        if self.spec is None and sil_ms >= max(10, self.cfg.candidate_silence_ms - self.cfg.decode_budget_ms) and \
                ep.speech_frames * ep.hop * 1000 / self.sr >= self.cfg.candidate_min_speech_ms:
            self._speculate()   # not at every tiny gap between words: only once the pause can become a candidate
        out = []
        speech_ms = ep.speech_frames * ep.hop * 1000 / self.sr
        if not self.cand_sent and self.spec is not None and sil_ms >= self.cfg.candidate_silence_ms and \
                speech_ms >= self.cfg.candidate_min_speech_ms and self.spec["text"].strip():
            sp = self.spec
            words = sp["raw"].split()
            low = [w for w, c in zip(words, sp["conf"] or []) if c < self.cfg.low_conf]
            out.append({"type": "final_candidate", "utterance": self.n, "text": sp["text"], "raw": sp["raw"],
                        "confidence": round(sum(sp["conf"]) / len(sp["conf"]), 3) if sp["conf"] else None,
                        "low_confidence_words": low, "silence_ms": self.cfg.candidate_silence_ms,
                        "decode_ms": round(sp["decode_ms"], 1), "reused": False,
                        "stt_latency_ms": round(max(self.cfg.candidate_silence_ms, sp["start_ms"] + sp["decode_ms"]), 1),
                        **turn_language(sp["text"])})
            self.cand_sent = True
        return out

    def _add_slots(self, ev: dict) -> None:
        """Slots of this turn (kanglish_stt.slots) and review flags over the session so far (kanglish_stt.realcalls)."""
        from kanglish_stt.realcalls import RealCallsConfig, flag_turns
        from kanglish_stt.slots import SLOTS
        t0 = time.perf_counter()
        slots = {}
        for name, fn in SLOTS.items():
            try:
                v = fn(ev["text"]) if ev["text"] else None
            except Exception:  # noqa: BLE001  (a slot extractor must never break a stream)
                v = None
            slots[name] = sorted(v) if isinstance(v, (set, frozenset)) else v
        self.history.append({"side": "customer", "text": ev["text"], "confidence": ev["confidence"],
                             "low_confidence_words": ev["low_confidence_words"], "forced_cut": ev["forced_cut"],
                             "slots": slots})
        flag_turns(self.history, RealCallsConfig())
        ev.update(slots=slots, flags=self.history[-1]["flags"], slots_ms=round(1000 * (time.perf_counter() - t0), 1))

    def _join(self, ev: dict) -> list[dict]:
        """Turn joining: a pause just over the endpointer's silence can split one sentence into two finals. When
        the speaker starts again within join_window seconds of the previous final being sent (stream time, so
        chunking cannot change it), also send one final for the whole run so far; consumers that want whole turns
        use the joined one."""
        now = self.ep.pos / self.sr
        run = [ev]
        if self.prev and self.cfg.join_window > 0 and ev["start"] - self.prev[0] <= self.cfg.join_window:
            run = self.prev[1] + [ev]
        self.prev = (now, run)
        if len(run) < 2 or not ev["text"]:
            return []
        parts = [e for e in run if e["text"]]
        return [{"type": "final", "joined": True, "utterances": [e["utterance"] for e in run],
                 "start": run[0]["start"], "end": ev["end"], "text": " ".join(e["text"] for e in parts),
                 "raw": " ".join(e["raw"] for e in parts if e["raw"]), "model": ev["model"],
                 **turn_language(" ".join(e["text"] for e in parts))}]

    def set_agent_speaking(self, on: bool) -> None:
        """The orchestrator's "agent is playing" flag: the echo gate's fallback when no playback reference is sent."""
        if self.echo_gate is not None:
            self.echo_gate.agent_speaking = bool(on)

    def feed(self, samples: np.ndarray, ref: np.ndarray | None = None) -> list[dict]:
        """ref: the agent's playback, same clock and rate (frontend echo canceller / gate); None = agent silent."""
        if self.front is not None:
            return [e for blk in self.front.process(samples, ref) for e in self._feed_block(*blk)]
        if self.aec is not None:
            samples, ref = self.aec.process(np.asarray(samples, np.float32), ref)
            if self.echo_gate is None:
                ref = None
        return self._feed(samples, ref)

    def _feed_block(self, mic: np.ndarray, ok: bool) -> list[dict]:
        self.caller_ok = ok
        return self._feed(mic, None)

    def _feed(self, samples: np.ndarray, ref: np.ndarray | None) -> list[dict]:
        if self.mode == "candidate":  # frame by frame: the candidate and the detector act on every 10 ms of silence
            events, hop = [], self.ep.hop
            for i in range(0, len(samples), hop):
                chunk = samples[i:i + hop]
                for seg in self.ep.feed(chunk, None if ref is None else ref[i:i + hop]):  # fallback silence (or the max-length cut) closed the turn
                    sil = 0 if seg.forced else self.cfg.eot_fallback_ms if seg.reason == "silence" else                         1000 * self.cfg.endpointer.long_pause_s
                    events += self._end_of_turn(seg, "max_length" if seg.forced else seg.reason, sil)
                events += self._too_short()
                events += self._turn_step()
                events += self._speech_and_partials(len(chunk))
            return events
        events = []
        segs = self.ep.feed(samples, ref)
        for seg in segs:
            events += self._final(seg)
        return events + self._too_short() + self._speech_and_partials(len(samples))

    def _too_short(self) -> list[dict]:
        """A turn that opened (speech_start sent) but closed shorter than endpointer.min_speech (a click, a cough):
        the endpointer drops it without a segment. Tell the client, so its "speaking..." bubble does not linger."""
        if not self.was_speech or self.ep.in_speech:
            return []
        self.since_partial, self.was_speech = 0.0, False
        self.spec, self.cand_sent, self.cancels = None, False, 0
        # its number is used up, as in _discard (2026-12-01: the next turn reused it and the gateway merged both turns)
        self.n += 1
        return [{"type": "turn_discarded", "utterance": self.n - 1, "reason": "too short", "text": ""}]

    def _speech_and_partials(self, n: int) -> list[dict]:
        events = []
        if self.ep.in_speech:
            if not self.was_speech:
                self.was_speech = True
                events.append({"type": "speech_start", "utterance": self.n,
                               "start": round(self.ep.utt_start / self.sr, 2)})
            self.since_partial += n / self.sr
            if self.cfg.partial_interval > 0 and self.since_partial >= self.cfg.partial_interval and \
                    not (self.mode == "candidate" and self.ep.silence > 0):  # no partials during a pause
                self.since_partial = 0.0
                audio = self.ep.active_audio
                text, _ = self.run(self.rec.transcribe, self._to16k(audio))
                events.append({"type": "partial", "utterance": self.n, "text": self.post(text),
                               "audio_seconds": round(len(audio) / self.sr, 2)})
        return events

    def close(self) -> list[dict]:
        try:
            before = [e for blk in self.front.flush() for e in self._feed_block(*blk)] if self.front is not None else []
            return before + self._close()
        finally:
            self.release()

    def _close(self) -> list[dict]:
        if self.mode == "candidate":
            sil = self.ep.silence * self.ep.hop * 1000 / self.sr
            return [e for s in self.ep.flush() for e in self._end_of_turn(s, "stream_end", sil)]
        return [e for s in self.ep.flush() for e in self._final(s)]

    def release(self) -> None:
        """Free per-session state outside this process (the echo canceller in the AEC worker, .venv-ns)."""
        if self.aec is not None:
            self.aec.close()
            self.aec = None
        if self.front is not None:
            self.front.close()


def pcm16_to_float(b: bytes) -> np.ndarray:
    if len(b) % 2:
        raise ValueError("PCM16 frames must have an even number of bytes")
    return np.frombuffer(b, dtype="<i2").astype(np.float32) / 32768.0
