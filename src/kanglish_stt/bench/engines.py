"""Models the benchmark can run, behind the service's Recognizer protocol (transcribe(audio16k) -> text, confidences),
so every model goes through the same streaming pipeline (kanglish_stt.service.pipeline.StreamSession).

  sv1_D                STT v1: fine-tuned SraVaani-1.0 (NeMo, this process, .venv)
  sravaani1            untouched SraVaani-1.0 (NeMo copy, models/sravaani1_nemo): the reference
  fake                 no model (tests)
A wrapper counts model calls and their time so the runner can report RTF per response.
"""
import hashlib
import json
import threading
import time
from pathlib import Path

import numpy as np

from kanglish_stt.bench import BENCH_DIR, ROOT


class Counted:
    """Wraps a recogniser: counts calls and model milliseconds since the last reset()."""

    def __init__(self, rec):
        self.rec = rec
        self.name, self.version = rec.name, rec.version
        self.writes_latin_english = rec.writes_latin_english
        self.device = getattr(rec, "device", "cpu")
        self.calls, self.ms = 0, 0.0

    def transcribe(self, audio16k):
        t0 = time.perf_counter()
        out = self.rec.transcribe(audio16k)
        self.calls += 1
        self.ms += 1000 * (time.perf_counter() - t0)
        return out

    def reset(self):
        self.calls, self.ms = 0, 0.0


def model_file(name: str) -> Path | None:
    if name.startswith("sv1_"):
        return ROOT / "models/finetuned" / f"{name}.nemo"
    if name == "sravaani1":
        return ROOT / "models/sravaani1_nemo/sravaani1_fp32.nemo"
    return None


def sha256_file(p: Path | None) -> str | None:
    if p is None or not p.exists():
        return None
    cache = BENCH_DIR / "cache" / "model_hashes.json"
    known = json.loads(cache.read_text(encoding="utf-8")) if cache.exists() else {}
    key = f"{p}|{p.stat().st_size}|{p.stat().st_mtime_ns}"
    if key not in known:
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for b in iter(lambda: f.read(1 << 20), b""):
                h.update(b)
        known[key] = h.hexdigest()
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(known, indent=1), encoding="utf-8")
    return known[key]


def load(name: str, dtype: str = "float32"):
    """(recogniser, load seconds, first-decode ms without warm-up)."""
    t0 = time.perf_counter()
    from kanglish_stt.service.recognizers import load_recognizer
    rec = load_recognizer(name, dtype)
    load_s = time.perf_counter() - t0
    t1 = time.perf_counter()
    rec.transcribe((0.01 * np.random.default_rng(1).standard_normal(16000 * 2)).astype(np.float32))
    cold_ms = 1000 * (time.perf_counter() - t1)
    return rec, load_s, cold_ms
