"""Debug recording of live sessions (opt-in: scripts/run/live_demo.py --record-debug). Local only, git-ignored (data/).

Per WebSocket connection, one folder <dir>/<YYYYmmdd_HHMMSS>_<id>/ with
  audio.wav     the mic audio exactly as the service received it (PCM16, the stream's sample rate)
  events.jsonl  every event sent to the client: {"t": stream seconds fed so far, "wall": unix time, "ev": {...}}
  meta.json     the settings the session ran with (configs/service.yaml as loaded, incl. frontend)
scripts/run/replay_session.py replays a folder through the pipeline (gate off / 10 / 13 dB) and explains every turn.
"""
import json
import time
import uuid
import wave
from datetime import datetime
from pathlib import Path

import numpy as np


class DebugRecorder:
    def __init__(self, root: Path, sample_rate: int, settings: dict):
        self.dir = Path(root) / f"{datetime.now():%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:6]}"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.sr, self.samples = sample_rate, 0
        self.wav = wave.open(str(self.dir / "audio.wav"), "wb")
        self.wav.setnchannels(1)
        self.wav.setsampwidth(2)
        self.wav.setframerate(sample_rate)
        self.events = open(self.dir / "events.jsonl", "a", encoding="utf-8")
        (self.dir / "meta.json").write_text(json.dumps({"sample_rate": sample_rate, "started": time.time(),
                                                        "settings": settings}, indent=1, default=str), encoding="utf-8")

    def add_audio(self, x: np.ndarray) -> None:
        self.wav.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
        self.samples += len(x)

    def add_event(self, ev: dict) -> None:
        self.events.write(json.dumps({"t": round(self.samples / self.sr, 3), "wall": round(time.time(), 3), "ev": ev},
                                     ensure_ascii=False, default=str) + "\n")
        self.events.flush()

    def close(self) -> None:
        try:
            self.wav.close()
        finally:
            self.events.close()
