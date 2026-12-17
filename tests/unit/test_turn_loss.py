"""No spoken words may disappear silently (owner, 2026-11-17: partials shown, then the sentence vanished).

Every word must end up in a final, or in a turn_discarded event that carries the words and the reason (the UI
shows it greyed). A fake recogniser hears tones as words, so the tests check the words of each part of the audio.
"""
import json
import sys
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from kanglish_stt.service.frontend import FrontendConfig  # noqa: E402
from kanglish_stt.service.pipeline import Postprocessor, ServiceConfig, StreamSession  # noqa: E402

SR = 16000
WORDS = {400: "ನಂಗೆ", 700: "loan", 1000: "beku", 1300: "two", 1600: "crore"}


@dataclass
class ToneWords:
    """Hears each tone (100 ms frames, dominant frequency) as a word; a gap or a new tone starts the next word."""
    name: str = "tones"
    version: str = "0"
    writes_latin_english: bool = True
    conf: float = 0.9
    min_rms: float = 0.003   # quieter 100 ms frames are not heard as words

    def transcribe(self, audio16k):
        x = np.asarray(audio16k, np.float64)
        n = 1600
        out, last = [], None
        for i in range(0, len(x) - n + 1, n):
            f = x[i:i + n]
            if np.sqrt(np.mean(f ** 2)) < self.min_rms:
                last = None
                continue
            hz = np.argmax(np.abs(np.fft.rfft(f * np.hanning(n)))) * SR / n
            w = WORDS.get(min(WORDS, key=lambda k: abs(k - hz)))
            if w != last:
                out.append(w)
            last = w
        return " ".join(out), [self.conf] * len(out)


def audio(parts, seed=0):
    """parts: [(seconds, hz or None, gain_db)] -> float32 at 16 kHz (tone = a word, None = silence)."""
    rng = np.random.default_rng(seed)
    out = []
    for secs, hz, gain in parts:
        n = int(secs * SR)
        x = 0.0005 * rng.standard_normal(n)
        if hz:
            t = np.arange(n) / SR
            x += 0.3 * 10 ** (gain / 20) * np.sin(2 * np.pi * hz * t)
        out.append(x)
    return np.concatenate(out).astype(np.float32)


def run(x, gate_db=0.0, max_utt=8.0, mode="first_turn", conf=0.9, keep_conf=0.0):
    cfg = ServiceConfig(model="fake", postprocess=False, warmup_seconds=[0.5], turn_mode="candidate",
                        candidate_silence_ms=100, eot_fallback_ms=450, join_window=0.0,
                        partial_interval=0.3)
    cfg = replace(cfg, frontend=FrontendConfig(loudness_gate_db=gate_db, loudness_gate_mode=mode,
                                                  gate_keep_conf=keep_conf),
                  endpointer=replace(cfg.endpointer, max_utterance=max_utt))
    s = StreamSession(cfg, ToneWords(conf=conf), Postprocessor(False, True), SR, slots=False)
    ev = []
    for i in range(0, len(x), 320):     # 20 ms frames, as the browser sends them
        ev += s.feed(x[i:i + 320])
    return ev + s.close()


def finals(ev):
    return [e for e in ev if e["type"] == "final" and not e.get("joined")]


def all_words(ev):
    """Every word the service reported: in finals and in dropped turns."""
    return " ".join(e.get("text", "") for e in ev if e["type"] in ("final", "turn_discarded") and not e.get("joined")).split()


def test_cancelled_candidate_is_merged_into_the_final():
    x = audio([(0.5, None, 0), (0.8, 400, 0), (0.25, None, 0), (0.8, 700, 0), (1.0, None, 0)])
    ev = run(x)
    kinds = [e["type"] for e in ev if e["type"] in ("final_candidate", "candidate_cancelled", "final", "turn_discarded")]
    assert kinds == ["final_candidate", "candidate_cancelled", "final_candidate", "final"]
    cancelled = next(e for e in ev if e["type"] == "candidate_cancelled")
    (fin,) = finals(ev)
    assert cancelled["merged_into"] == fin["utterance"]
    assert fin["text"] == "ನಂಗೆ loan"            # the words before the pause are in the final
    assert fin["merged_pauses"] == 1


def test_several_pauses_all_merge():
    x = audio([(0.5, None, 0), (0.6, 400, 0), (0.25, None, 0), (0.6, 700, 0), (0.3, None, 0), (0.6, 1000, 0),
               (1.0, None, 0)])
    (fin,) = finals(run(x))
    assert fin["text"] == "ನಂಗೆ loan beku" and fin["merged_pauses"] == 2


def test_partials_words_reach_the_final():
    """Whatever the partials showed must be in the final (no 'empty final replacing the partial')."""
    x = audio([(0.5, None, 0), (0.7, 1300, 0), (0.2, None, 0), (0.7, 1600, 0), (1.0, None, 0)])
    ev = run(x)
    seen = {w for e in ev if e["type"] == "partial" for w in e["text"].split()}
    assert seen and seen <= set(" ".join(f["text"] for f in finals(ev)).split())


def test_max_length_cut_loses_no_words():
    x = audio([(0.3, None, 0)] + [(1.0, hz, 0) for hz in (400, 700, 1000, 1300, 1600, 400, 700, 1000, 1300, 1600)]
              + [(1.0, None, 0)])
    ev = run(x, max_utt=4.0)
    fs = finals(ev)
    assert len(fs) >= 2 and any(f["forced_cut"] for f in fs)
    got = " ".join(f["text"] for f in fs).split()
    # the cut may split one word across two turns (heard twice) but never drops one
    for w in ["ನಂಗೆ", "loan", "beku", "two", "crore"]:
        assert w in got


def test_gate_off_keeps_a_quiet_turn():
    x = audio([(0.5, None, 0), (1.2, 400, 0), (1.0, None, 0), (1.2, 700, -20), (1.0, None, 0)])
    assert [f["text"] for f in finals(run(x, gate_db=0))] == ["ನಂಗೆ", "loan"]


def test_gate_drop_is_reported_with_words_and_levels():
    """A turn the gate drops is never silent: turn_discarded carries the words heard, the levels and the gate."""
    x = audio([(0.5, None, 0), (1.2, 400, 0), (1.0, None, 0), (1.2, 700, -15), (1.0, None, 0)])
    ev = run(x, gate_db=10)
    assert [f["text"] for f in finals(ev)] == ["ನಂಗೆ"]
    (d,) = [e for e in ev if e["type"] == "turn_discarded"]
    assert d["reason"] == "quieter than the caller" and d["text"] == "loan" and d["gate_db"] == 10
    assert d["caller_db"] - d["level_db"] == pytest.approx(15, abs=1.0)
    assert all_words(ev) == ["ನಂಗೆ", "loan"]     # nothing vanished: every word is in a final or a dropped turn


def test_gate_keeps_a_turn_within_the_limit():
    x = audio([(0.5, None, 0), (1.2, 400, 0), (1.0, None, 0), (1.2, 700, -6), (1.0, None, 0)])
    ev = run(x, gate_db=10)
    assert [f["text"] for f in finals(ev)] == ["ನಂಗೆ", "loan"]
    assert finals(ev)[1]["caller_db"] - finals(ev)[1]["level_db"] == pytest.approx(6, abs=1.0)


def test_finals_carry_their_level():
    ev = run(audio([(0.5, None, 0), (1.0, 400, -10), (1.0, None, 0)]))
    (fin,) = finals(ev)
    assert fin["level_db"] == pytest.approx(20 * np.log10(0.3 / np.sqrt(2)) - 10, abs=1.0)


def test_debug_recording_saves_audio_and_events(tmp_path):
    from fastapi.testclient import TestClient

    from kanglish_stt.service.app import create_app
    cfg = ServiceConfig(model="fake", postprocess=False, warmup_seconds=[0.5], turn_mode="candidate",
                        candidate_silence_ms=100, eot_fallback_ms=450, join_window=0.0)
    from kanglish_stt.realcalls import RealCallsConfig
    c = TestClient(create_app(cfg, recognizer=ToneWords(), real_calls=RealCallsConfig(enabled=False),
                              debug_dir=tmp_path))
    x = audio([(0.5, None, 0), (1.0, 400, 0), (1.0, None, 0)])
    pcm = (x * 32767).astype("<i2").tobytes()
    with c.websocket_connect("/v1/stream?sample_rate=16000") as ws:
        assert ws.receive_json()["type"] == "ready"
        for i in range(0, len(pcm), 640):
            ws.send_bytes(pcm[i:i + 640])
        ws.send_text("end")
        while ws.receive_json()["type"] != "end":
            pass
    (d,) = list(tmp_path.iterdir())
    import wave
    with wave.open(str(d / "audio.wav")) as w:
        assert w.getframerate() == 16000 and w.getnframes() == len(x)
    evs = [json.loads(line)["ev"]["type"] for line in (d / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    assert evs[0] == "ready" and "final" in evs and evs[-1] == "end"
    assert json.loads((d / "meta.json").read_text(encoding="utf-8"))["settings"]["frontend"] is not None


# ---------------------------------------------------------------- adaptive gate (owner's live session, 2026-11-17)
def _call(levels, gap=1.0):
    """One call: a turn per level (dB vs a 0 dB caller), each a different word, silence between turns."""
    hz = [400, 700, 1000, 1300, 1600, 400, 700]
    parts = [(0.5, None, 0)]
    for i, g in enumerate(levels):
        parts += [(1.2, hz[i % len(hz)], g), (gap, None, 0)]
    return audio(parts)


def test_old_gate_drops_a_caller_after_a_loud_first_turn():
    """The live symptom: a loud first turn, then the same caller 12 dB lower -> the first-turn gate drops them."""
    ev = run(_call([0, -4, -12, -12, -12]), gate_db=10)
    assert len(finals(ev)) == 2 and len([e for e in ev if e["type"] == "turn_discarded"]) == 3


def test_adaptive_gate_follows_the_caller():
    ev = run(_call([0, -4, -12, -12, -12]), gate_db=10, mode="adaptive")
    assert len(finals(ev)) == 5 and not [e for e in ev if e["type"] == "turn_discarded"]
    assert finals(ev)[-1]["caller_db"] < finals(ev)[1]["caller_db"]       # the enrolled level moved down


def test_adaptive_gate_still_drops_clear_background():
    ev = run(_call([0, -2, 0, -1, -30]), gate_db=10, mode="adaptive")
    d = [e for e in ev if e["type"] == "turn_discarded"]
    assert len(finals(ev)) == 4 and len(d) == 1 and d[0]["text"]          # dropped, but with its words shown


def test_adaptive_gate_keeps_quiet_confident_speech_and_drops_quiet_unsure_speech():
    """Between the margin and margin + gate_sure_db: kept when the model is confident, dropped when not."""
    kept = run(_call([0, 0, 0, -15]), gate_db=10, mode="adaptive", conf=0.9, keep_conf=0.8)
    assert len(finals(kept)) == 4
    dropped = run(_call([0, 0, 0, -15]), gate_db=10, mode="adaptive", conf=0.5, keep_conf=0.8)
    assert len(finals(dropped)) == 3
    (d,) = [e for e in dropped if e["type"] == "turn_discarded"]
    assert d["confidence"] == 0.5 and d["margin_db"] == 10
    off = run(_call([0, 0, 0, -15]), gate_db=10, mode="adaptive", conf=0.9)    # default: no confidence zone
    assert len(finals(off)) == 3


def test_adaptive_gate_warm_up_margin():
    """Until 3 caller levels are known the margin is wider (+6 dB): an early quieter turn is kept."""
    ev = run(_call([0, -14]), gate_db=10, mode="adaptive", conf=0.5)
    assert len(finals(ev)) == 2


def test_max_length_cut_decodes_its_own_audio():
    """A max-length cut during a pause must not reuse the speculative text (it covers audio past the cut)."""
    cfg = ServiceConfig(model="fake", postprocess=False, warmup_seconds=[0.5], turn_mode="candidate",
                        candidate_silence_ms=100, eot_fallback_ms=450, join_window=0.0)
    s = StreamSession(cfg, ToneWords(), Postprocessor(False, True), SR)
    from kanglish_stt.service.endpointer import Segment
    seg_audio = audio([(1.0, 400, 0)])
    s.spec = {"raw": "ನಂಗೆ loan beku", "conf": [0.9] * 3, "text": "ನಂಗೆ loan beku", "heard": "ನಂಗೆ loan beku",
              "decode_ms": 5.0, "reject": None, "check": {}, "start_ms": 100.0}
    s.cand_sent = True
    out = s._end_of_turn(Segment(0, len(seg_audio), seg_audio, True), "max_length", 0)
    fin = next(e for e in out if e["type"] == "final")
    assert fin["text"] == "ನಂಗೆ" and fin["forced_cut"]


def test_a_too_short_sound_closes_its_turn():
    """A click shorter than min_speech opens a turn (speech_start) and is dropped by the endpointer: the client gets
    turn_discarded 'too short' so nothing is left open, and real turns after it are unaffected."""
    ev = run(audio([(0.5, None, 0), (0.12, 400, 0), (1.0, None, 0), (1.0, 700, 0), (1.0, None, 0)]))
    starts = [e for e in ev if e["type"] == "speech_start"]
    closes = [e for e in ev if e["type"] in ("final", "turn_discarded") and not e.get("joined")]
    assert len(starts) == len(closes) == 2
    assert closes[0]["type"] == "turn_discarded" and closes[0]["reason"] == "too short"
    assert [f["text"] for f in finals(ev)] == ["loan"]
    assert [e["utterance"] for e in starts] == [e["utterance"] for e in closes] == [0, 1]


def test_too_short_speech_in_the_first_frames_uses_up_its_utterance_number():
    """2026-12-01 gateway check: a first clip arrived cut to its last ~80 ms, right at the stream start. The STT sent
    speech_start 0 + turn_discarded 'too short' 0, and the next real turn was utterance 0 again, so the gateway merged
    both turns into one (the first clip seemed to have no turn at all). Every turn needs its own number."""
    ev = run(audio([(0.12, 400, 0), (1.0, None, 0), (1.0, 700, 0), (1.0, None, 0), (1.0, 1300, 0), (1.0, None, 0)]))
    starts = [e for e in ev if e["type"] == "speech_start"]
    assert starts[0]["start"] == 0.0                         # speech in the very first frames opens a turn
    closes = [e for e in ev if e["type"] in ("final", "turn_discarded") and not e.get("joined")]
    assert [(e["type"], e["utterance"]) for e in closes] == [("turn_discarded", 0), ("final", 1), ("final", 2)]
    assert [e["utterance"] for e in starts] == [0, 1, 2]
    after = ev[ev.index(closes[0]) + 1:]                      # nothing after the discard carries its number
    assert all(e.get("utterance") != 0 for e in after if not e.get("joined"))


def test_real_speech_in_the_first_frames_is_a_turn():
    """Speech from the first frame of a stream (no silence before it): the floor starts at floor_init_db and must
    not absorb it."""
    ev = run(audio([(1.0, 700, 0), (1.0, None, 0)]))
    assert [e["start"] for e in ev if e["type"] == "speech_start"] == [0.0]
    assert [(f["utterance"], f["text"]) for f in finals(ev)] == [(0, "loan")]


# ---------------------------------------------------------------- end of turn on phone audio (2026-11-18)
def _comfort(n, level_db=-55.0, seed=1):
    """Phone comfort noise: 20-160 ms blocks, level +-6 dB, ~25% near digital silence (the dips that pull an
    energy floor down so the noise itself reads as speech)."""
    rng = np.random.default_rng(seed)
    y, k = np.zeros(n, np.float32), 0
    while k < n:
        m = int(SR * rng.uniform(0.02, 0.16))
        lv = -90.0 if rng.random() < 0.25 else level_db + rng.uniform(-6, 6)
        y[k:k + m] = rng.standard_normal(min(m, n - k)) * 10 ** (lv / 20)
        k += m
    return y


def _run_ep(x, **ep):
    cfg = ServiceConfig(model="fake", postprocess=False, warmup_seconds=[0.5], turn_mode="candidate",
                        candidate_silence_ms=100, eot_fallback_ms=450, join_window=0.0,
                        partial_interval=0.0)
    cfg = replace(cfg, endpointer=replace(cfg.endpointer, **ep))
    s = StreamSession(cfg, ToneWords(min_rms=0.01), Postprocessor(False, True), SR)   # comfort noise is no word
    ev = []
    for i in range(0, len(x), 320):
        ev += s.feed(x[i:i + 320])
    return ev, ev + s.close()


def _phone_call():
    """Two sentences with a 1.5 s pause and a 2 s tail, every silence filled with comfort noise."""
    x = audio([(0.3, None, 0), (1.0, 400, 0), (1.5, None, 0), (1.0, 700, 0), (2.0, None, 0)])
    return (x + _comfort(len(x))).astype(np.float32)


def test_comfort_noise_holds_turns_open_with_the_old_endpointer():
    live, _ = _run_ep(_phone_call())
    assert not [e for e in live if e["type"] == "final"]     # the documented failure: no turn ends while streaming


def test_long_pause_ends_turns_in_comfort_noise():
    live, ev = _run_ep(_phone_call(), long_pause_s=0.7)
    fins = [e for e in live if e["type"] == "final" and not e.get("joined")]
    assert [f["text"] for f in fins] == ["ನಂಗೆ", "loan"]     # both turns end during the stream, no words lost
    assert {f["end_of_turn"]["reason"] for f in fins} == {"long_pause"}
    assert not any(f["forced_cut"] for f in fins)


def test_silero_end_never_loses_speech_it_cannot_hear():
    """Silero is deaf to tones (like a distorted loudspeaker channel): its pauses must not be trusted, so nothing is
    cut short or dropped; turns still end through the long-pause rule."""
    _, old = _run_ep(_phone_call(), long_pause_s=0.7)
    _, new = _run_ep(_phone_call(), long_pause_s=0.7, end_vad="silero")
    words = lambda ev: [f["text"] for f in ev if f["type"] == "final" and not f.get("joined")]  # noqa: E731
    assert words(new) == words(old) == ["ನಂಗೆ", "loan"]
    dropped = [e for e in new if e["type"] == "turn_discarded"]   # comfort-noise "turns" may be dropped, speech never
    assert not [d for d in dropped if d.get("text") or (d.get("level_db") or -99) > -40]


def test_end_rules_do_not_move_the_start_of_speech():
    x = audio([(0.5, None, 0), (1.0, 400, 0), (1.0, None, 0), (1.0, 700, -6), (1.0, None, 0)])
    starts = lambda ev: [e["start"] for e in ev if e["type"] == "speech_start"]  # noqa: E731
    assert starts(_run_ep(x)[1]) == starts(_run_ep(x, end_vad="silero", long_pause_s=0.7)[1])


def test_silero_end_works_at_any_sample_rate():
    """The file API accepts any rate (a 48 kHz upload gave HTTP 500: Silero takes 8 / 16 kHz only)."""
    from kanglish_stt.service.endpointer import Endpointer, EndpointerConfig
    for sr in (8000, 16000, 22050, 44100, 48000):
        ep = Endpointer(sr, EndpointerConfig(end_vad="silero", long_pause_s=0.7))
        t = np.arange(int(1.5 * sr)) / sr
        x = np.concatenate([np.zeros(sr // 2), 0.3 * np.sin(2 * np.pi * 300 * t), np.zeros(sr)]).astype(np.float32)
        segs = ep.feed(x) + ep.flush()
        assert len(segs) == 1, sr
