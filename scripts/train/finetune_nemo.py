"""Fine-tune a NeMo hybrid ASR model (.nemo) on the automatic labels. One script, one config per run.

    .venv\\Scripts\\python.exe scripts\\train\\finetune_nemo.py --config configs/finetune/sv1_D.yaml --dry-run
    .venv\\Scripts\\python.exe scripts\\train\\finetune_nemo.py --config configs/finetune/sv1_F.yaml --smoke-steps 50
    (drop --dry-run / --smoke-steps to train; needs the .nemo in the config's init_from folder)

Order (each step stops the run on failure):
  1. leakage guard on train AND dev manifests (kanglish_stt.split_guard), as every training script must
  2. training-text manifests: punctuation removed, whitespace collapsed, "lang" added if the model needs it;
     data.extra_train_manifests appended to train (external corpora, guard-checked too); data.max_copies_per_text
     keeps at most N clips per sentence (the role-play script repeats lines 100+ times)
  3. data checks: files exist, durations, hours, steps per epoch; environment checks (GPU, numba CUDA if required)
  4. [model] restore the local .nemo (sha256 recorded before and after: the original stays untouched); tokenizer
     round trip on every label + <unk> count, with 20 examples (dry run too): refuse if more than
     max_unrepresentable_share of labels change (a Kannada-only tokenizer can't write "loan")
  5. [model] freeze: decoder_only = encoder frozen (decoder + joint + CTC train); top_encoder = also the top
     train.unfreeze_top_layers encoder layers. Frozen parts are held in eval mode every batch (the encoder has
     BatchNorm: Lightning's train() would otherwise update its running statistics). Data (with language ids for
     multi-softmax models), optimiser, CTC weight, SpecAugment; Lightning fp16 trainer
  6. [model] --smoke-steps N: N optimizer steps, no validation, nothing saved; passes if the mean loss of the last
     10 steps is below the first 10. Otherwise train with checkpoints on val_wer + early stopping, reload the BEST
     checkpoint, save .nemo to models/finetuned/. Step losses and per-epoch val_wer -> history.jsonl
  7. evaluate with the gate: scripts/bench/eval_gate.py --model <the .nemo> (separately)
Everything offline (HF_HUB_OFFLINE=1, socket guard). Nothing from test_v2 / test_v2_core / test_v2_script / test_v2_meta
can enter.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _d in ("run", "bench", "data", "train", "ops", "tools"):   # scripts import each other across folders
    sys.path.insert(0, str(ROOT / "scripts" / _d))
sys.path.insert(0, str(ROOT / "src"))
import network_audit  # noqa: E402,F401

from kanglish_stt.manifest import read_manifest  # noqa: E402
from kanglish_stt.split_guard import LeakageError, check_no_leakage  # noqa: E402

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ.setdefault("HF_HOME", str(ROOT / "models" / ".hf_home"))


def public(obj):
    """For JSON written to experiments/ (committed): paths under the repo made relative, no machine-specific prefix."""
    if isinstance(obj, dict):
        return {k: public(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [public(v) for v in obj]
    if isinstance(obj, str):
        for prefix in (str(ROOT) + "\\", str(ROOT) + "/", ROOT.as_posix() + "/"):
            if obj.startswith(prefix):
                return obj[len(prefix):].replace("\\", "/")
    return obj


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def training_text(text: str) -> str:
    """Model target: no punctuation (the style guide's scoring normalisation drops it anyway), single spaces."""
    t = re.sub(r"[.,?!;:\"'()\[\]…]", " ", text)
    return " ".join(t.split())


def _direct_checkpoint_io():
    """Checkpoints written straight to a temporary file, then renamed into place (atomic, as Lightning's own). Lightning
    builds the whole ~0.9 GB file in a memory buffer first (which grows by doubling): sv1_F's first run died there
    with MemoryError on this 16 GB machine (2026-11-17). Same content, no in-memory copy."""
    import os
    import torch
    try:
        from lightning.fabric.plugins.io.torch_io import TorchCheckpointIO
    except ImportError:
        from lightning_fabric.plugins.io.torch_io import TorchCheckpointIO

    class DirectCheckpointIO(TorchCheckpointIO):
        def save_checkpoint(self, checkpoint, path, storage_options=None):
            path = Path(path)
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + ".part")
            torch.save(checkpoint, tmp)
            os.replace(tmp, path)
    return DirectCheckpointIO()


def cap_copies(rows: list[dict], cap: int, seed: int) -> list[dict]:
    """At most `cap` clips per sentence (training text, lower-cased): the role-play script repeats some lines 100+
    times, which teaches the model to expect them. Copies from different conversations are kept first; seeded."""
    import random
    from collections import defaultdict
    groups = defaultdict(list)
    for r in rows:
        groups[training_text(r["text"]).lower()].append(r)
    rng = random.Random(seed)
    kept = set()
    for rs in groups.values():
        by_conv = defaultdict(list)
        for r in rs:
            by_conv[r.get("conversation")].append(r)
        queues = list(by_conv.values())
        for q in queues:
            rng.shuffle(q)
        rng.shuffle(queues)
        picked = []
        while len(picked) < cap and any(queues):  # one per conversation in turn
            for q in queues:
                if q and len(picked) < cap:
                    picked.append(q.pop())
        kept.update(id(r) for r in picked)
    return [r for r in rows if id(r) in kept]


EMPTY_SOURCE = "noise_empty"  # hold music / noise / line tones with an EMPTY label (sv1_D): the model must output nothing


def has_text(r: dict) -> bool:
    return bool(training_text(r["text"])) or r.get("label_source") == EMPTY_SOURCE


def prepare(cfg: dict) -> dict:
    d = cfg["data"]
    out = ROOT / d["out_dir"]
    stats = {}
    splits = [("train", "train_manifest"), ("dev", "dev_manifest")]
    if d.get("dev2_manifest"):  # second dev set (sv1_D: dev_natural_kn); checkpoint chosen on the mean of both dev WERs
        splits.append(("dev2", "dev2_manifest"))
    for split, key in splits:
        rows = read_manifest(ROOT / d[key])
        if split == "train":  # external corpora (e.g. Kannada-heavy speech), already in this manifest format
            for extra in d.get("extra_train_manifests") or []:
                rows += read_manifest(ROOT / extra)
        missing = [r["id"] for r in rows if not (ROOT / r["audio_filepath"]).exists()]
        if missing:
            raise SystemExit(f"{split}: {len(missing)} audio files missing, e.g. {missing[:3]}")
        sources = d.get("label_sources")  # None = every source in the manifest
        keep = [r for r in rows if d["min_duration"] <= r["duration"] <= d["max_duration"] and has_text(r)
                and (sources is None or r.get("label_source") in sources)]
        if split == "train" and d.get("train_max_duration"):  # memory: long clips spill the 6 GB card
            long_ = [r for r in keep if r["duration"] > d["train_max_duration"]]
            by = {}
            for r in long_:
                src = r.get("label_source") or "unknown"
                n, h = by.get(src, (0, 0.0))
                by[src] = (n + 1, round(h + r["duration"] / 3600, 3))
            keep = [r for r in keep if r["duration"] <= d["train_max_duration"]]
            stats["dropped_over_max"] = {"max_seconds": d["train_max_duration"],
                                         "by_source": {k: {"clips": n, "hours": h} for k, (n, h) in by.items()}}
        if split == "train" and d.get("max_copies_per_text"):
            before = len(keep)
            empty = [r for r in keep if r.get("label_source") == EMPTY_SOURCE]  # not "copies of one sentence"
            # augmented copies of a clip ("copy_of": the original's id; sv1_F 2026-11-17) do not count against the
            # cap: the cap is on distinct recordings of a sentence; a copy is kept exactly when its original is kept
            copies = [r for r in keep if r.get("copy_of")]
            orig = cap_copies([r for r in keep if r.get("label_source") != EMPTY_SOURCE and not r.get("copy_of")],
                              d["max_copies_per_text"], cfg["train"]["seed"])
            ids = {r["id"] for r in orig}
            kept_copies = [r for r in copies if r["copy_of"] in ids]
            keep = orig + kept_copies + empty
            stats["capped_repeats"] = {"cap": d["max_copies_per_text"], "clips_before": before, "clips_after": len(keep),
                                       "copies_kept": len(kept_copies), "copies_dropped": len(copies) - len(kept_copies)}
        nemo_rows = [{"audio_filepath": str(ROOT / r["audio_filepath"]).replace("\\", "/"), "duration": r["duration"],
                      "text": training_text(r["text"]), "id": r["id"], "label_source": r.get("label_source"),
                      **({"lang": cfg["language_id"]} if cfg.get("language_id") else {})} for r in keep]
        path = out / f"{split}.jsonl"
        out.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:  # absolute Windows paths: not via write_manifest
            for r in nemo_rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        stats[split] = {"manifest": str(path), "clips": len(keep), "dropped": len(rows) - len(keep),
                        "hours": round(sum(r["duration"] for r in keep) / 3600, 3),
                        "sources": {s: sum(r.get("label_source") == s for r in keep)
                                    for s in ("matched_transcript", "script+draft", "auto-agreed", "human")},
                        "hours_by_source": {s: round(sum(r["duration"] for r in keep if (r.get("label_source") or "?") == s)
                                                     / 3600, 3) for s in sorted({r.get("label_source") or "?" for r in keep})},
                        "latin_share": round(sum(bool(re.search("[A-Za-z]", r["text"])) for r in nemo_rows) / max(len(nemo_rows), 1), 3)}
    t = cfg["train"]
    stats["optimizer_steps_per_epoch"] = -(-stats["train"]["clips"] // (t["batch_size"] * t["accumulate_grad_batches"]))
    stats["max_steps_estimate"] = stats["optimizer_steps_per_epoch"] * t["max_epochs"]
    return stats


def tokenizer_round_trip(model, lang: str | None):
    tok = model.tokenizer
    if hasattr(tok, "tokenizers_dict"):  # AI4Bharat multilingual tokenizer: per-language BPE
        return lambda t: tok.ids_to_text(tok.text_to_ids(t, lang), lang)
    return lambda t: tok.ids_to_text(tok.text_to_ids(t))


def tokenizer_check(model, texts: list[str], max_share: float, lang: str | None) -> dict:
    rt = tokenizer_round_trip(model, lang)
    bad = [t for t in texts if rt(t).strip() != t]
    share = len(bad) / max(len(texts), 1)
    result = {"labels": len(texts), "not_representable": len(bad), "share": round(share, 3),
              "not_representable_examples": bad[:10]}
    tok = model.tokenizer
    sp = getattr(tok.tokenizers_dict[lang], "tokenizer", None) if hasattr(tok, "tokenizers_dict") else \
        getattr(tok, "tokenizer", None)
    if sp is not None and hasattr(sp, "unk_id"):  # SentencePiece: count <unk> pieces directly
        unk = sp.unk_id()
        ids = [sp.encode_as_ids(t) for t in texts]
        result["labels_with_unk"] = sum(unk in i for i in ids)
        result["unk_pieces"] = sum(i.count(unk) for i in ids)
        step = max(1, len(texts) // 20)
        result["examples"] = [{"text": t, "pieces": sp.encode_as_pieces(t), "round_trip_same": rt(t).strip() == t}
                              for t in texts[::step][:20]]
    if share > max_share:
        raise SystemExit(f"REFUSED: {len(bad)}/{len(texts)} labels ({share:.0%}) change in the tokenizer round trip. "
                         f"The tokenizer can't write these labels (e.g. Latin English words); fine-tuning would learn "
                         f"mangled text (the tokenizer can't write these labels).")
    return result


def tokenizer_numbers(tok: dict | None, cfg: dict) -> dict | None:
    """The full report (label text, pieces) goes next to the training manifests (git-ignored data/work); the returned
    numbers go to experiments/, which is committed to a public repo."""
    if tok is None:
        return None
    out = ROOT / cfg["data"]["out_dir"]
    out.mkdir(parents=True, exist_ok=True)
    (out / "tokenizer_check.json").write_text(json.dumps(tok, indent=1, ensure_ascii=False), encoding="utf-8")
    return {k: v for k, v in tok.items() if k not in ("examples", "not_representable_examples")}


def environment(cfg: dict) -> dict:
    import torch
    env = {"torch": torch.__version__, "cuda": torch.cuda.is_available(),
           "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
           "gpu_gib": round(torch.cuda.get_device_properties(0).total_memory / 2**30, 1) if torch.cuda.is_available() else 0}
    import nemo
    env["nemo"] = nemo.__version__
    try:
        from numba import cuda as numba_cuda
        env["numba_cuda"] = bool(numba_cuda.is_available())
    except Exception as e:  # noqa: BLE001
        env["numba_cuda"] = f"unavailable ({type(e).__name__})"
    return env


def main() -> int:
    if not sys.flags.utf8_mode:
        # NeMo opens manifests without an encoding: on Windows that is cp1252, which can't read Kannada. Re-run in
        # Python's UTF-8 mode (open() defaults to UTF-8) and pass the exit code through.
        import subprocess
        return subprocess.run([sys.executable, "-X", "utf8", *sys.argv]).returncode
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--smoke-steps", type=int, default=0, help="train this many optimizer steps, check the loss falls")
    args = ap.parse_args()
    import yaml
    cfg = yaml.safe_load((ROOT / args.config).read_text(encoding="utf-8"))
    d, t = cfg["data"], cfg["train"]

    try:  # 1. leakage guard
        guard = check_no_leakage([ROOT / d["train_manifest"], ROOT / d["dev_manifest"],
                                  *([ROOT / d["dev2_manifest"]] if d.get("dev2_manifest") else []),
                                  *[ROOT / m for m in d.get("extra_train_manifests") or []]])
    except LeakageError as e:
        print(e)
        print("REFUSING TO TRAIN.")
        return 3
    print(f"leakage guard PASSED: {guard['train_entries']} train/dev entries vs {list(guard['locks'])}")

    stats = prepare(cfg)  # 2-3
    env = environment(cfg)
    print(json.dumps({"data": stats, "environment": env}, indent=1, ensure_ascii=False))
    problems = []
    if not env["cuda"]:
        problems.append("no CUDA GPU")
    if cfg.get("requires_numba_cuda") and env["numba_cuda"] is not True:
        problems.append("numba CUDA not available (RNNT/TDT loss GPU kernels): needs numba-cuda[cu12] in this venv "
                        "(dependency change: ask first)")
    nemo_files = sorted((ROOT / cfg["init_from"]).glob("*.nemo")) if (ROOT / cfg["init_from"]).exists() else []
    if not nemo_files:
        problems.append(f"no .nemo in {cfg['init_from']} ({cfg.get('waiting_for', 'model not downloaded')})")
    smoke = args.smoke_steps
    exp = ROOT / cfg["output"]["experiment_dir"] / (f"{date.today().isoformat()}_{cfg['name']}"
                                                    + ("_smoke" if smoke else "_dryrun" if args.dry_run else ""))
    exp.mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / args.config, exp / "config.yaml")
    (exp / "leakage_guard.json").write_text(json.dumps(public(guard), indent=1, default=str), encoding="utf-8")
    if args.dry_run:
        tok = None
        if nemo_files:  # the tokenizer check needs the model's tokenizer (CPU, ~20 s)
            import nemo.collections.asr as nemo_asr
            model = nemo_asr.models.ASRModel.restore_from(str(nemo_files[0]), map_location="cpu")
            texts = [json.loads(l)["text"] for l in open(stats["train"]["manifest"], encoding="utf-8")]
            tok = tokenizer_check(model, texts, 1.0, cfg.get("language_id"))  # full report first, then the limit
            if tok["share"] > d["max_unrepresentable_share"]:
                problems.append(f"{tok['not_representable']}/{tok['labels']} labels change in the tokenizer round "
                                f"trip (limit {d['max_unrepresentable_share']:.0%}), e.g. "
                                f"{tok['not_representable_examples'][:3]}")
        (exp / "dry_run.json").write_text(json.dumps(public({"data": stats, "environment": env,
                                                      "tokenizer": tokenizer_numbers(tok, cfg),
                                                      "problems": [p[:200] for p in problems]}), indent=1),
                                          encoding="utf-8")
        if tok:
            print(f"tokenizer round trip: {tok['labels'] - tok['not_representable']}/{tok['labels']} unchanged, "
                  f"labels with <unk>: {tok.get('labels_with_unk')} ({tok.get('unk_pieces')} pieces)")
        print(f"DRY RUN: config, data and guard OK. Effective batch {t['batch_size'] * t['accumulate_grad_batches']}, "
              f"precision {t['precision']}, mode {t['mode']}. Blocking a real run: {problems or 'nothing'}. "
              f"Report: {exp / 'dry_run.json'}")
        return 0
    if problems:
        print("REFUSED: " + "; ".join(problems))
        return 2

    try:  # NeMo >= 2 uses lightning.pytorch; the AI4Bharat fork (1.23) uses pytorch_lightning
        import lightning.pytorch as pl
        from lightning.pytorch.callbacks import Callback, EarlyStopping, ModelCheckpoint
    except ImportError:
        import pytorch_lightning as pl
        from pytorch_lightning.callbacks import Callback, EarlyStopping, ModelCheckpoint
    import torch
    from omegaconf import OmegaConf, open_dict
    import nemo.collections.asr as nemo_asr

    pl.seed_everything(t["seed"])
    init_sha = sha256(nemo_files[0])
    model = nemo_asr.models.ASRModel.restore_from(str(nemo_files[0]), map_location="cpu")
    if cfg.get("unmasked_subsampling"):  # rebuilt SraVaani-1.0: compute what the export computes (see the module)
        from kanglish_stt.models.sravaani1_nemo import unmask_subsampling
        unmask_subsampling(model)
    if t.get("no_cuda_graph_decoder"):  # 2026-11-10: batched TDT greedy decoding (validation WER) crashed with a CUDA
        dc = model.cfg.decoding.copy()  # illegal memory access in NeMo's CUDA-graph decoder; plain loop decoder instead
        with open_dict(dc):
            dc.greedy.use_cuda_graph_decoder = False
        model.change_decoding_strategy(dc, verbose=False)
    texts = [json.loads(l)["text"] for l in open(stats["train"]["manifest"], encoding="utf-8")]
    tok = tokenizer_check(model, texts, d["max_unrepresentable_share"], cfg.get("language_id"))  # 4
    print(f"tokenizer round trip: {tok['labels'] - tok['not_representable']}/{tok['labels']} unchanged, "
          f"labels with <unk>: {tok.get('labels_with_unk')}")

    def ds(manifest, shuffle):
        c = {"manifest_filepath": manifest, "sample_rate": d["sample_rate"], "batch_size": t["batch_size"],
             "shuffle": shuffle, "num_workers": d["num_workers"], "pin_memory": True,
             "max_duration": d["max_duration"], "min_duration": d["min_duration"],
             "trim_silence": False, "use_start_end_token": False, "is_tarred": False}
        if cfg.get("language_id"):  # multi-softmax decoder: every batch carries its language id (manifest "lang")
            c["return_language_id"] = True
        return OmegaConf.create(c)
    with open_dict(model.cfg):  # 5
        model.cfg.train_ds = ds(stats["train"]["manifest"], True)
        model.cfg.validation_ds = ds(stats["dev"]["manifest"], False)
        if "dev2" in stats:  # NeMo: one dataloader per manifest, metrics "<manifest stem>_val_wer"
            model.cfg.validation_ds.manifest_filepath = [stats["dev"]["manifest"], stats["dev2"]["manifest"]]
        if "aux_ctc" in model.cfg:
            model.cfg.aux_ctc.ctc_loss_weight = t["ctc_loss_weight"]
        if "spec_augment" in model.cfg and model.cfg.spec_augment is not None:
            model.cfg.spec_augment.freq_masks = t["spec_augment"]["freq_masks"]
            model.cfg.spec_augment.time_masks = t["spec_augment"]["time_masks"]
        model.cfg.optim = OmegaConf.create({"name": "adamw", "lr": t["lr"], "weight_decay": t["weight_decay"],
                                            "sched": {"name": "CosineAnnealing", "warmup_steps": t["warmup_steps"],
                                                      "min_lr": t["min_lr"]}})
    model.setup_training_data(model.cfg.train_ds)
    model.setup_multiple_validation_data(model.cfg.validation_ds)
    trainable_layers = []
    if t["mode"] in ("decoder_only", "top_encoder"):
        model.encoder.freeze()
        if t["mode"] == "top_encoder":
            trainable_layers = list(model.encoder.layers[-t["unfreeze_top_layers"]:])
            for layer in trainable_layers:
                for p in layer.parameters():
                    p.requires_grad = True
    params = {"trainable_m": round(sum(p.numel() for p in model.parameters() if p.requires_grad) / 1e6, 2),
              "frozen_m": round(sum(p.numel() for p in model.parameters() if not p.requires_grad) / 1e6, 2)}
    print(f"mode {t['mode']}: trainable {params['trainable_m']} M, frozen {params['frozen_m']} M parameters")

    class FrozenInEval(Callback):
        """Frozen encoder parts stay in eval mode (BatchNorm statistics, dropout) although Lightning calls train()."""

        def on_train_batch_start(self, trainer, pl_module, batch, batch_idx):
            if t["mode"] in ("decoder_only", "top_encoder"):
                pl_module.encoder.eval()
                for layer in trainable_layers:
                    layer.train()

    history_path = exp / "history.jsonl"
    history_path.write_text("", encoding="utf-8")

    class History(Callback):
        """Every training-step loss and every validation result, appended to history.jsonl as it happens."""

        def __init__(self):
            self.losses = []

        def _write(self, row):
            with open(history_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")

        def on_train_batch_end(self, trainer, pl_module, outputs, batch, batch_idx):
            loss = outputs.get("loss") if isinstance(outputs, dict) else outputs
            if loss is not None:
                self.losses.append(float(loss))
                self._write({"step": trainer.global_step, "batch": batch_idx, "epoch": trainer.current_epoch,
                             "loss": round(float(loss), 4), "lr": trainer.optimizers[0].param_groups[0]["lr"]})

        def on_validation_end(self, trainer, pl_module):
            m = {k: float(v) for k, v in trainer.callback_metrics.items() if "val" in k}
            self._write({"epoch": trainer.current_epoch, "step": trainer.global_step, **m})
            print(f"epoch {trainer.current_epoch} step {trainer.global_step}: "
                  + ", ".join(f"{k} {v:.4f}" for k, v in m.items()), flush=True)

    monitor = "val_wer"

    class SelectOnBothDevs(Callback):
        """val_sel = mean of the two dev sets' WER (scripted Kanglish dev + dev_natural_kn), before the checkpoint
        callback reads it. Fails loudly if either dev WER is missing."""

        def on_validation_end(self, trainer, pl_module):
            m = trainer.callback_metrics
            if "dev_val_wer" not in m or "dev2_val_wer" not in m:
                raise RuntimeError(f"dev WERs not found for selection; metrics: {sorted(m)}")
            m["val_sel"] = (m["dev_val_wer"] + m["dev2_val_wer"]) / 2

    history = History()
    callbacks = [FrozenInEval(), history]
    if "dev2" in stats:
        monitor = "val_sel"
        callbacks.insert(0, SelectOnBothDevs())
    if smoke:
        trainer = pl.Trainer(devices=1, accelerator="gpu", precision=t["precision"], max_steps=smoke,
                             accumulate_grad_batches=t["accumulate_grad_batches"],
                             gradient_clip_val=t["gradient_clip_val"], limit_val_batches=0, num_sanity_val_steps=0,
                             default_root_dir=str(exp), log_every_n_steps=5, enable_checkpointing=False,
                             logger=False, callbacks=callbacks, enable_progress_bar=False)
    else:
        callbacks += [ModelCheckpoint(dirpath=str(exp / "checkpoints"), monitor=monitor, mode="min", save_top_k=1),
                      EarlyStopping(monitor=monitor, mode="min", patience=t["early_stopping_patience"])]
        if t.get("save_every_epoch"):  # diagnostics (e.g. a forgetting curve); selection still uses the best one
            callbacks.append(ModelCheckpoint(dirpath=str(exp / "checkpoints" / "every_epoch"), filename="ep{epoch}",
                                             save_top_k=-1, every_n_epochs=1, save_weights_only=True))
        trainer = pl.Trainer(devices=1, accelerator="gpu", precision=t["precision"], max_epochs=t["max_epochs"],
                             accumulate_grad_batches=t["accumulate_grad_batches"],
                             gradient_clip_val=t["gradient_clip_val"], val_check_interval=t["val_check_interval"],
                             default_root_dir=str(exp), log_every_n_steps=5, callbacks=callbacks,
                             enable_progress_bar=False, plugins=[_direct_checkpoint_io()])
    model.set_trainer(trainer)
    model.setup_optimization(model.cfg.optim)
    frac = t.get("gpu_memory_fraction")  # cap PyTorch's cache: past the card it spills into system RAM (2026-11-10)
    if frac and torch.cuda.is_available():
        torch.cuda.set_per_process_memory_fraction(frac)
        torch.cuda.empty_cache()
    if torch.cuda.is_available():
        torch.cuda.reset_peak_memory_stats()
    before = None
    if not smoke:  # dev WER of the untouched model through the same pipeline: the bar the fine-tune must beat
        before = {k: float(v) for k, v in (trainer.validate(model, verbose=False) or [{}])[0].items()}
        print(f"before training: {before}", flush=True)
    t0 = time.time()
    trainer.fit(model)  # 6
    minutes = round((time.time() - t0) / 60, 1)
    peak = round(torch.cuda.max_memory_allocated() / 2**20) if torch.cuda.is_available() else None
    peak_reserved = round(torch.cuda.max_memory_reserved() / 2**20) if torch.cuda.is_available() else None
    limit = t.get("max_peak_gpu_mib")  # above the card's memory Windows spills into system RAM (very slow)
    untouched = sha256(nemo_files[0]) == init_sha
    summary = {"config": args.config, "mode": t["mode"], "parameters": params, "data": stats, "environment": env,
               "tokenizer": tokenizer_numbers(tok, cfg), "init_from": str(nemo_files[0]), "init_sha256": init_sha,
               "init_untouched_after_run": untouched, "minutes": minutes, "peak_gpu_mib": peak,
               "peak_gpu_reserved_mib": peak_reserved, "max_peak_gpu_mib": limit,
               "network_attempts": len(network_audit.attempts)}
    if smoke:
        q = max(10, len(history.losses) // 4)  # first vs last quarter of batches (10 batches of 2 clips is noise)
        first, last = history.losses[:q], history.losses[-q:]
        summary.update({"smoke_steps": smoke, "batches": len(history.losses),
                        "loss_first10_mean": round(sum(first) / len(first), 4),
                        "loss_last10_mean": round(sum(last) / len(last), 4)})
        summary["memory_ok"] = limit is None or (peak_reserved or 0) <= limit
        if "dev2" in stats:  # the two-dev selection metric must exist before a long run relies on it
            vt = pl.Trainer(devices=1, accelerator="gpu", precision=t["precision"], limit_val_batches=3, logger=False,
                            callbacks=[SelectOnBothDevs()], enable_progress_bar=False, enable_checkpointing=False)
            vt.validate(model, verbose=False)
            summary["selection_metric_ok"] = "val_sel" in vt.callback_metrics
            summary["val_check"] = {k: round(float(v), 4) for k, v in vt.callback_metrics.items() if "wer" in k or k == "val_sel"}
            print(f"selection metric check: {summary['val_check']}", flush=True)
        summary["seconds_per_step"] = round(60 * minutes / max(1, smoke), 1)
        summary["passed"] = summary["loss_last10_mean"] < summary["loss_first10_mean"] and untouched and \
            summary["memory_ok"] and summary.get("selection_metric_ok", True)
        (exp / "smoke.json").write_text(json.dumps(public(summary), indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"SMOKE {'PASSED' if summary['passed'] else 'FAILED'}: loss {summary['loss_first10_mean']} (first {q} "
              f"batches) -> {summary['loss_last10_mean']} (last {q}), {minutes} min ({summary['seconds_per_step']} s/step), "
              f"peak GPU {peak} MiB allocated / {peak_reserved} MiB reserved (limit {limit}, "
              f"{'ok' if summary['memory_ok'] else 'OVER'}), "
              f"original .nemo untouched: {untouched}")
        print(f"network_audit: outbound attempts {len(network_audit.attempts)}")
        return 0 if summary["passed"] and not network_audit.attempts else 4
    best_path = trainer.checkpoint_callback.best_model_path
    if best_path:  # early stopping ran past the best epoch: save the best weights, not the last
        # our own checkpoint (written by this run): it holds OmegaConf objects, which torch>=2.6 refuses by default
        model.load_state_dict(torch.load(best_path, map_location="cpu", weights_only=False)["state_dict"])
    out = ROOT / cfg["output"]["model_dir"] / f"{cfg['name']}.nemo"
    out.parent.mkdir(parents=True, exist_ok=True)
    model.save_to(str(out))
    summary.update({"model": str(out), "model_sha256": sha256(out), "best_checkpoint": best_path,
                    "best_val_wer": float(trainer.checkpoint_callback.best_model_score or -1), "val_before": before,
                    "epochs_run": trainer.current_epoch + 1})
    (exp / "train_summary.json").write_text(json.dumps(public(summary), indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"saved {out} (best val_wer {summary['best_val_wer']:.4f}, {minutes} min, peak GPU {peak} MiB, original "
          f".nemo untouched: {untouched}); next: scripts/bench/eval_gate.py --model {out}")
    print(f"network_audit: outbound attempts {len(network_audit.attempts)}")
    return 1 if network_audit.attempts or not untouched else 0


if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]):   # answer --help without doing any work (tests/unit/test_script_help_safety.py)
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
