"""Rebuild a trainable NeMo model from the SraVaani-1.0 TorchScript export (models/sravaani_1/model-asr.fp16.ts).

The export is unfrozen: its weights are real parameters under NeMo's own module names (encoder.* = ConformerEncoder,
decoder_joint.decoder.* = RNNTDecoder, decoder_joint.joint.* = RNNTJoint). What the weights don't say was read from
the graph and its constants (2026-11-04):
  - FastConformer: 17 layers, d_model 1024, 8 heads, ff 4096, conv kernel 9, batch norm, Swish, rel_pos with untied
    biases, pos_emb_max_len 5000 (pe has 2*5000-1 rows), xscaling on (x * 32 = sqrt(1024)), full attention (mask all
    ones), dw_striding subsampling x8 with 256 channels (Conv2d/ReLU/DW/PW/ReLU/DW/PW/ReLU).
  - TDT: prediction net 1-layer LSTM 640, embed 5001 (blank = 5000 used as pad), joint 640 + ReLU, 5000 + 1 + 5
    outputs, durations 0..4. No CTC head in the export.
  - Preprocessor (preproc.pt): 16 kHz, n_fft 512, win 400, hop 160, preemph 0.97, power 2, log (add 2^-24), 128 mels,
    per-feature normalisation (constant 1e-5).
  - Tokenizer: the shipped SentencePiece model (5000 pieces, Latin and Kannada).

The original is never modified. Output: models/sravaani1_nemo/sravaani1_fp32.nemo (fp32: the fp16 weights widened
losslessly, for training). It was checked against the TorchScript export on 2026-11-04 (experiments/2026-11-04_sravaani1_rebuild/verify.json:
every fp32 transcript identical; the check script is in git tag stt-pre-cleanup).

    .venv\\Scripts\\python.exe scripts\\train\\rebuild_sravaani1_nemo.py
"""
import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _d in ("run", "bench", "data", "train", "ops", "tools"):   # scripts import each other across folders
    sys.path.insert(0, str(ROOT / "scripts" / _d))
import network_audit  # noqa: E402,F401

SRC = ROOT / "models" / "sravaani_1"
OUT_DIR = ROOT / "models" / "sravaani1_nemo"
OUT = OUT_DIR / "sravaani1_fp32.nemo"


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def config(tokenizer_dir: Path, pp: dict) -> dict:
    meta = json.loads((SRC / "config.json").read_text(encoding="utf-8"))
    vocab, durations = meta["vocab_size"], meta["durations"]
    sr = pp["sample_rate"]
    return {
        "sample_rate": sr,
        "tokenizer": {"dir": str(tokenizer_dir), "type": "bpe"},
        "preprocessor": {
            "_target_": "nemo.collections.asr.modules.AudioToMelSpectrogramPreprocessor",
            "sample_rate": sr, "normalize": pp["normalize"], "window_size": pp["win_length"] / sr,
            "window_stride": pp["hop_length"] / sr, "window": "hann", "features": meta["feat_in"],
            "n_fft": pp["n_fft"], "log": pp["log"], "frame_splicing": 1, "dither": 1e-5, "pad_to": 0,
            "pad_value": pp["pad_value"], "mag_power": pp["mag_power"], "preemph": pp["preemph"],
            "log_zero_guard_type": pp["log_zero_guard_type"], "log_zero_guard_value": pp["log_zero_guard_value"]},
        "spec_augment": {
            "_target_": "nemo.collections.asr.modules.SpectrogramAugmentation",
            "freq_masks": 2, "time_masks": 10, "freq_width": 27, "time_width": 0.05},
        "encoder": {
            "_target_": "nemo.collections.asr.modules.ConformerEncoder",
            "feat_in": meta["feat_in"], "feat_out": -1, "n_layers": 17, "d_model": meta["enc_d_model"],
            "subsampling": "dw_striding", "subsampling_factor": meta["subsampling_factor"],
            "subsampling_conv_channels": 256, "causal_downsampling": False, "ff_expansion_factor": 4,
            "self_attention_model": "rel_pos", "n_heads": 8, "att_context_size": [-1, -1], "xscaling": True,
            "untie_biases": True, "pos_emb_max_len": 5000, "conv_kernel_size": 9, "conv_norm_type": "batch_norm",
            "conv_context_size": None, "dropout": 0.1, "dropout_pre_encoder": 0.1, "dropout_emb": 0.0,
            "dropout_att": 0.1},
        "decoder": {
            "_target_": "nemo.collections.asr.modules.RNNTDecoder",
            "normalization_mode": None, "random_state_sampling": False, "blank_as_pad": True,
            "vocab_size": vocab,
            "prednet": {"pred_hidden": meta["pred_hidden"], "pred_rnn_layers": meta["pred_rnn_layers"],
                        "t_max": None, "dropout": 0.2}},
        "joint": {
            "_target_": "nemo.collections.asr.modules.RNNTJoint",
            "log_softmax": None, "preserve_memory": False, "fuse_loss_wer": True, "fused_batch_size": 4,
            "num_classes": vocab, "num_extra_outputs": len(durations),
            "jointnet": {"joint_hidden": 640, "activation": "relu", "dropout": 0.2,
                         "encoder_hidden": meta["enc_d_model"], "pred_hidden": meta["pred_hidden"]}},
        "model_defaults": {"enc_hidden": meta["enc_d_model"], "pred_hidden": meta["pred_hidden"],
                           "joint_hidden": 640, "tdt_durations": durations, "num_tdt_durations": len(durations)},
        "decoding": {"strategy": "greedy_batch", "model_type": "tdt", "durations": durations,
                     "greedy": {"max_symbols": meta["max_symbols"]}},
        "loss": {"loss_name": "tdt",
                 "tdt_kwargs": {"fastemit_lambda": 0.0, "clamp": -1.0, "durations": durations,
                                "sigma": 0.02, "omega": 0.1}},
        "optim": {"name": "adamw", "lr": 1e-5, "betas": [0.9, 0.98], "weight_decay": 1e-3},
    }


def main() -> int:
    import torch
    from omegaconf import OmegaConf
    from nemo.collections.asr.models import EncDecRNNTBPEModel

    ts_path = SRC / "model-asr.fp16.ts"
    before = sha256(ts_path)
    ts = torch.jit.load(str(ts_path), map_location="cpu")
    src = {k: v.float() if v.is_floating_point() else v for k, v in ts.state_dict().items()}
    pp = torch.load(SRC / "preproc.pt", map_location="cpu")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tok_dir = OUT_DIR / "tokenizer"
    tok_dir.mkdir(exist_ok=True)
    shutil.copy2(SRC / "tokenizer.model", tok_dir / "tokenizer.model")
    import sentencepiece as spm
    sp = spm.SentencePieceProcessor(model_file=str(tok_dir / "tokenizer.model"))
    (tok_dir / "vocab.txt").write_text("\n".join(sp.id_to_piece(i) for i in range(sp.get_piece_size())) + "\n",
                                       encoding="utf-8")

    model = EncDecRNNTBPEModel(cfg=OmegaConf.create(config(tok_dir, pp["params"])))
    assert model.tokenizer.vocab_size == 5000, model.tokenizer.vocab_size

    rename = {"encoder.": "encoder.", "decoder_joint.decoder.": "decoder.", "decoder_joint.joint.": "joint."}
    mapped = {}
    for k, v in src.items():
        pre = next(p for p in rename if k.startswith(p))
        mapped[rename[pre] + k[len(pre):]] = v
    own = model.state_dict()
    shape_mismatch = [k for k, v in mapped.items() if k in own and tuple(own[k].shape) != tuple(v.shape)]
    missing = [k for k in own if k not in mapped and not k.startswith("preprocessor.")]
    unexpected = [k for k in mapped if k not in own]
    # pe is a non-persistent buffer in some NeMo versions: rebuilt from the same formula; checked below
    pe_src = mapped.pop("encoder.pos_enc.pe", None)
    unexpected = [k for k in unexpected if k != "encoder.pos_enc.pe"]
    print(f"params: {len(mapped)} mapped, {len(missing)} missing, {len(unexpected)} unexpected, "
          f"{len(shape_mismatch)} shape mismatches")
    for name, lst in (("missing", missing), ("unexpected", unexpected), ("shape mismatch", shape_mismatch)):
        for k in lst[:20]:
            print(f"  {name}: {k}")
    if missing or unexpected or shape_mismatch:
        return 1
    model.load_state_dict(mapped, strict=False)
    if pe_src is not None:
        pe_own = model.encoder.pos_enc.pe
        diff = (pe_own.float().cpu() - pe_src).abs().max().item()
        print(f"positional table: rebuilt vs export max |diff| {diff:.2e} (export stores it in fp16)")
        with torch.no_grad():
            model.encoder.pos_enc.pe.copy_(pe_src.to(pe_own.dtype))

    # filterbank: NeMo's own (librosa slaney) vs the shipped one
    fb_own = model.preprocessor.featurizer.fb.float().cpu()
    fb_src = pp["fb"].float()
    print(f"mel filterbank: max |diff| {(fb_own - fb_src).abs().max().item():.2e}; "
          f"window max |diff| {(model.preprocessor.featurizer.window.float().cpu() - pp['window'].float()).abs().max().item():.2e}")
    with torch.no_grad():
        model.preprocessor.featurizer.fb.copy_(fb_src.to(model.preprocessor.featurizer.fb.dtype))

    model.save_to(str(OUT))
    after = sha256(ts_path)
    assert before == after, "original export changed"
    info = {"source": str(ts_path.relative_to(ROOT)), "source_sha256": before, "nemo": str(OUT.relative_to(ROOT)),
            "nemo_sha256": sha256(OUT), "params_m": round(sum(p.numel() for p in model.parameters()) / 1e6, 1)}
    (OUT_DIR / "rebuild.json").write_text(json.dumps(info, indent=1), encoding="utf-8")
    print(json.dumps(info, indent=1))
    return 0


if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]):   # answer --help without doing any work (tests/unit/test_script_help_safety.py)
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
