"""Load the rebuilt SraVaani-1.0 NeMo model (scripts/train/rebuild_sravaani1_nemo.py) so it computes what the export does.

NeMo >= 2.4 masks padded frames between the subsampling convolutions (MaskedConvSequential); the NeMo that exported
SraVaani-1.0 did not, and every clip has one such frame (features have len//hop + 1 frames, length len//hop). With
masking on, encoder outputs differ by up to ~10% and some transcripts change, so the old, unmasked subsampling is
restored here for inference AND training (the model was trained that way).
"""
from pathlib import Path

import torch
from torch import nn

ROOT = Path(__file__).resolve().parents[3]
NEMO = ROOT / "models" / "sravaani1_nemo" / "sravaani1_fp32.nemo"


class UnmaskedConvSequential(nn.Sequential):
    """MaskedConvSequential without the masks: same layers, same output lengths."""

    def forward(self, x, lengths):
        from nemo.collections.asr.parts.submodules.subsampling import calculate_conv_output_size

        x = x.unsqueeze(1)
        current = lengths.clone().float()
        for layer in self:
            x = layer(x)
            if hasattr(layer, "stride") and layer.stride != (1, 1):
                padding = (layer._left_padding, layer._right_padding) if hasattr(layer, "_left_padding") \
                    else layer.padding
                current = calculate_conv_output_size(current, layer.kernel_size[0], layer.stride[0], padding)
        return x, current.long()


def unmask_subsampling(model) -> None:
    conv = model.encoder.pre_encode.conv
    if type(conv).__name__ == "MaskedConvSequential":
        conv.__class__ = UnmaskedConvSequential


def load(nemo: Path = NEMO, device: str = "cuda"):
    from nemo.collections.asr.models import ASRModel

    model = ASRModel.restore_from(str(nemo), map_location=device)
    unmask_subsampling(model)
    return model.eval()


def transcribe(model, samples_16k, dtype=torch.float32) -> str:
    """Greedy TDT on one 16 kHz clip (features in fp32, encoder/decoder in the model's dtype)."""
    dev = next(model.parameters()).device
    with torch.no_grad():
        x = torch.as_tensor(samples_16k, dtype=torch.float32, device=dev).unsqueeze(0)
        f, fl = model.preprocessor(input_signal=x, length=torch.tensor([x.shape[1]], device=dev))
        e, el = model.encoder(audio_signal=f.to(dtype), length=fl)
        hyp = model.decoding.rnnt_decoder_predictions_tensor(encoder_output=e, encoded_lengths=el,
                                                             return_hypotheses=True)
    h = hyp[0] if isinstance(hyp, (list, tuple)) else hyp
    h = h[0] if isinstance(h, list) else h
    return (h.text if isinstance(h.text, str) else model.tokenizer.ids_to_text(h.y_sequence.tolist())).strip()


class SraVaani1Nemo:
    """The rebuilt (or fine-tuned) model for the voice test tool: same interface as SraVaani1.transcribe_detailed."""

    def __init__(self, nemo: Path = NEMO, name: str | None = None, dtype: str = "float16"):
        import hashlib

        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.model = load(nemo, self.device)
        self.dtype = torch.float16 if dtype == "float16" and self.device == "cuda" else torch.float32
        if self.dtype == torch.float16:  # features stay fp32 (as in training); encoder / decoder / joint in fp16
            self.model.encoder.half(), self.model.decoder.half(), self.model.joint.half()
        self._set_decoding()
        self.name = name or Path(nemo).stem
        h = hashlib.sha256()
        with open(nemo, "rb") as f:
            for b in iter(lambda: f.read(1 << 20), b""):
                h.update(b)
        self.version = f"{h.hexdigest()[:12]}-{'fp16' if self.dtype == torch.float16 else 'fp32'}"

    def _set_decoding(self) -> None:
        """Greedy TDT decoding with word confidence; no phrase boosting (removed 2026-11-21)."""
        from omegaconf import open_dict

        dc = self.model.cfg.decoding.copy()
        with open_dict(dc):
            dc.confidence_cfg = {"preserve_frame_confidence": True, "preserve_word_confidence": True,
                                 "preserve_token_confidence": True,
                                 "exclude_blank": True, "aggregation": "min", "method_cfg": {"name": "max_prob"}}
            dc.greedy.preserve_frame_confidence = True
            dc.greedy.confidence_method_cfg = {"name": "max_prob"}
            # 2026-11-11: sv1_D.nemo saved use_cuda_graph_decoder=False (a training-only workaround: batched validation
            # decoding crashed). Single-stream inference uses NeMo's CUDA-graph TDT decoder again; weights untouched.
            dc.greedy.use_cuda_graph_decoder = True
            dc.greedy.pop("boosting_tree", None)
            dc.greedy.boosting_tree_alpha = 0.0
        self.model.change_decoding_strategy(dc, verbose=False)


    def transcribe_detailed(self, samples_16k) -> tuple[str, dict]:
        import time

        def sync():
            if self.device == "cuda":
                torch.cuda.synchronize()
        m, times = self.model, {}
        if self.device == "cuda":
            torch.cuda.reset_peak_memory_stats()
            base = torch.cuda.memory_allocated()
        with torch.no_grad():
            sync()
            t0 = time.perf_counter()
            x = torch.as_tensor(samples_16k, dtype=torch.float32, device=self.device).unsqueeze(0)
            f, fl = m.preprocessor(input_signal=x, length=torch.tensor([x.shape[1]], device=self.device))
            sync()
            t1 = time.perf_counter()
            e, el = m.encoder(audio_signal=f.to(self.dtype), length=fl)
            sync()
            t2 = time.perf_counter()
            hyp = m.decoding.rnnt_decoder_predictions_tensor(encoder_output=e, encoded_lengths=el,
                                                                 return_hypotheses=True)  # computes word confidence
            sync()
            t3 = time.perf_counter()
        h = hyp[0] if isinstance(hyp, (list, tuple)) else hyp
        h = h[0] if isinstance(h, list) else h
        text = (h.text if isinstance(h.text, str) else m.tokenizer.ids_to_text(h.y_sequence.tolist())).strip()
        wc = [round(float(c), 4) for c in (getattr(h, "word_confidence", None) or [])]
        times = {"features": t1 - t0, "encoder": t2 - t1, "decode": t3 - t2}
        peak = round(torch.cuda.max_memory_allocated() / 2**20) if self.device == "cuda" else None
        return text, {"seconds": len(samples_16k) / 16000, "model_seconds": t3 - t0, "stage_seconds": times,
                      "word_confidence": wc if len(wc) == len(text.split()) else None, "peak_gpu_mib": peak,
                      "request_gpu_mib": round((torch.cuda.max_memory_allocated() - base) / 2**20)
                      if self.device == "cuda" else None,
                      "device": self.device, "precision": str(self.dtype).replace("torch.", "")}

    def transcribe_paths(self, paths: list[str], batch_size: int = 1) -> list[str]:
        return [t for t, _ in self.transcribe_paths_detailed(paths)]

    def transcribe_paths_detailed(self, paths: list[str], batch_size: int = 1) -> list[tuple[str, list | None]]:
        """[(text, word confidence or None)] per file, one clip at a time."""
        from kanglish_stt.audio import load_mono, to_clean16k

        out = []
        for p in paths:
            s, sr = load_mono(p)
            text, d = self.transcribe_detailed(to_clean16k(s, sr))
            out.append((text, d["word_confidence"]))
        return out

