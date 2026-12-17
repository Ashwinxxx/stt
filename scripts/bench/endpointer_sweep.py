"""End-of-speech silence threshold sweep (CPU only, no model).

    .venv\\Scripts\\python.exe scripts\\bench\\endpointer_sweep.py [--thresholds 0.25 0.3 0.4 0.5]

Each labelled clip is ONE turn (one side of the conversation saying one thing). It is fed to the service endpointer
(configs/service.yaml settings, only min_silence changed) at 8 kHz telephone rate, in 20 ms frames, with 0.5 s of
the clip's own quiet line level before and 1.5 s after. Per threshold:
- bad cut  = the turn comes out as 2+ utterances that were NOT forced by max_utterance (the speaker paused longer
             than the threshold mid-turn; with the service, the LLM would get half a sentence as a final);
- end wait = silence the endpointer waited after the last speech frame before closing (the "user stopped talking ->
             final starts" cost), measured from its own frame counter.
Sets: test_new_speakers (test_tel) and dev_script_tel (dev conversations). Numbers only -> experiments/.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from kanglish_stt.audio import load_mono, resample  # noqa: E402
from kanglish_stt.service.endpointer import Endpointer  # noqa: E402
from kanglish_stt.service.pipeline import ServiceConfig  # noqa: E402

SETS = {"test_new_speakers": "data/work/manifests/new_speakers/test_tel.jsonl",
        "dev_conversations": "data/work/manifests/auto_v2/dev_script_tel.jsonl"}


def line_noise(x, n, rng):
    """Padding that sounds like this clip's own quiet line: white noise at its 10th-percentile 25 ms frame level
    (2026-11-11: a fixed 3e-4 level read as speech after clips with digital-zero stretches)."""
    f = len(x) // 200 * 200
    rms = np.sqrt(np.mean(x[:f].reshape(-1, 200).astype(np.float64) ** 2, axis=1)) if f else np.array([3e-4])
    level = max(float(np.percentile(rms, 10)), 1e-5)
    return (level * rng.standard_normal(int(n))).astype(np.float32)


def run(ep_cfg, audio8k):
    ep = Endpointer(8000, ep_cfg)
    waits, segs = [], []
    orig = ep._close

    def close(forced, trailing):
        waits.append(trailing * ep.hop / 8000)
        return orig(forced, trailing)
    ep._close = close
    for i in range(0, len(audio8k), 160):
        segs += ep.feed(audio8k[i:i + 160])
    segs += ep.flush()
    return segs, waits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--thresholds", type=float, nargs="+", default=[0.25, 0.3, 0.4, 0.5])
    a = ap.parse_args()
    base = ServiceConfig.load().endpointer
    rng = np.random.default_rng(0)
    out = {"endpointer": {k: getattr(base, k) for k in base.__dataclass_fields__}, "sets": {}}
    for name, path in SETS.items():
        rows = [json.loads(l) for l in open(ROOT / path, encoding="utf-8")]
        clips = []
        for r in rows:
            s, sr = load_mono(ROOT / r["audio_filepath"])
            x = resample(s, sr, 8000).astype(np.float32)
            clips.append(np.concatenate([line_noise(x, 4000, rng), x, line_noise(x, 12000, rng)]))
        res = {}
        for th in a.thresholds:
            cfg = type(base)(**{**{k: getattr(base, k) for k in base.__dataclass_fields__}, "min_silence": th})
            bad = lost = 0
            end_waits = []
            for x in clips:
                segs, waits = run(cfg, x)
                natural = [s for s in segs if not s.forced]
                if len(natural) >= 2:
                    bad += 1
                if not segs:
                    lost += 1
                if waits:
                    end_waits.append(waits[-1])
            ew = sorted(end_waits)
            res[str(th)] = {"clips": len(clips), "bad_cut_pct": round(100 * bad / len(clips), 2),
                            "no_utterance_pct": round(100 * lost / len(clips), 2),
                            "end_wait_ms_p50": round(1000 * ew[len(ew) // 2]) if ew else None,
                            "end_wait_ms_p90": round(1000 * ew[int(.9 * (len(ew) - 1))]) if ew else None}
            print(name, th, res[str(th)], flush=True)
        out["sets"][name] = res
    ed = ROOT / "experiments/2026-11-11_latency"
    ed.mkdir(parents=True, exist_ok=True)
    (ed / "endpointer_sweep.json").write_text(json.dumps(out, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
