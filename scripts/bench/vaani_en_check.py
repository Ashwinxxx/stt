"""Vaani English, model only (no endpointer / post-processing): WER and English words written in Kannada script.

    .venv\\Scripts\\python.exe -X utf8 scripts\\bench\\vaani_en_check.py sv1_D sv1_F [--ckpt-dir DIR --base sv1_D]

150 clips of the Vaani English test subset (fixed sample, seed 1: the same clips as the 2026-11-12 sv1_E check),
16 kHz, fp32, CUDA-graph decoder (SraVaani1Nemo). Models: tags of models/finetuned/<tag>.nemo, or with --ckpt-dir every
*.ckpt in DIR loaded into the --base model (per-epoch weights saved with train.save_every_epoch).
Benchmark: diagnosis only, never used for training or model selection.
Numbers to experiments/<today>_vaani_en/<tag>.json; texts to data/work/diag/vaani_en/ (git-ignored).
"""
import argparse
import json
import random
import re
import sys
from datetime import date
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from kanglish_stt.audio import load_mono, to_clean16k  # noqa: E402
from kanglish_stt.benchmarks import BENCHMARKS, wer  # noqa: E402

KN = re.compile(r"[ಀ-೿]")


def measure(tag, m, rows, X, od, wd):
    hyp = [m.transcribe_detailed(x)[0] for x in X]
    refs = [r["text"].lower() for r in rows]
    toks = [t for h in hyp for t in h.split()]
    share = [sum(bool(KN.search(t)) for t in h.split()) / max(1, len(h.split())) for h in hyp]
    out = {"model": tag, "clips": len(rows), "wer": wer(refs, [h.lower() for h in hyp])["wer"],
           "tokens": len(toks), "ref_tokens": sum(len(r.split()) for r in refs),
           "kannada_script_tokens": sum(bool(KN.search(t)) for t in toks),
           "clips_mostly_kannada_script": sum(s > 0.5 for s in share), "empty": sum(not h.strip() for h in hyp)}
    print(out, flush=True)
    (od / f"{tag}.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    (wd / f"{tag}.json").write_text(json.dumps([{"id": r["id"], "hyp": h} for r, h in zip(rows, hyp)],
                                               ensure_ascii=False, indent=0), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("models", nargs="*")
    ap.add_argument("--ckpt-dir")
    ap.add_argument("--base")
    a = ap.parse_args()
    import torch
    from kanglish_stt.models.sravaani1_nemo import SraVaani1Nemo
    rows = sorted(random.Random(1).sample(BENCHMARKS["vaani_english"](), 150), key=lambda r: r["id"])
    X = [to_clean16k(*load_mono(r["audio"])).astype(np.float32) for r in rows]
    od = ROOT / f"experiments/{date.today().isoformat()}_vaani_en"
    wd = ROOT / "data/work/diag/vaani_en"
    od.mkdir(parents=True, exist_ok=True), wd.mkdir(parents=True, exist_ok=True)
    for tag in a.models:
        m = SraVaani1Nemo(ROOT / f"models/finetuned/{tag}.nemo", name=tag, dtype="float32")
        measure(tag, m, rows, X, od, wd)
        del m
        torch.cuda.empty_cache()
    if a.ckpt_dir:
        for ck in sorted(Path(a.ckpt_dir).glob("*.ckpt")):
            # a FRESH model per checkpoint, weights loaded before its first transcription: loading new weights into a
            # model that has already decoded gave wrong results (2026-11-13: the last epoch, identical weights to the
            # exported model, scored 93% WER instead of 24%; the decoder keeps state from its first run)
            m = SraVaani1Nemo(ROOT / f"models/finetuned/{a.base}.nemo", name=a.base, dtype="float32")
            # our own checkpoint (written by finetune_nemo.py): holds OmegaConf objects, so weights_only=False
            m.model.load_state_dict(torch.load(ck, map_location="cpu", weights_only=False)["state_dict"])
            m.model.change_decoding_strategy(m.model.cfg.decoding, verbose=False)  # rebuild the decoder
            measure(f"{a.base}_{ck.stem.replace('epepoch=', 'epoch')}", m, rows, X, od, wd)
            del m
            torch.cuda.empty_cache()
    return 0


if __name__ == "__main__":
    sys.exit(main())
