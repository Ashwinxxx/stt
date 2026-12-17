"""Runamarga Live STT: start the local live demo UI (one command). docs/LIVE_DEMO.md.

    .venv\\Scripts\\python.exe -X utf8 scripts\\run\\live_demo.py            # then open http://127.0.0.1:8092

Loads the service settings (configs/service.yaml: STT v1, post-processing with the auto-lexicon
back-translit and the amount-unit safety net), warms the model up, and serves the page and /v1/stream on 127.0.0.1
only. Sessions are saved to PostgreSQL (demo_sessions) only when "Save session" is clicked.
GPU: the model needs ~2 GB; stop the voice test tool (port 8090) first if both do not fit.
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

HOST, PORT = "127.0.0.1", 8092


def main() -> int:
    import uvicorn

    from kanglish_stt.demo.app import create_demo_app
    from kanglish_stt.service.pipeline import ServiceConfig
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--model", help="override configs/service.yaml model (e.g. sv1_F, a candidate)")
    ap.add_argument("--record-debug", nargs="?", const="data/demo_debug", default=None, metavar="DIR",
                    help="save every session's mic audio + events + settings (local, git-ignored; default dir "
                         "data/demo_debug) for scripts/run/replay_session.py. Off by default.")
    a = ap.parse_args()
    cfg = ServiceConfig.load(ROOT / "configs/service.yaml", model=a.model)
    print(f"loading {cfg.model} (warm-up) ...", flush=True)
    dbg = (ROOT / a.record_debug) if a.record_debug else None
    app = create_demo_app(cfg, config_path=ROOT / "configs/service.yaml", debug_dir=dbg)
    if dbg:
        print(f"debug recording ON: every session's audio + events -> {dbg}", flush=True)
    print(f"Runamarga Live STT: open http://{HOST}:{a.port}  (Ctrl+C to stop)", flush=True)
    uvicorn.run(app, host=HOST, port=a.port, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
