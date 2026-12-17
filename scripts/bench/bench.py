"""Benchmark: locked noisy set, full runs, dashboard (docs/BENCHMARK.md).

    .venv\\Scripts\\python.exe -X utf8 scripts\\bench\\bench.py build-noisy            # once: bench_noisy_v1 (then it is locked)
    .venv\\Scripts\\python.exe -X utf8 scripts\\bench\\bench.py run --model sv1_D [--parts clean noisy ...] [--limit N]
    .venv\\Scripts\\python.exe -X utf8 scripts\\bench\\bench.py serve                  # dashboard: http://127.0.0.1:8096
    .venv\\Scripts\\python.exe -X utf8 scripts\\bench\\bench.py disk                   # disk used by benchmark data

run refuses while the live demo (8092), the voice tool (8090) or the STT service (8091) is running: they share the
GPU and would distort the numbers. --test-db writes to the test database (plumbing checks); --model fake needs no GPU.
"""
import argparse
import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

GPU_SERVICES = {8090: "voice test tool", 8091: "STT service", 8092: "live demo"}


def busy_ports() -> list[str]:
    out = []
    for port, name in GPU_SERVICES.items():
        with socket.socket() as s:
            s.settimeout(0.3)
            if s.connect_ex(("127.0.0.1", port)) == 0:
                out.append(f"{name} (port {port})")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build-noisy")
    r = sub.add_parser("run")
    r.add_argument("--model", required=True)
    r.add_argument("--parts", nargs="*", default=None)
    r.add_argument("--limit", type=int, default=None, help="first N clips per part (quick checks)")
    r.add_argument("--label", default="")
    r.add_argument("--test-db", action="store_true")
    r.add_argument("--set", nargs="*", default=[], metavar="KEY=VALUE",
                   help="service setting overrides, e.g. endpointer.vad=hybrid frontend.loudness_gate_db=10")
    r.add_argument("--conditions", nargs="*", default=None, metavar="GLOB",
                   help="only these conditions in noisy / reliability / nospeech, e.g. 'pitch:*' 'noise:tv@*'")
    r.add_argument("--streams", nargs="*", type=int, default=None, help="stream levels for the streams part")
    r.add_argument("--scored-only", action="store_true", help="clean part: only clips with a reference")
    r.add_argument("--enrol", choices=["same_call", "other_clip"], default="same_call",
                   help="loudness gate / voice lock enrolment: the caller's first turn of the same call (default)")
    r.add_argument("--echo-input", choices=["ref", "flag"], default="ref",
                   help="echo layers: send the agent playback reference, or only the agent_speaking flag")
    s = sub.add_parser("serve")
    s.add_argument("--port", type=int, default=8096)
    s.add_argument("--test-db", action="store_true")
    sub.add_parser("disk")
    a = ap.parse_args()

    if a.cmd == "build-noisy":
        from kanglish_stt.bench.suite import NOISY_DIR, build_noisy
        d = build_noisy()
        print(f"built {d}; locking it")
        rc = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "scripts/data/lock_test_set.py"), "--name", "bench_noisy_v1",
                             "--split-dir", str(NOISY_DIR.relative_to(ROOT)), "--label",
                             "benchmark noisy set: TEST clips (test_new_speakers + test_v2) with seeded background "
                             "sounds / codecs / dropouts; never trained on"], cwd=ROOT).returncode
        return rc

    if a.cmd == "run":
        if a.model != "fake":
            busy = busy_ports()
            if busy:
                print("REFUSED: stop these first (they use the GPU): " + ", ".join(busy))
                return 2
        from kanglish_stt.bench.store import Store
        from kanglish_stt.bench.suite import PARTS, FullRun
        parts = a.parts or list(PARTS)
        bad = set(parts) - set(PARTS)
        if bad:
            print(f"unknown parts {sorted(bad)}; choose from {PARTS}")
            return 2
        from kanglish_stt.bench.runner import parse_overrides
        store = Store(test=a.test_db)
        rid = FullRun(a.model, store, parts, a.limit, a.label, overrides=parse_overrides(a.set),
                      conditions=a.conditions, stream_levels=a.streams, scored_only=a.scored_only,
                      enrol=a.enrol, echo_input=a.echo_input).run()
        print(f"run {rid} done")
        return 0

    if a.cmd == "serve":
        import uvicorn

        from kanglish_stt.bench.dashboard import create_dashboard
        app = create_dashboard(test_db=a.test_db)
        print(f"Benchmark dashboard: open http://127.0.0.1:{a.port}  (Ctrl+C to stop)", flush=True)
        uvicorn.run(app, host="127.0.0.1", port=a.port, log_level="warning")
        return 0

    if a.cmd == "disk":
        from kanglish_stt.bench.dashboard import disk_usage
        import json
        print(json.dumps(disk_usage(False), indent=1))
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
