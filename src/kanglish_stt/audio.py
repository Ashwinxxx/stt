"""Audio loading and resampling.

Two model-input variants, both 16 kHz mono float32:
  clean16k - source resampled straight to 16 kHz
  tel8k    - source -> 8 kHz (telephone bandwidth) -> back up to 16 kHz for the model
Resampling uses polyphase filtering (scipy.signal.resample_poly), which applies an
anti-aliasing low-pass, so the 8 kHz step removes everything above 4 kHz.
"""
from fractions import Fraction
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

MODEL_SR = 16000
TEL_SR = 8000


# Decoded with PyAV's bundled ffmpeg: AAC (.m4a) which libsndfile can't read, browser recordings (.webm/opus),
# WhatsApp voice notes (.opus/.ogg) and mp3 (one decoder for all compressed formats).
AV_EXT = {".m4a", ".mp4", ".aac", ".webm", ".opus", ".ogg", ".oga", ".mp3", ".3gp", ".amr"}


def _read_av(path: Path) -> tuple[np.ndarray, int]:
    import av  # only needed for AAC; keeps the default import light

    with av.open(str(path)) as container:
        stream = container.streams.audio[0]
        sr = stream.codec_context.sample_rate
        resampler = av.AudioResampler(format="fltp", layout=stream.codec_context.layout, rate=sr)
        chunks = []
        for frame in container.decode(stream):
            for out in resampler.resample(frame):
                chunks.append(out.to_ndarray())
        for out in resampler.resample(None):
            chunks.append(out.to_ndarray())
    data = np.concatenate(chunks, axis=1).T if chunks else np.zeros((0, 1), dtype=np.float32)
    return np.ascontiguousarray(data, dtype=np.float32), int(sr)


def warm_up() -> None:
    """Import PyAV and run the resampler once. The first import loads ffmpeg's DLLs (~1-8 s on Windows); a server
    calls this at start-up so that cost is never counted as a request's preprocessing time."""
    import av  # noqa: F401

    resample(np.zeros(4800, dtype=np.float32), 48000, MODEL_SR)


def read_audio(path: str | Path) -> tuple[np.ndarray, int]:
    """Read a file as float32 (frames, channels). WAV etc. via soundfile, .m4a via PyAV."""
    path = Path(path)
    if path.suffix.lower() in AV_EXT:
        return _read_av(path)
    data, sr = sf.read(str(path), dtype="float32", always_2d=True)
    return data, int(sr)


def load_mono(path: str | Path) -> tuple[np.ndarray, int]:
    """Read any supported file as mono float32 in [-1, 1]. Returns (samples, sample_rate)."""
    data, sr = read_audio(path)
    mono = data.mean(axis=1) if data.shape[1] > 1 else data[:, 0]
    return np.ascontiguousarray(mono, dtype=np.float32), int(sr)


def resample(samples: np.ndarray, sr_in: int, sr_out: int) -> np.ndarray:
    if sr_in == sr_out:
        return samples.astype(np.float32, copy=True)
    ratio = Fraction(sr_out, sr_in)
    out = resample_poly(samples.astype(np.float64), ratio.numerator, ratio.denominator)
    return out.astype(np.float32)


def to_clean16k(samples: np.ndarray, sr: int) -> np.ndarray:
    return resample(samples, sr, MODEL_SR)


def to_tel8k_16k(samples: np.ndarray, sr: int) -> np.ndarray:
    """Simulate telephone bandwidth: down to 8 kHz, then up to 16 kHz for the model."""
    return resample(resample(samples, sr, TEL_SR), TEL_SR, MODEL_SR)


def save_wav16(path: str | Path, samples: np.ndarray, sr: int = MODEL_SR) -> None:
    """Write 16-bit PCM WAV, clipping to [-1, 1] first."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(path), np.clip(samples, -1.0, 1.0), sr, subtype="PCM_16")
