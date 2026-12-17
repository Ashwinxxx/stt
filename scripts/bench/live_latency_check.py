"""Wall-clock latency of the running live service (demo or serve_stt), streaming clips in REAL TIME (20 ms frames).

    .venv\\Scripts\\python.exe -X utf8 scripts\\bench\\live_latency_check.py [--url ws://127.0.0.1:8092/v1/stream] [--n 20]

Clips: the first N of test_new_speakers (8 kHz telephone) with 0.25 s of quiet before and 1.2 s after. Per turn:
end of speech (the final's end minus the endpointer's 0.2 s end pad) -> the last final_candidate received, and -> the
final received, measured on this machine's clock (includes the silence wait, decoding, post-processing, the network
hop and the event loop). Numbers only, printed and written to experiments/<today>_turn_latency/live_check.json.
"""
import argparse
import asyncio
import json
import sys
import time
from datetime import date
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from kanglish_stt.audio import load_mono, resample  # noqa: E402

SR = 8000


async def stream(url, x):
    import websockets
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()
    sent, got = {}, []
    async with websockets.connect(f"{url}?sample_rate={SR}&slots=1") as ws:
        await ws.recv()

        async def reader():
            while True:
                e = json.loads(await ws.recv())
                got.append((time.perf_counter(), e))
                if e["type"] == "end":
                    return
        task = asyncio.create_task(reader())
        t0 = time.perf_counter()
        for k, i in enumerate(range(0, len(pcm), 320)):
            await asyncio.sleep(max(0.0, t0 + k * 0.02 - time.perf_counter()))
            await ws.send(pcm[i:i + 320])
            sent[i // 2 + 160] = time.perf_counter()
        await ws.send("end")
        await task
    idx = np.array(sorted(sent))
    wall = np.array([sent[i] for i in idx])
    rows = []
    for t, e in got:
        if e["type"] != "final" or e.get("joined"):
            continue
        end_sample = (e["end"] - 0.2) * SR
        t_end = wall[min(np.searchsorted(idx, end_sample), len(wall) - 1)]
        cands = [(tc, c) for tc, c in got if c["type"] == "final_candidate" and c["utterance"] == e["utterance"] and tc <= t]
        rows.append({"stt_ms": round(1000 * (cands[-1][0] - t_end), 1) if cands else None,
                     "eot_ms": round(1000 * (t - t_end), 1), "server_stt_ms": e.get("stt_latency_ms"),
                     "server_eot_ms": e.get("eot_latency_ms"), "reason": (e.get("end_of_turn") or {}).get("reason")})
    return rows, sum(1 for _, e in got if e["type"] == "candidate_cancelled")


async def main(a):
    rows_all, cancelled = [], 0
    clips = [json.loads(l) for l in open(ROOT / "data/work/manifests/new_speakers/test_tel.jsonl", encoding="utf-8")][:a.n]
    rng = np.random.default_rng(0)
    for r in clips:
        s, sr = load_mono(ROOT / r["audio_filepath"])
        x = resample(s, sr, SR).astype(np.float32)
        quiet = lambda n: (2e-4 * rng.standard_normal(n)).astype(np.float32)  # noqa: E731
        rows, c = await stream(a.url, np.concatenate([quiet(2000), x, quiet(int(1.2 * SR))]))
        rows_all += rows
        cancelled += c
    stt = [r["stt_ms"] for r in rows_all if r["stt_ms"] is not None]
    eot = [r["eot_ms"] for r in rows_all]
    pct = lambda v, q: round(float(np.percentile(v, q)), 1) if v else None  # noqa: E731
    out = {"clips": len(clips), "turns": len(rows_all), "cancelled_candidates": cancelled,
           "stt_wall_ms": {"p50": pct(stt, 50), "p90": pct(stt, 90), "max": max(stt) if stt else None},
           "end_of_turn_wall_ms": {"p50": pct(eot, 50), "p90": pct(eot, 90)},
           "turns_without_candidate": sum(r["stt_ms"] is None for r in rows_all)}
    print(json.dumps(out, indent=1))
    od = ROOT / f"experiments/{date.today().isoformat()}_turn_latency"
    od.mkdir(parents=True, exist_ok=True)
    (od / "live_check.json").write_text(json.dumps(out, indent=1), encoding="utf-8")


if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]):   # answer --help without doing any work (tests/unit/test_script_help_safety.py)
        print(__doc__)
        sys.exit(0)
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="ws://127.0.0.1:8092/v1/stream")
    ap.add_argument("--n", type=int, default=20)
    asyncio.run(main(ap.parse_args()))
