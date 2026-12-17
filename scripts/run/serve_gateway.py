"""Start the call gateway (docs/GATEWAY.md): telephony WebSocket media streams, Asterisk AudioSocket and RTP in ->
STT service -> brain (Dialog API) -> mock TTS out. Needs the STT service (scripts/run/serve_stt.py) on 8091.

    .venv\\Scripts\\python.exe -X utf8 scripts\\run\\serve_gateway.py [--host 127.0.0.1] [--port 8093]
        [--audiosocket-port 8094] [--rtp-port 8095] [--brain auto|dialog|echo] [--jitter-frames 3]

Local only by default; give --host a LAN address only on a trusted network (no authentication yet).
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8093)
    ap.add_argument("--audiosocket-port", type=int, default=8094)
    ap.add_argument("--rtp-port", type=int, default=8095)
    ap.add_argument("--stt-url", default="ws://127.0.0.1:8091/v1/stream")
    ap.add_argument("--brain", default="auto", choices=["auto", "dialog", "echo"])
    ap.add_argument("--jitter-frames", type=int, default=3)
    a = ap.parse_args()
    import uvicorn
    from runamarga_gateway.server import GatewayConfig, create_app
    cfg = GatewayConfig.load(host=a.host, http_port=a.port, audiosocket_port=a.audiosocket_port, rtp_port=a.rtp_port,
                             stt_url=a.stt_url, brain=a.brain, jitter_frames=a.jitter_frames)
    uvicorn.run(create_app(cfg), host=a.host, port=a.port, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
