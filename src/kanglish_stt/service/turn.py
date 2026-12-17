"""Fast end of turn: audio cues and the data-driven turn detector (scripts/bench/turn_study.py, scripts/bench/turn_analyse.py).

Turn detector = logistic model on [log(silence so far), text-completeness of the text so far, energy fall, pitch fall],
fitted on the pauses of real training turns. Text completeness = a character-n-gram classifier trained on our
transcripts' real turn ends (whole turns vs the same turns cut at an earlier word); no word lists anywhere.
Model files (built from transcripts, git-ignored): data/work/turns/text_eot.joblib, data/work/turns/turn_detector.joblib.
"""
import re
import unicodedata
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
TURNS = ROOT / "data/work/turns"
PUNCT = re.compile(r"[.,?!;:\"'()\[\]…]")


def norm(t: str) -> str:
    return " ".join(PUNCT.sub(" ", unicodedata.normalize("NFC", t or "").lower()).split())


def ending(t: str) -> str:
    w = norm(t).split()
    return "<s> " + " ".join(w[-3:]) + " </s>" if w else "<empty>"


def f0_track(x, sr=8000, win=0.04, hop=0.01):
    """Autocorrelation pitch per frame (Hz, 0 = unvoiced), 70-400 Hz."""
    n, h = int(win * sr), int(hop * sr)
    lo, hi = int(sr / 400), int(sr / 70)
    out = []
    for i in range(0, max(0, len(x) - n), h):
        f = x[i:i + n] - np.mean(x[i:i + n])
        e = float(np.dot(f, f))
        if e < 1e-6:
            out.append(0.0)
            continue
        ac = np.correlate(f, f, "full")[n - 1:]
        k = lo + int(np.argmax(ac[lo:hi]))
        out.append(sr / k if ac[k] / e > 0.35 else 0.0)
    return np.array(out)


def cues(prefix, utt_db, speech_db_floor, sr=8000):
    """(energy fall dB: last 200 ms vs the utterance's median speech level, pitch fall in semitones: last 300 ms vs
    the utterance) at a pause onset."""
    db = np.asarray(utt_db, dtype=float)
    sp = db[db > speech_db_floor] if np.any(db > speech_db_floor) else db
    energy_drop = float(np.mean(db[-20:]) - np.median(sp)) if len(db) else 0.0
    x = prefix if sr == 8000 else prefix[:: max(1, sr // 8000)]
    f0 = f0_track(x[-int(2.0 * 8000):])
    voiced, tail = f0[f0 > 0], f0[-30:][f0[-30:] > 0]
    pitch_drop = float(12 * np.log2(np.median(tail) / np.median(voiced))) if len(tail) >= 3 and len(voiced) >= 5 else 0.0
    return round(energy_drop, 2), round(pitch_drop, 2)

