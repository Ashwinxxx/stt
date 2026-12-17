"""Per-utterance model latency of a fine-tuned SraVaani-1.0 (.nemo) on test_new_speakers, one config per process.

    .venv\\Scripts\\python.exe scripts\\bench\\latency_bench.py sv1_D --graph on --dtype float32 [--limit N]

- Loads the model exactly as the service / voice tool do (SraVaani1Nemo), then forces the decoder setting asked for
  (--graph on|off), reports which greedy TDT computer NeMo actually built (CUDA graphs or not).
- Warm-up 1/2/4/8 s noise (as the service), then every clip of test_new_speakers/test_tel.jsonl (8 kHz telephone copy,
  up-sampled to 16 kHz as the pipeline does): pass "cold" = first time this process sees the clip's length,
  pass "warm" = the same clips again. 2 streams: two threads share the model behind one lock (as the service), and
  latency = queueing + model time.
- Transcripts go to data/work/latency/ (git-ignored: they contain speech text); only numbers go to experiments/.
"""
import argparse
import json
import sys
import threading
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from kanglish_stt.audio import load_mono, to_clean16k  # noqa: E402


def pct(xs, f):
    xs = sorted(xs)
    return round(1000 * xs[min(len(xs) - 1, int(f * (len(xs) - 1)))], 1) if xs else None


def stats(xs):
    return {"n": len(xs), "p50_ms": pct(xs, .5), "p90_ms": pct(xs, .9), "max_ms": pct(xs, 1.0)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("model")
    ap.add_argument("--graph", choices=["on", "off"], default="on")
    ap.add_argument("--dtype", default="float32")
    ap.add_argument("--limit", type=int)
    a = ap.parse_args()

    import torch
    from omegaconf import open_dict
    from kanglish_stt.models.sravaani1_nemo import SraVaani1Nemo

    m = SraVaani1Nemo(ROOT / f"models/finetuned/{a.model}.nemo", name=a.model,
                      dtype="float32" if a.dtype == "bfloat16" else a.dtype)
    if a.dtype == "bfloat16":  # bench only: features fp32, encoder / decoder / joint in bf16 (as fp16 does)
        m.dtype = torch.bfloat16
        m.model.encoder.to(torch.bfloat16), m.model.decoder.to(torch.bfloat16), m.model.joint.to(torch.bfloat16)
    dc = m.model.cfg.decoding.copy()
    with open_dict(dc):
        dc.greedy.use_cuda_graph_decoder = a.graph == "on"
    m.model.change_decoding_strategy(dc, verbose=False)
    comp = getattr(getattr(m.model.decoding, "decoding", None), "decoding_computer", None) or \
        getattr(getattr(m.model.decoding, "decoding", None), "_decoding_computer", None)
    decoder_info = {"use_cuda_graph_decoder": bool(m.model.cfg.decoding.greedy.get("use_cuda_graph_decoder")),
                    "decoding_class": type(m.model.decoding.decoding).__name__,
                    "computer": type(comp).__name__ if comp is not None else None,
                    "cuda_graphs_mode": str(getattr(comp, "cuda_graphs_mode", None))}
    print("decoder", decoder_info, flush=True)

    for s in (1.0, 2.0, 4.0, 8.0):
        m.transcribe_detailed((0.01 * np.random.default_rng(0).standard_normal(int(16000 * s))).astype(np.float32))

    rows = [json.loads(l) for l in open(ROOT / "data/work/manifests/new_speakers/test_tel.jsonl", encoding="utf-8")]
    rows = rows[:a.limit] if a.limit else rows
    audio = []
    for r in rows:
        s, sr = load_mono(ROOT / r["audio_filepath"])
        audio.append(to_clean16k(s, sr).astype(np.float32))

    out = {"model": a.model, "graph": a.graph, "dtype": a.dtype, "decoder": decoder_info, "clips": len(rows),
           "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None}
    texts = {}
    for phase in ("cold", "warm"):
        tot, dec = [], []
        for r, x in zip(rows, audio):
            t, d = m.transcribe_detailed(x)
            tot.append(d["model_seconds"]), dec.append(d["stage_seconds"]["decode"])
            texts[r["id"]] = t
        out[f"1_stream_{phase}"] = {**stats(tot), "decode": stats(dec)}
        print(phase, out[f"1_stream_{phase}"], flush=True)

    lock, lat = threading.Lock(), []

    def stream(k):
        for x in audio[k::2]:
            t0 = time.perf_counter()
            with lock:
                m.transcribe_detailed(x)
            lat.append(time.perf_counter() - t0)
    th = [threading.Thread(target=stream, args=(k,)) for k in range(2)]
    [t.start() for t in th]
    [t.join() for t in th]
    out["2_stream_warm"] = stats(lat)
    print("2 streams", out["2_stream_warm"], flush=True)

    wd = ROOT / "data/work/latency"
    wd.mkdir(parents=True, exist_ok=True)
    tag = f"{a.model}_{a.graph}_{a.dtype}"
    (wd / f"{tag}_texts.json").write_text(json.dumps(texts, ensure_ascii=False), encoding="utf-8")
    ed = ROOT / f"experiments/{__import__('datetime').date.today().isoformat()}_latency"
    ed.mkdir(parents=True, exist_ok=True)
    (ed / f"{tag}.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("wrote", ed / f"{tag}.json", flush=True)


if __name__ == "__main__":
    main()
