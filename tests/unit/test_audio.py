import numpy as np
import pytest
import soundfile as sf

from kanglish_stt.audio import (
    MODEL_SR,
    load_mono,
    resample,
    save_wav16,
    to_clean16k,
    to_tel8k_16k,
)

SR = 48000


def tone(freq: float, seconds: float = 1.0, sr: int = SR, amp: float = 0.5) -> np.ndarray:
    t = np.arange(int(seconds * sr)) / sr
    return (amp * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def rms(x: np.ndarray) -> float:
    # Ignore filter edges
    core = x[len(x) // 10 : -len(x) // 10]
    return float(np.sqrt(np.mean(core.astype(np.float64) ** 2)))


# ---- loading ----

def test_load_mono_from_stereo_averages_channels(tmp_path):
    left, right = tone(440), np.zeros(SR, dtype=np.float32)
    path = tmp_path / "stereo.wav"
    sf.write(path, np.stack([left, right], axis=1), SR, subtype="FLOAT")
    samples, sr = load_mono(path)
    assert sr == SR
    assert samples.ndim == 1 and samples.dtype == np.float32
    np.testing.assert_allclose(samples, left / 2, atol=1e-6)


def test_load_mono_int16_is_scaled_to_unit_range(tmp_path):
    path = tmp_path / "pcm16.wav"
    sf.write(path, tone(440, amp=0.9), SR, subtype="PCM_16")
    samples, _ = load_mono(path)
    assert samples.dtype == np.float32
    assert 0.85 < np.max(np.abs(samples)) <= 1.0


# ---- resampling ----

@pytest.mark.parametrize("sr_out", [16000, 8000])
def test_resample_length(sr_out):
    out = resample(tone(440), SR, sr_out)
    assert len(out) == sr_out  # 1 second in -> 1 second out


def test_resample_same_rate_returns_copy():
    x = tone(440)
    out = resample(x, SR, SR)
    assert out is not x
    np.testing.assert_array_equal(out, x)


# ---- 8 kHz telephone conversion ----

def test_tel_output_is_16k_and_same_duration_as_clean():
    x = tone(1000)
    tel, clean = to_tel8k_16k(x, SR), to_clean16k(x, SR)
    assert len(tel) == len(clean) == MODEL_SR


def test_tel_keeps_speech_band():
    x = tone(1000)
    assert rms(to_tel8k_16k(x, SR)) == pytest.approx(rms(x), rel=0.05)


def test_tel_removes_content_above_4khz():
    x = tone(6000)
    assert rms(to_tel8k_16k(x, SR)) < 0.01 * rms(x)


def test_clean16k_keeps_6khz():
    x = tone(6000)
    assert rms(to_clean16k(x, SR)) == pytest.approx(rms(x), rel=0.05)


# ---- saving ----

def test_save_wav16_round_trip_and_clipping(tmp_path):
    x = tone(440, sr=MODEL_SR, amp=1.5)  # deliberately over full scale
    path = tmp_path / "out.wav"
    save_wav16(path, x)
    info = sf.info(path)
    assert (info.samplerate, info.channels, info.subtype) == (MODEL_SR, 1, "PCM_16")
    y, _ = load_mono(path)
    assert np.max(np.abs(y)) <= 1.0


@pytest.mark.parametrize("ext, codec", [(".webm", "libopus"), (".ogg", "libopus"), (".opus", "libopus"),
                                        (".mp3", "libmp3lame"), (".m4a", "aac")])
def test_compressed_formats_decode(tmp_path, ext, codec):
    """Browser recordings (webm/opus), WhatsApp voice notes (ogg/opus) and mp3/m4a decode via PyAV to mono float32."""
    av = pytest.importorskip("av")
    from kanglish_stt.audio import load_mono

    sr = 48000
    tone = (0.3 * np.sin(2 * np.pi * 440 * np.arange(sr) / sr)).astype(np.float32)
    path = tmp_path / f"tone{ext}"
    fmt = {".webm": "webm", ".ogg": "ogg", ".opus": "ogg", ".mp3": "mp3", ".m4a": "mp4"}[ext]
    try:
        with av.open(str(path), "w", format=fmt) as out:
            stream = out.add_stream(codec, rate=sr, layout="mono")
            frame = av.AudioFrame.from_ndarray(tone.reshape(1, -1), format="flt", layout="mono")
            frame.sample_rate = sr
            for packet in stream.encode(frame):
                out.mux(packet)
            for packet in stream.encode(None):
                out.mux(packet)
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"PyAV can't encode {codec} here: {e}")
    samples, got_sr = load_mono(path)
    assert got_sr == sr and samples.dtype == np.float32
    assert 0.8 * sr <= len(samples) <= 1.2 * sr          # ~1 s (codecs add priming/padding)
    assert 0.1 < np.abs(samples).max() < 0.5
