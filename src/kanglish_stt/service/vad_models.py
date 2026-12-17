"""Third-party voice models run with ONNX Runtime on the CPU (no internet at run time; files in models/third_party/,
git-ignored, each with its licence):

  SileroVAD   Silero VAD (MIT, Copyright (c) 2020-present Silero Team): speech probability every 32 ms
              (512 samples at 16 kHz, 256 at 8 kHz), state carried across calls, as the official wrapper.
"""
import functools
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
SILERO = ROOT / "models/third_party/silero_vad/silero_vad.onnx"


@functools.lru_cache(maxsize=None)
def _session(path: Path):
    """One ONNX session per model file for the whole process (thread-safe run(); each SileroVAD keeps its own state).
    A new session per call cost ~85 ms at every connect (~260 ms the first time)."""
    import onnxruntime as ort
    o = ort.SessionOptions()
    o.intra_op_num_threads, o.inter_op_num_threads = 1, 1
    return ort.InferenceSession(str(path), sess_options=o, providers=["CPUExecutionProvider"])


class SileroVAD:
    def __init__(self, sr: int):
        if sr not in (8000, 16000):
            raise ValueError("Silero VAD: 8000 or 16000 Hz")
        self.sr = sr
        self.chunk, self.ctx_len = (512, 64) if sr == 16000 else (256, 32)
        self.sess = _session(SILERO)
        self.reset()

    @staticmethod
    def available() -> bool:
        return SILERO.exists()

    def reset(self) -> None:
        self.state = np.zeros((2, 1, 128), dtype=np.float32)
        self.context = np.zeros(self.ctx_len, dtype=np.float32)
        self.buf = np.zeros(0, dtype=np.float32)

    def feed(self, x: np.ndarray) -> list[float]:
        """Speech probabilities of every complete 32 ms chunk in x (plus what was left over before)."""
        self.buf = np.concatenate([self.buf, np.asarray(x, dtype=np.float32)])
        out = []
        while len(self.buf) >= self.chunk:
            c = self.buf[:self.chunk]
            self.buf = self.buf[self.chunk:]
            inp = np.concatenate([self.context, c])[None, :]
            prob, self.state = self.sess.run(None, {"input": inp, "state": self.state, "sr": np.array(self.sr, dtype=np.int64)})
            self.context = c[-self.ctx_len:]
            out.append(float(prob[0, 0]))
        return out

