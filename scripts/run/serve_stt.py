"""Run the Kanglish STT service.

    .venv\Scripts\python.exe scripts\run\serve_stt.py                      # configs/service.yaml (STT v1: sv1_D)
    .venv\Scripts\python.exe scripts\run\serve_stt.py --model sv1_C1 --port 8092

Offline: the socket guard blocks outbound connections (the server only accepts local ones).
"""
import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _d in ("run", "bench", "data", "train", "ops", "tools"):   # scripts import each other across folders
    sys.path.insert(0, str(ROOT / "scripts" / _d))
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("HF_HUB_OFFLINE", "1")
import network_audit  # noqa: E402,F401

from kanglish_stt.service.app import create_app  # noqa: E402
from kanglish_stt.service.pipeline import ServiceConfig  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", type=Path, default=ROOT / "configs/service.yaml")
    ap.add_argument("--model")
    ap.add_argument("--port", type=int)
    ap.add_argument("--partial-interval", type=float)
    a = ap.parse_args()
    cfg = ServiceConfig.load(a.config, model=a.model, port=a.port, partial_interval=a.partial_interval)
    import uvicorn
    app = create_app(cfg)
    print(f"Kanglish STT: model {cfg.model} on http://{cfg.host}:{cfg.port}  (ws /v1/stream, POST /v1/transcribe)",
          flush=True)
    uvicorn.run(app, host=cfg.host, port=cfg.port, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
