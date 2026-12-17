"""Energy VAD: split a long recording into utterances, the way a call endpointer would.

No model and no dependency: 25 ms frames every 10 ms, log energy, a threshold set from the recording's own noise floor
(3rd percentile: dense speech still has a few pauses) and speech level (95th percentile). Speech frames separated by less than min_silence are one
utterance; utterances shorter than min_speech are dropped; each is padded by pad on both sides; an utterance longer
than max_seconds is cut at its quietest frame in the second half of the window. Built for the voice test tool and
for long real-speech test clips; not tuned for noisy far-field audio.
"""
import numpy as np

SR = 16000
FRAME, HOP = 400, 160  # 25 ms / 10 ms at 16 kHz


def frame_db(x: np.ndarray) -> np.ndarray:
    if len(x) < FRAME:
        x = np.pad(x, (0, FRAME - len(x)))
    n = 1 + (len(x) - FRAME) // HOP
    idx = np.arange(FRAME)[None, :] + HOP * np.arange(n)[:, None]
    e = np.mean(np.asarray(x, dtype=np.float64)[idx] ** 2, axis=1)
    return 10 * np.log10(e + 1e-10)


def split(x: np.ndarray, sr: int = SR, min_silence: float = 0.5, min_speech: float = 0.25, pad: float = 0.2,
          max_seconds: float = 20.0, min_rise_db: float = 10.0) -> list[tuple[int, int]]:
    """[(start_sample, end_sample)] of utterances in a 16 kHz mono signal ([] if there is no speech)."""
    assert sr == SR, "16 kHz input"
    if len(x) == 0:
        return []
    db = frame_db(x)
    floor, loud = np.percentile(db, 3), np.percentile(db, 95)
    if loud - floor < min_rise_db:  # no clear speech above the noise: one segment if loud enough at all
        return _cap(0, len(x), db, sr, max_seconds) if loud > -60 else []
    thr = floor + max(min_rise_db, 0.35 * (loud - floor))
    speech = db > thr
    hop_s = HOP / sr
    segs, start, last = [], None, None
    for i, s in enumerate(speech):
        if s:
            if start is None:
                start = i
            elif (i - last) * hop_s > min_silence:
                segs.append((start, last))
                start = i
            last = i
    if start is not None:
        segs.append((start, last))
    out = []
    for a, b in segs:
        if (b - a + 1) * hop_s < min_speech:
            continue
        lo = max(0, int((a * HOP) - pad * sr))
        hi = min(len(x), int(b * HOP + FRAME + pad * sr))
        out.extend(_cap(lo, hi, db, sr, max_seconds))
    return _merge_overlaps(out)


def _cap(lo: int, hi: int, db: np.ndarray, sr: int, max_seconds: float) -> list[tuple[int, int]]:
    limit = int(max_seconds * sr)
    pieces = []
    while hi - lo > limit:
        a, b = (lo + limit // 2) // HOP, (lo + limit) // HOP  # quietest frame between half and the full window
        b = min(b, len(db))
        cut = (a + int(np.argmin(db[a:b]))) * HOP + FRAME // 2 if b > a else lo + limit
        pieces.append((lo, cut))
        lo = cut
    pieces.append((lo, hi))
    return pieces


def _merge_overlaps(segs: list[tuple[int, int]]) -> list[tuple[int, int]]:
    out = []
    for a, b in sorted(segs):
        if out and a < out[-1][1]:  # touching pieces (a cap cut) stay separate
            out[-1] = (out[-1][0], max(b, out[-1][1]))
        else:
            out.append((a, b))
    return out
