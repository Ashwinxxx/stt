"""Streaming energy endpointer: decides, frame by frame, where utterances start and end in live audio.

The offline VAD (kanglish_stt.vad.split) sets its threshold from the whole recording; a live call has no "whole".
Here the noise floor adapts as audio arrives (it follows quiet frames quickly and loud frames very slowly), and a
frame is speech when it is min_rise_db above that floor. An utterance:
  starts  after start_frames consecutive speech frames (the pre_roll before it is kept)
  ends    after min_silence seconds without speech (end_pad of the trailing silence is kept)
  is cut  at max_utterance seconds, at the quietest frame of its second half (latency: sv1_A needs ~10 ms of GPU
          time per second of audio, so 8 s keeps every utterance under ~100 ms; measured 2026-11-05)
Works at any sample rate (frames are 25 ms every 10 ms). Pure numpy, no model.

vad: "silero" (2026-11-13) decides speech with Silero VAD (MIT, ONNX on the CPU, kanglish_stt.service.vad_models)
instead of the energy rise: noise-robust (room noise, Bluetooth headsets whose noise gate leaves near-digital silence
that pulls an energy floor down). Hysteresis: speech starts at p >= silero_start, continues while p >= silero_end.
Silero sees the same 10 ms steps (one probability per 32 ms, held in between). An utterance whose mean Silero
probability over its speech frames is below min_vad_conf is dropped as noise / breath (with min_speech).

END of speech (2026-11-18, phone / loudspeaker calls: comfort noise and line hiss dip to near digital silence, the
tracking floor locks onto the dips and the noise itself reads as speech, so turns never end). Three switches act
only INSIDE an utterance; the start rule is unchanged (no clipped first words):
  end_floor  track (old) | noise: a frame continues the utterance only above max(floor, noise) + min_rise_db, where
             noise = the noise_pct-th percentile of the frame levels of the last noise_window seconds (sits at the
             background, not under its dips)
  end_vad    energy (old) | silero: a frame continues the utterance only if Silero also hears speech (p >= silero_end)
  long_pause_s / long_pause_db   the utterance ends after long_pause_s in which nothing came within long_pause_db of
             this speaker's level (80th percentile of the utterance's frame levels; start_frames loud frames in a row
             reset it), whatever the floor says: a pause filled with background cannot merge forever; 0 = off
"""
from collections import deque
from dataclasses import dataclass

import numpy as np


@dataclass
class EndpointerConfig:
    min_rise_db: float = 10.0
    start_frames: int = 3          # 30 ms of speech to open an utterance
    min_silence: float = 0.5       # seconds of silence that close it
    min_speech: float = 0.25       # shorter utterances are dropped (clicks)
    max_utterance: float = 8.0
    pre_roll: float = 0.2
    end_pad: float = 0.2
    floor_init_db: float = -60.0
    floor_down: float = 0.5        # floor follows quieter frames with this weight
    floor_up: float = 0.002        # and louder frames with this one (speech barely moves it)
    vad: str = "energy"            # energy | silero | hybrid (energy rise AND Silero: energy timing, Silero vetoes noise)
    silero_start: float = 0.5
    silero_end: float = 0.35
    min_vad_conf: float = 0.0      # silero: mean speech probability an utterance needs (0 = off)
    floor_mode: str = "track"      # track: follow quieter frames (floor_down / floor_up) | percentile: the floor_pct-th
    floor_window: float = 3.0      # percentile of the last floor_window seconds of frame levels (steady room noise:
    floor_pct: float = 20.0        # the floor sits AT the noise, not under its quietest dips)
    end_floor: str = "track"       # track | noise (see the module doc: end of speech only)
    noise_window: float = 4.0
    noise_pct: float = 35.0
    end_vad: str = "energy"        # energy | silero (Silero confirms continuation inside an utterance)
    end_vad_p: float = 0.35        # silero: a frame is a pause when p < end_vad_p
    end_vad_min_heard: float = 0.3  # silero's pause is trusted if it heard >= this share of the utterance's
                                   # energy-speech frames (a channel Silero is deaf to falls back to energy + long pause)
    end_vad_bg_db: float = 15.0    # ... or if the utterance is not end_vad_bg_db louder than the background between
                                   # turns (75th percentile of recent idle frames): a "turn" of comfort noise / hiss
    end_vad_silence: float = 0.7   # a pause only Silero hears (energy still says speech) ends the turn after this long
                                   # (min_silence when both agree): soft speech is not cut at 450 ms (clean WER)
    long_pause_s: float = 0.0      # 0 = off
    long_pause_db: float = 25.0


@dataclass
class Segment:
    start: int  # sample index in the stream
    end: int
    audio: np.ndarray
    forced: bool  # cut at max_utterance (the speaker had not paused)
    reason: str = "silence"   # silence | long_pause | max_length


class Endpointer:
    def __init__(self, sr: int, cfg: EndpointerConfig | None = None):
        self.sr, self.cfg = sr, cfg or EndpointerConfig()
        self.frame, self.hop = int(0.025 * sr), int(0.010 * sr)
        self.floor = self.cfg.floor_init_db
        self.buf = np.zeros(0, dtype=np.float32)  # samples not yet framed
        self.pos = 0                              # stream index of buf[0]
        keep = int((self.cfg.pre_roll + 0.05) * sr)
        self.history = deque(maxlen=max(keep, self.frame))  # recent samples for the pre-roll
        self.in_speech = False
        self.run = 0          # consecutive speech frames while idle
        self.silence = 0      # frames since the last speech frame inside an utterance
        self.speech_frames = 0  # speech frames in the open utterance (min_speech)
        self.utt: list[np.ndarray] = []
        self.utt_db: list[float] = []
        self.utt_start = 0
        self.silero, self.vprob, self.utt_vp = None, 0.0, []
        self.levels = deque(maxlen=max(10, int(self.cfg.floor_window / 0.010)))
        self.nlevels = deque(maxlen=max(10, int(self.cfg.noise_window / 0.010)))   # end_floor "noise"
        self.noise = self.cfg.floor_init_db
        self.quiet, self.loud = 0, 0           # long-pause rule: frames since speaker-level sound; loud-frame run
        self.utt_energy, self.utt_heard = 0, 0  # end_vad silero: energy-speech frames / of them, frames Silero heard
        self.veto = 0                          # frames of the current pause that only Silero calls a pause
        self.raw_silence = 0                   # frames since the energy rule last heard sound (trim only these)
        self.idle = deque(maxlen=1000)         # levels of idle frames (between turns): the background
        self.gate = None          # frontend echo gate: gate(mic_db, ref_db, idle) -> bool (None = off)
        self.rbuf = np.zeros(0, dtype=np.float32)
        if self.cfg.vad in ("silero", "hybrid") or self.cfg.end_vad == "silero":
            from kanglish_stt.service.vad_models import SileroVAD
            self.silero_sr = sr if sr in (8000, 16000) else 16000   # other rates (file API): resampled for Silero
            self.silero = SileroVAD(self.silero_sr)

    @property
    def active_audio(self) -> np.ndarray:
        """The utterance so far (for partial results), empty when idle."""
        return np.concatenate(self.utt) if self.in_speech and self.utt else np.zeros(0, dtype=np.float32)

    def feed(self, samples: np.ndarray, ref: np.ndarray | None = None) -> list[Segment]:
        """ref: the agent's playback on the same clock (frontend echo gate), or None."""
        out = []
        self.buf = np.concatenate([self.buf, np.asarray(samples, dtype=np.float32)])
        if self.gate is not None:
            r = np.zeros(len(samples), np.float32) if ref is None else np.asarray(ref, np.float32)[:len(samples)]
            self.rbuf = np.concatenate([self.rbuf, np.pad(r, (0, len(samples) - len(r)))])
        while len(self.buf) >= self.frame:
            hop = self.buf[:self.hop]
            db = float(10 * np.log10(np.mean(self.buf[:self.frame].astype(np.float64) ** 2) + 1e-10))
            ref_db = None
            if self.gate is not None:
                ref_db = float(10 * np.log10(np.mean(self.rbuf[:self.frame].astype(np.float64) ** 2) + 1e-10))
                self.rbuf = self.rbuf[self.hop:]
            seg = self._step(hop, db, ref_db)
            if seg is not None:
                out.append(seg)
            self.buf = self.buf[self.hop:]
            self.pos += self.hop
        return out

    def flush(self) -> list[Segment]:
        """End of stream: close an open utterance."""
        if self.in_speech:
            if len(self.buf):
                self.utt.append(self.buf.copy())
            seg = self._close(forced=False, trailing=self.silence)
            return [seg] if seg else []
        return []

    def _step(self, hop: np.ndarray, db: float, ref_db: float | None = None) -> Segment | None:
        c = self.cfg
        if self.silero is not None and c.vad in ("silero", "hybrid"):
            probs = self._silero_feed(hop)
            if probs:
                self.vprob = probs[-1]
            speech = self.vprob >= (c.silero_end if self.in_speech else c.silero_start)
            if c.vad == "hybrid":  # the energy rise sets the timing (a pause starts as soon as either hears silence)
                speech = speech and db > self.floor + c.min_rise_db
        else:
            speech = db > self.floor + c.min_rise_db
        if c.vad == "energy" and self.silero is not None:   # end_vad silero: keep Silero's state current every frame
            probs = self._silero_feed(hop)
            if probs:
                self.vprob = probs[-1]
        if c.end_floor == "noise":
            self.nlevels.append(db)
            if len(self.nlevels) >= 50:
                self.noise = float(np.percentile(self.nlevels, c.noise_pct))
        raw_speech = speech             # before the end-of-speech checks: counts speech for min_speech / long pause
        if self.in_speech and speech:   # end of speech only: the start rule above is unchanged
            if c.end_floor == "noise" and db <= max(self.floor, self.noise) + c.min_rise_db:
                speech = False
            if c.end_vad == "silero" and self.vprob < c.end_vad_p and self._trust_silero(db):
                speech = False          # Silero hears a pause (and it hears this speaker, or this is background)
        if self.gate is not None and speech:  # agent playing: only speech clearly above its echo counts
            speech = self.gate(db, ref_db, not self.in_speech)
        if c.floor_mode == "percentile":
            self.levels.append(db)
            self.floor = float(np.percentile(self.levels, c.floor_pct)) if len(self.levels) >= 20 else min(self.floor, db)
        else:
            w = c.floor_down if db < self.floor else c.floor_up
            self.floor += w * (db - self.floor)
        if not self.in_speech:
            self.idle.append(db)
            self.history.extend(hop)
            self.run = self.run + 1 if speech else 0
            if self.run >= c.start_frames:
                self.in_speech, self.silence, self.speech_frames = True, 0, self.run
                pre = np.array(self.history, dtype=np.float32)[-int(c.pre_roll * self.sr) - self.run * self.hop:]
                self.utt, self.utt_db = [pre], [db] * max(1, len(pre) // self.hop)
                self.utt_vp = [self.vprob] * self.run
                self.utt_start = self.pos + self.hop - len(pre)
                self.history.clear()
                self.quiet, self.loud, self.veto, self.raw_silence = 0, 0, 0, 0
                self.utt_energy, self.utt_heard = self.run, sum(1 for _ in range(self.run) if self.vprob >= c.silero_start)
            return None
        self.utt.append(hop.copy())
        self.utt_db.append(db)
        self.silence = 0 if speech else self.silence + 1
        self.veto = 0 if speech else self.veto + (raw_speech and not speech)   # pause frames only Silero calls pause
        self.raw_silence = 0 if raw_speech else self.raw_silence + 1
        self.speech_frames += raw_speech   # Silero may end a pause sooner, but never makes real speech "too short"
        self.utt_energy += raw_speech
        self.utt_heard += raw_speech and self.vprob >= c.silero_start
        if speech:
            self.utt_vp.append(self.vprob)
        if c.long_pause_s > 0:   # speaker-relative pause: independent of the floor (comfort noise cannot hold a turn)
            level = float(np.percentile(self.utt_db, 80))
            self.loud = self.loud + 1 if (raw_speech and db >= level - c.long_pause_db) else 0
            self.quiet = 0 if self.loud >= c.start_frames else self.quiet + 1
            silero_hears = c.end_vad == "silero" and self.vprob >= c.end_vad_p   # soft speech trailing off: wait
            if self.quiet * self.hop >= c.long_pause_s * self.sr and not silero_hears and \
                    self.speech_frames * self.hop >= c.min_speech * self.sr and self.silence < self.quiet:
                seg = self._close(forced=False, trailing=min(self.quiet, self.raw_silence))   # keep soft last words
                if seg is not None:
                    seg.reason = "long_pause"
                return seg
        # 700 ms only while the energy rule still hears sound in the pause; once energy is silent for min_silence too,
        # the turn ends as before (a clip's room-noise tail must not delay every turn end)
        only_silero = self.veto and self.raw_silence * self.hop < c.min_silence * self.sr
        need = max(c.min_silence, c.end_vad_silence) if only_silero else c.min_silence
        if self.silence * self.hop >= need * self.sr:
            # trim only the trailing frames the energy rule also calls silent: a soft last word that only Silero
            # missed stays in the audio (== self.silence when Silero is not used)
            return self._close(forced=False, trailing=min(self.silence, self.raw_silence))
        if sum(len(a) for a in self.utt) >= c.max_utterance * self.sr:
            return self._cut()
        return None

    def _silero_feed(self, hop: np.ndarray) -> list[float]:
        if self.silero_sr == self.sr:
            return self.silero.feed(hop)
        n = max(1, round(len(hop) * self.silero_sr / self.sr))
        return self.silero.feed(np.interp(np.linspace(0, len(hop) - 1, n), np.arange(len(hop)), hop).astype(np.float32))

    def _trust_silero(self, db: float) -> bool:
        """May Silero's "pause" end this utterance at this frame?"""
        c = self.cfg
        if self.utt_heard >= c.end_vad_min_heard * max(1, self.utt_energy):
            return True                      # Silero has been hearing this speaker
        if len(self.idle) < 30 or not self.utt_db:
            return False
        bg = float(np.percentile(self.idle, 75))   # the noise itself, not its dips (comfort noise drops to ~-80 dB)
        # a background-level "turn" (comfort noise, hiss) - but never on a frame well above the background: that is
        # sound Silero cannot hear (speech starting inside a background turn, a distorted loudspeaker voice)
        return float(np.percentile(self.utt_db, 80)) < bg + c.end_vad_bg_db and db < bg + c.end_vad_bg_db

    def _close(self, forced: bool, trailing: int) -> Segment | None:
        audio = np.concatenate(self.utt)
        drop = max(0, trailing * self.hop - int(self.cfg.end_pad * self.sr))
        if drop:
            audio = audio[:len(audio) - drop]
        start, speech = self.utt_start, self.speech_frames
        conf = float(np.mean(self.utt_vp)) if self.utt_vp else 1.0
        self.in_speech, self.run, self.utt, self.utt_db, self.speech_frames, self.utt_vp = False, 0, [], [], 0, []
        if speech * self.hop < self.cfg.min_speech * self.sr:
            return None
        if self.silero is not None and conf < self.cfg.min_vad_conf:  # noise or breath, not speech
            return None
        return Segment(start, start + len(audio), audio, forced)

    def _cut(self) -> Segment:
        """Utterance at max length: cut at the quietest frame of its second half; the rest starts the next one."""
        audio = np.concatenate(self.utt)
        dbs = np.asarray(self.utt_db)
        half = len(dbs) // 2
        k = half + int(np.argmin(dbs[half:])) if len(dbs) > half else len(dbs)
        cut = min(len(audio), max(self.hop, len(audio) - (len(dbs) - k) * self.hop))
        seg = Segment(self.utt_start, self.utt_start + cut, audio[:cut], True, "max_length")
        rest = audio[cut:]
        self.utt, self.utt_db = ([rest] if len(rest) else []), list(dbs[k:])
        self.utt_start += cut
        self.silence, self.speech_frames = 0, len(self.utt_db)  # the remainder is mid-speech
        return seg
