"""Phase 1 smoke test: torch sees the GPU and a small random NeMo Conformer runs on it.

No model download and no audio needed. Run inside the container:
    python scripts/tools/gpu_smoke_test.py
"""
import sys
import time

import torch


def main() -> int:
    print(f"python {sys.version.split()[0]}  torch {torch.__version__}  cuda build {torch.version.cuda}")
    if not torch.cuda.is_available():
        print("FAIL: torch.cuda.is_available() is False")
        return 1
    dev = torch.device("cuda:0")
    print(f"device: {torch.cuda.get_device_name(dev)}  capability {torch.cuda.get_device_capability(dev)}")

    import nemo
    from nemo.collections.asr.modules import ConformerEncoder

    print(f"nemo {nemo.__version__}")
    # Roughly the shape of a small Conformer: 80 mel features, 4 layers, d_model 176.
    enc = ConformerEncoder(feat_in=80, n_layers=4, d_model=176, n_heads=4, subsampling_factor=4).to(dev).eval()
    batch, frames = 2, 1000  # 1000 frames at a 10 ms hop = 10 s of audio
    feats = torch.randn(batch, 80, frames, device=dev)
    lengths = torch.full((batch,), frames, device=dev, dtype=torch.long)

    torch.cuda.reset_peak_memory_stats(dev)
    with torch.inference_mode(), torch.autocast("cuda", dtype=torch.float16):
        enc(audio_signal=feats, length=lengths)  # warm-up
        torch.cuda.synchronize()
        t0 = time.perf_counter()
        out, out_len = enc(audio_signal=feats, length=lengths)
        torch.cuda.synchronize()
        ms = (time.perf_counter() - t0) * 1000

    peak_mb = torch.cuda.max_memory_allocated(dev) / 2**20
    print(f"encoder out {tuple(out.shape)} dtype {out.dtype}  lengths {out_len.tolist()}")
    print(f"forward {ms:.1f} ms  peak VRAM {peak_mb:.0f} MiB")
    print("PASS")
    return 0


if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]):   # answer --help without doing any work (tests/unit/test_script_help_safety.py)
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
