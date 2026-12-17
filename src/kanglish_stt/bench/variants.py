"""Audio variants for the benchmark, all deterministic from a spec (a dict stored in bench_responses.variant).

    make(x8k, spec) -> (audio 8 kHz float32, events)

Spec kinds (every random choice comes from spec["seed"]):
  clean                                     unchanged
  noise   {type, snr_db, source, offset_s}  background sound mixed at a fixed SNR (speech power over the whole clip)
  pitch   {semitones}                       pitch shift (librosa), duration kept: low / high voices
  gain    {db}                              soft / loud speaker; loud is hard-clipped at full scale like a real line
  codec   {codec, bitrate}                  encode + decode through a phone / VoIP / streaming codec
  loss    {pct, frame_ms}                   packet loss: random 20 ms frames replaced by silence (no concealment)
  jitter  {mean_ms, sd_ms, buffer_ms}       network jitter: frames later than the jitter buffer are dropped
  gap     {at_frac, ms}                     one outage (silence) inside the speech
  bargein {echo_db, lead_s, agent_clip}     the agent's voice (another test clip, as line echo) under the start of the
                                            customer's speech: the customer talks over the agent
Noise sources: data/bench/noise_sources/ (docs/BENCHMARK.md lists sources and licences). The noise segment is picked
from the source by the seed; sources shorter than the clip are looped.
"""
import functools
import io
import json
import subprocess
from pathlib import Path

import numpy as np

from kanglish_stt.bench import BENCH_DIR, ROOT

SR = 8000
NOISE_DIR = BENCH_DIR / "noise_sources"

# noise type -> source files (relative to NOISE_DIR); the type's segment is drawn from these by the seed
NOISE_TYPES = {
    "street": ["demand/STRAFFIC/ch01.wav", "demand/SPSQUARE/ch01.wav"],
    "office": ["demand/OOFFICE/ch01.wav"],
    "cafe": ["demand/PCAFETER/ch01.wav"],
    "home": ["demand/DLIVING/ch01.wav"],
    "fan": ["wikimedia/WWS_Ventilationfan.ogg", "wikimedia/WWS_Vacuumfan.ogg", "wikimedia/Sounds_made_by_a_fan.wav"],
    "music": ["wikimedia/Beethoven_-_Piano_Sonata_No._28_in_A_Major_Op._101_-_I._Etwas_lebhaft_und_mit_der_innigsten_Empfindung.ogg",
              "wikimedia/Kevin_MacLeod_-_Windswept.ogg", "wikimedia/Kevin_MacLeod_-_Gustav_Holst_Thaxted.oga"],
    "tv_en": ["wikimedia/AFN_Naples_Radio_News_American_Evacuations_in_Sudan_and_Port_Everglades_Fleet_Week.webm",
              "wikimedia/AFN_Naples_Radio_News_on_Evacuations_in_Sudan_and_South_Korean_President_visiting_Pentagon.webm",
              "wikimedia/Radio_Iran_English_news_1970_.ogg"],
}
# "tv" = English radio/TV speech + music underneath (like a TV in the room); "babble_kn" = 3 Kannada voices at once
# (IndicVoices train clips, CC BY 4.0, already local)
DERIVED_NOISE = ("tv", "babble_kn")
BABBLE_MANIFEST = ROOT / "data/work/manifests/external/indicvoices_kn_train_nodevspk_tel.jsonl"

CODECS = {  # name -> (container format, codec, sample rate, bitrate, channel layout)
    "g711_ulaw": ("wav", "pcm_mulaw", 8000, None),
    "g711_alaw": ("wav", "pcm_alaw", 8000, None),
    "amr_nb": ("amr", "libopencore_amrnb", 8000, 12200),
    "gsm": ("gsm", "libgsm", 8000, None),         # external ffmpeg (STT_FFMPEG in .env): PyAV has no GSM encoder
    "opus": ("ogg", "libopus", 8000, 12000),
    "mp3": ("mp3", "libmp3lame", 8000, 16000),
    "aac": ("adts", "aac", 8000, 16000),
}


def _decode_any(path: Path) -> np.ndarray:
    """Any audio file -> mono float32 at 8 kHz (PyAV, so ogg / oga / webm / wav all work)."""
    import av
    from kanglish_stt.audio import resample
    with av.open(str(path)) as f:
        st = f.streams.audio[0]
        res = av.AudioResampler(format="flt", layout="mono", rate=16000)
        chunks = []
        for frame in f.decode(st):
            for fr in res.resample(frame):
                chunks.append(fr.to_ndarray().reshape(-1))
        for fr in res.resample(None):
            chunks.append(fr.to_ndarray().reshape(-1))
    x = np.concatenate(chunks).astype(np.float32)
    return resample(x, 16000, SR).astype(np.float32)


@functools.lru_cache(maxsize=32)
def noise_source(rel: str) -> np.ndarray:
    """Cached 8 kHz mono copy of a noise source (data/bench/cache/noise/<name>.npy)."""
    cache = BENCH_DIR / "cache" / "noise" / (rel.replace("/", "__") + ".npy")
    if cache.exists():
        return np.load(cache)
    x = _decode_any(NOISE_DIR / rel)
    x = x - float(np.mean(x))
    cache.parent.mkdir(parents=True, exist_ok=True)
    np.save(cache, x)
    return x


def available_noise_types() -> list[str]:
    out = [t for t, files in NOISE_TYPES.items() if all((NOISE_DIR / f).exists() for f in files)]
    if "tv_en" in out and "music" in out:
        out.append("tv")
    if BABBLE_MANIFEST.exists():
        out.append("babble_kn")
    return out


def _segment(src: np.ndarray, n: int, rng) -> np.ndarray:
    if len(src) < n:
        src = np.tile(src, n // len(src) + 1)
    o = int(rng.integers(0, len(src) - n + 1))
    return src[o:o + n]


@functools.lru_cache(maxsize=1)
def _babble_pool() -> list[str]:
    from kanglish_stt.manifest import read_manifest
    return [r["audio_filepath"] for r in read_manifest(BABBLE_MANIFEST)]


def _clip8k(rel: str) -> np.ndarray:
    from kanglish_stt.audio import load_mono, resample
    s, sr = load_mono(ROOT / rel)
    return resample(s, sr, SR).astype(np.float32)


def noise_signal(kind: str, n: int, rng) -> tuple[np.ndarray, dict]:
    if kind == "tv":
        sp, a = noise_signal("tv_en", n, rng)
        mu, b = noise_signal("music", n, rng)
        return _norm(sp) + 0.35 * _norm(mu), {"parts": [a, b]}
    if kind == "babble_kn":
        pool = _babble_pool()
        picks = [pool[i] for i in rng.choice(len(pool), 3, replace=False)]
        x = np.zeros(n, np.float32)
        for p in picks:
            s = _clip8k(p)
            x += _norm(np.resize(s, n))
        return x / 3, {"clips": picks}
    files = NOISE_TYPES[kind]
    f = files[int(rng.integers(0, len(files)))]
    src = noise_source(f)
    return _segment(src, n, rng), {"source": f}


def _norm(x: np.ndarray) -> np.ndarray:
    return (x / (np.sqrt(np.mean(x ** 2)) + 1e-9)).astype(np.float32)


def mix_snr(x: np.ndarray, noise: np.ndarray, snr_db: float) -> np.ndarray:
    """Speech power is measured on the active part (frames within 30 dB of the loudest) so pauses don't lower it."""
    fr = x[: len(x) // 160 * 160].reshape(-1, 160)
    e = np.mean(fr ** 2, axis=1)
    active = e[e > e.max() * 1e-3] if len(e) else np.array([np.mean(x ** 2)])
    px = float(np.mean(active)) + 1e-12
    pn = float(np.mean(noise ** 2)) + 1e-12
    return (x + noise * np.sqrt(px / (pn * 10 ** (snr_db / 10)))).astype(np.float32)


def _ffmpeg() -> str | None:
    from dotenv import dotenv_values
    p = dotenv_values(ROOT / ".env").get("STT_FFMPEG")
    return p if p and Path(p).exists() else None


def codec_roundtrip(x: np.ndarray, codec: str) -> np.ndarray:
    fmt, name, rate, bitrate = CODECS[codec]
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2")
    if codec == "gsm":
        ff = _ffmpeg()
        if not ff:
            raise RuntimeError("GSM needs STT_FFMPEG in .env (an ffmpeg.exe with libgsm)")
        enc = subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-f", "s16le", "-ar", str(SR), "-ac", "1",
                              "-i", "pipe:0", "-c:a", "libgsm", "-f", "gsm", "pipe:1"],
                             input=pcm.tobytes(), capture_output=True, check=True).stdout
        dec = subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-f", "gsm", "-ar", str(SR), "-i", "pipe:0",
                              "-f", "s16le", "-ar", str(SR), "-ac", "1", "pipe:1"],
                             input=enc, capture_output=True, check=True).stdout
        y = np.frombuffer(dec, "<i2").astype(np.float32) / 32768
        return _fit(y, len(x))
    import av
    buf = io.BytesIO()
    with av.open(buf, "w", format=fmt) as out:
        st = out.add_stream(name, rate=rate)
        st.layout = "mono"
        if bitrate:
            st.bit_rate = bitrate
        fr = av.AudioFrame.from_ndarray(pcm.reshape(1, -1), format="s16", layout="mono")
        fr.sample_rate = SR
        for p in st.encode(fr):
            out.mux(p)
        for p in st.encode(None):
            out.mux(p)
    buf.seek(0)
    chunks = []
    with av.open(buf, "r", format=fmt) as f:
        res = av.AudioResampler(format="flt", layout="mono", rate=SR)
        for frame in f.decode(f.streams.audio[0]):
            for r in res.resample(frame):
                chunks.append(r.to_ndarray().reshape(-1))
        for r in res.resample(None):
            chunks.append(r.to_ndarray().reshape(-1))
    y = np.concatenate(chunks).astype(np.float32) if chunks else np.zeros(0, np.float32)
    return _fit(_align_delay(x, y), len(x))


def _align_delay(x: np.ndarray, y: np.ndarray, max_ms: int = 300) -> np.ndarray:
    """Codecs add a start delay (encoder priming); remove it so speech timings stay comparable."""
    k = int(SR * max_ms / 1000)
    n = min(len(x), len(y)) - k
    if n <= SR // 4:
        return y
    best = int(np.argmax([np.dot(x[:n], y[d:d + n]) for d in range(k)]))
    return y[best:]


def _fit(y: np.ndarray, n: int) -> np.ndarray:
    return y[:n] if len(y) >= n else np.concatenate([y, np.zeros(n - len(y), np.float32)])


def pitch_shift(x: np.ndarray, semitones: float, method: str | None = None) -> np.ndarray:
    """method None: librosa's phase vocoder with its default 2048-sample window (256 ms at 8 kHz), the method of
    runs 1-3 (2026-11-16), kept so their responses re-create exactly. At 8 kHz that window smears speech: sv1_D
    WER ~94% at +-4 semitones (20 noisy-set clips; clean 12.7%).
    method "pv256": the same phase vocoder with a 256-sample window (32 ms, the usual speech frame at 8 kHz), hop 64.
    Same 20 clips: +4 st 20.6%, -4 st 39.7% (512 window: 31.0 / 40.5%; a formant-preserving LPC variant was no
    better: 40.5 / 38.9%)."""
    import librosa
    if method is None:
        return librosa.effects.pitch_shift(x, sr=SR, n_steps=semitones).astype(np.float32)
    if method == "pv256":
        return librosa.effects.pitch_shift(x, sr=SR, n_steps=semitones, n_fft=256, hop_length=64).astype(np.float32)
    raise ValueError(f"unknown pitch method {method!r}")


def median_f0(x: np.ndarray) -> float | None:
    """Median F0 (Hz) of the voiced frames, YIN on 8 kHz audio; None when nothing voiced."""
    import librosa
    if len(x) < SR // 4:
        return None
    f0 = librosa.yin(x, fmin=60, fmax=400, sr=SR, frame_length=512, hop_length=160)
    fr = x[: len(x) // 160 * 160].reshape(-1, 160)
    e = np.mean(fr ** 2, axis=1)
    m = min(len(e), len(f0))
    voiced = f0[:m][e[:m] > e.max() * 0.05]
    voiced = voiced[(voiced > 65) & (voiced < 380)]
    return float(np.median(voiced)) if len(voiced) else None


def pitch_band(f0: float | None) -> str | None:
    if f0 is None:
        return None
    return "low" if f0 < 140 else ("high" if f0 >= 200 else "mid")


def _frames_mask(n: int, frame: int, drop) -> np.ndarray:
    m = np.ones(n, np.float32)
    for k in drop:
        m[k * frame:(k + 1) * frame] = 0
    return m


def make(x: np.ndarray, spec: dict) -> tuple[np.ndarray, list[dict]]:
    """x: the clean 8 kHz clip. Returns the variant and its events (stream seconds) for bench_events."""
    kind = spec.get("kind", "clean")
    rng = np.random.default_rng(int(spec.get("seed", 0)))
    ev = []
    if kind == "clean":
        return x, ev
    if kind == "noise":
        nz, info = noise_signal(spec["type"], len(x), rng)
        spec.setdefault("source", info)
        return mix_snr(x, nz, float(spec["snr_db"])), ev
    if kind == "pitch":
        return pitch_shift(x, float(spec["semitones"]), spec.get("method")), ev
    if kind == "gain":
        return np.clip(x * 10 ** (float(spec["db"]) / 20), -1, 1).astype(np.float32), ev
    if kind == "codec":
        return codec_roundtrip(x, spec["codec"]), ev
    frame = SR * int(spec.get("frame_ms", 20)) // 1000
    nfr = len(x) // frame
    if kind == "loss":
        drop = np.flatnonzero(rng.random(nfr) < float(spec["pct"]) / 100)
        for k in drop:
            ev.append({"kind": "dropout", "at_s": k * frame / SR, "duration_ms": 1000 * frame / SR})
        return (x * _frames_mask(len(x), frame, drop)).astype(np.float32), ev
    if kind == "jitter":
        delay = rng.normal(float(spec["mean_ms"]), float(spec["sd_ms"]), nfr)
        drop = np.flatnonzero(delay > float(spec["buffer_ms"]))
        for k in drop:
            ev.append({"kind": "late_frames", "at_s": k * frame / SR, "duration_ms": 1000 * frame / SR,
                       "detail": {"delay_ms": round(float(delay[k]), 1)}})
        return (x * _frames_mask(len(x), frame, drop)).astype(np.float32), ev
    if kind == "gap":
        fr = x[: len(x) // 160 * 160].reshape(-1, 160)
        e = np.mean(fr ** 2, axis=1)
        act = np.flatnonzero(e > e.max() * 1e-3)
        a, b = (act[0] * 160, act[-1] * 160) if len(act) else (0, len(x))
        at = int(a + float(spec["at_frac"]) * (b - a))
        n = int(SR * float(spec["ms"]) / 1000)
        y = x.copy()
        y[at:at + n] = 0
        ev.append({"kind": "gap", "at_s": at / SR, "duration_ms": float(spec["ms"])})
        return y, ev
    if kind == "bargein":
        agent = _clip8k(spec["agent_clip"])
        lead = int(SR * float(spec["lead_s"]))
        echo = agent * 10 ** (float(spec["echo_db"]) / 20)
        if spec.get("ir_ms"):  # a realistic echo path: delay + a decaying room / handset response (seeded)
            n_ir = int(SR * float(spec["ir_ms"]) / 1000)
            ir = rng.standard_normal(n_ir) * np.exp(-np.arange(n_ir) / (n_ir / 4))
            ir[0] += 1.0
            ir /= np.sqrt(np.sum(ir ** 2))
            echo = np.convolve(echo, ir)[:len(echo)].astype(np.float32)
        if spec.get("delay_ms"):
            echo = np.concatenate([np.zeros(int(SR * float(spec["delay_ms"]) / 1000), np.float32), echo])
        n = max(len(x) + lead, len(echo))
        y = np.zeros(n, np.float32)
        y[: len(echo)] += echo
        y[lead:lead + len(x)] += x
        ev.append({"kind": "barge_in", "at_s": lead / SR, "duration_ms": 1000 * max(0, len(echo) - lead) / SR,
                   "detail": {"echo_db": spec["echo_db"]}})
        return np.clip(y, -1, 1).astype(np.float32), ev
    if kind == "line":
        return line_channel(x, spec, rng)
    raise ValueError(f"unknown variant kind {kind!r}")


def _bandpass(x: np.ndarray, lo: float = 300.0, hi: float = 3400.0) -> np.ndarray:
    f = np.fft.rfftfreq(len(x), 1 / SR)
    X = np.fft.rfft(x)
    X[(f < lo) | (f > hi)] = 0
    return np.fft.irfft(X, len(x)).astype(np.float32)


def comfort_noise(n: int, level_dbfs: float, rng) -> np.ndarray:
    """Phone comfort noise (DTX): band-limited noise in 20-160 ms blocks whose level steps by +-6 dB, with ~25% of
    blocks dropped to near digital silence (-90 dBFS): the dips that pull a tracking noise floor down."""
    y = np.zeros(n, np.float32)
    k = 0
    while k < n:
        m = int(SR * rng.uniform(0.02, 0.16))
        lv = -90.0 if rng.random() < 0.25 else level_dbfs + rng.uniform(-6, 6)
        y[k:k + m] = rng.standard_normal(min(m, n - k)) * 10 ** (lv / 20)
        k += m
    return _bandpass(y)


def line_channel(x: np.ndarray, spec: dict, rng) -> tuple[np.ndarray, list[dict]]:
    """End-of-turn test (2026-11-18, live phone calls on loudspeaker never ended their turns): the clip with a lead,
    one inserted pause (at the quietest 50 ms between 35% and 65% of the speech) and a tail, then a channel that fills
    every silence: hiss (steady line hiss) | comfort (phone comfort noise with dips) | loudspeaker (a phone call played
    on a loudspeaker into a room mic: band-limited, soft-clipped, reverberant, comfort noise + room noise).
    A correct endpointer ends the turn at the pause and after the speech, never at max length."""
    lead, pause, tail = (int(SR * float(spec.get(k, d)) / 1000) for k, d in
                         (("lead_ms", 300), ("pause_ms", 1000), ("tail_ms", 1500)))
    fr = 400   # 50 ms
    e = np.array([np.mean(x[i:i + fr] ** 2) for i in range(0, max(1, len(x) - fr), fr)])
    a, b = int(len(e) * 0.35), max(int(len(e) * 0.65), int(len(e) * 0.35) + 1)
    at = (a + int(np.argmin(e[a:b]))) * fr + fr // 2 if len(e) > 2 else len(x) // 2
    y = np.concatenate([np.zeros(lead, np.float32), x[:at], np.zeros(pause, np.float32), x[at:],
                        np.zeros(tail, np.float32)]).astype(np.float32)
    ev = [{"kind": "pause", "at_s": (lead + at) / SR, "duration_ms": 1000 * pause / SR},
          {"kind": "tail", "at_s": (lead + len(x) + pause) / SR, "duration_ms": 1000 * tail / SR}]
    t, lvl = spec["type"], float(spec.get("level_dbfs", -55))
    if t == "hiss":
        y = y + _bandpass(rng.standard_normal(len(y)).astype(np.float32)) * 10 ** (lvl / 20) * 1.6
    elif t == "comfort":
        y = y + comfort_noise(len(y), lvl, rng)
    elif t == "loudspeaker":
        far = _bandpass(y) + comfort_noise(len(y), lvl + 5, rng)        # the phone line, played on the loudspeaker
        far = np.tanh(2.0 * far) / 2.0                                    # small-speaker distortion
        n_ir = int(SR * 0.4)
        ir = rng.standard_normal(n_ir) * np.exp(-6.9 * np.arange(n_ir) / n_ir)   # RT60 ~0.4 s room
        ir[0] = 4.0
        ir /= np.sqrt(np.sum(ir ** 2))
        room = rng.standard_normal(len(y)).astype(np.float32)
        room = np.convolve(room, np.ones(8) / 8, mode="same") * 10 ** ((lvl - 3) / 20) * 2.5   # dull room noise
        y = np.convolve(far, ir)[:len(y)].astype(np.float32) + room
    else:
        raise ValueError(f"unknown line type {t!r}")
    return np.clip(y, -1, 1).astype(np.float32), ev


def spec_key(spec: dict) -> str:
    return json.dumps(spec, sort_keys=True, ensure_ascii=False)
