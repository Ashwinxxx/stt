"""Speech recognisers the service can run, chosen by name in configs/service.yaml (STT v1: sv1_D).

Every recogniser takes 16 kHz mono float32 and returns (text, word confidences or None). Models load lazily, once.
  sv1_<run> (sv1_D = v1)                     fine-tuned SraVaani-1.0 (NeMo, models/finetuned/<name>.nemo), fp32 by
                                             default (fp16 pays ~650 ms per new input length)
  sravaani1                                  untouched SraVaani-1.0 (NeMo copy models/sravaani1_nemo, fp32 by default;
                                             writes English in Kannada script). Until 2026-11-21 the TorchScript
                                             export in fp16 (models/sravaani_1)
  fake                                       no model, CPU-only: deterministic text from the audio (tests, wiring)
"""
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
SRAVAANI1 = ROOT / "models/sravaani1_nemo/sravaani1_fp32.nemo"   # rebuilt from the TorchScript export, verified 2026-11-04


class Recognizer(Protocol):
    name: str
    version: str
    writes_latin_english: bool  # True: English already in Latin -> natural-Kannada back-translit guard is safe

    def transcribe(self, audio16k: np.ndarray) -> tuple[str, list[float] | None]: ...


@dataclass
class FakeRecognizer:
    """Text = "kannada <n> words" style placeholder from duration; confidence 0.9. For tests and dry runs."""
    name: str = "fake"
    version: str = "0"
    writes_latin_english: bool = True
    calls: int = 0

    def transcribe(self, audio16k: np.ndarray) -> tuple[str, list[float] | None]:
        self.calls += 1
        n = max(1, int(round(len(audio16k) / 16000)))
        words = ["ನಮಸ್ಕಾರ"] + ["loan"] * (n - 1)
        return " ".join(words), [0.9] * len(words)


class NemoRecognizer:
    def __init__(self, name: str, nemo: Path, dtype: str, writes_latin_english: bool = True):
        from kanglish_stt.models.sravaani1_nemo import SraVaani1Nemo
        self.model = SraVaani1Nemo(nemo, name=name, dtype=dtype)
        self.name, self.version, self.writes_latin_english = name, self.model.version, writes_latin_english
        self.device = self.model.device

    def transcribe(self, audio16k):
        text, d = self.model.transcribe_detailed(audio16k)
        return text, d.get("word_confidence")


def load_recognizer(name: str, dtype: str = "float32", model_dir: Path | None = None) -> Recognizer:
    if name == "fake":
        return FakeRecognizer()
    if name == "sravaani1":  # the untouched SraVaani-1.0 (gate / bench reference): the NeMo copy, fp32 by default
        return NemoRecognizer("sravaani1", SRAVAANI1, dtype, writes_latin_english=False)
    if name.endswith(".nemo"):  # any fine-tuned model by path (the evaluation gate)
        p = Path(name) if Path(name).is_absolute() else ROOT / name
        if not p.exists():
            raise FileNotFoundError(f"model {name} not found")
        return NemoRecognizer(p.stem, p, dtype)
    if name.startswith("sv1_"):
        nemo = (model_dir or ROOT / "models/finetuned") / f"{name}.nemo"
        if not nemo.exists():
            raise FileNotFoundError(f"model {name}: {nemo} not found")
        return NemoRecognizer(name, nemo, dtype)
    raise ValueError(f"unknown model {name!r} (sv1_<run>, sravaani1, fake)")
