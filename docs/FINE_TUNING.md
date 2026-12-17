# Fine-tuning

How sv1_D was made from SraVaani-1.0, how to reproduce it, how it compares with its base, and what we tried after it
that did not work. For a new engineer who will run the next training. Status 2026-11-28: training is stopped until
real-call data exists.

## 1. Base model and licence

| | |
|---|---|
| Base | SraVaani-1.0 by ARTPARK and IISc Bengaluru, Hugging Face `ARTPARK-IISc/SraVaani-1.0`, revision `a7254684e699e464fb70d10ad301e28fa0330cad` |
| Licence | MIT. It allows fine-tuning and commercial use; the copyright and permission notice must stay with copies. We keep it in [NOTICE](../NOTICE) and credit it in the [model card](../MODEL_CARD_sv1_D.md) |
| Format shipped | TorchScript fp16 export; no `.nemo` file |
| Our trainable copy | `models/sravaani1_nemo/sravaani1_fp32.nemo`, sha256 `d271e858cc3f1033d3495d64d9092c41e735a1f595acd85916985714c98cfa3d` |

`scripts/train/rebuild_sravaani1_nemo.py` rebuilt the export as a NeMo `EncDecRNNTBPEModel`. The weights are real
parameters under NeMo's module names; the rest (17 layers, d_model 1024, ×8 depthwise-striding subsampling, TDT durations
0–4, 128-mel preprocessor) was read from the graph. The fp16 weights were widened to fp32 without loss. On 2026-11-04 every
fp32 transcript of the rebuilt model matched the export (`experiments/2026-11-04_sravaani1_rebuild/verify.json`).

Training data licences: our role-play recordings belong to Runamarga; IndicVoices is CC BY 4.0 and is credited; public
benchmarks (Kathbath, FLEURS, Vaani, IndicTTS) are never used for training ([THIRD_PARTY_LICENSES.md](../THIRD_PARTY_LICENSES.md)).

## 2. Method

**What is trained.** The top 2 of the 17 encoder layers, the prediction network and the joint: 61.17 M of 443.6 M
parameters. The rest is frozen, and the frozen BatchNorm layers are held in eval mode on every batch (otherwise
Lightning's `train()` updates their running statistics and the frozen encoder drifts).

**Why so little.** The base already knows Kannada and the telephone band. What it lacks is Kanglish: English loan words in
Latin script, our vocabulary (loan types, amounts, places), the role-play speakers. Training more layers moved the model
further toward Kannada script and made it forget English; see [§8](#8-failed-experiments).

**Framework.** NVIDIA NeMo 3.0.0 on PyTorch 2.9.1 (CUDA 12.8) with PyTorch Lightning. TDT loss, no CTC loss
(`ctc_loss_weight: 0.0`; the model has no CTC head).

**Precision.** fp16-mixed for training. Inference is fp32 ([adr/0007](adr/0007-fp32-inference.md)). The CUDA-graph
decoder is switched off during training (`no_cuda_graph_decoder: true`: validation decoding crashed with a CUDA illegal
address) and forced on again for inference.

**Selection.** Once per epoch on the mean WER of two dev sets: the scripted Kanglish dev and `dev_natural_kn`. Early stop
after 4 epochs without improvement; the best checkpoint is reloaded and saved as `.nemo`.

## 3. Data

### Provenance and size

Built by `scripts/data/build_sv1_D_data.py` with a mix rule fixed before training and a fixed seed (20261110). Composition
from `experiments/2026-11-10_sv1_D_data/composition.json` and `experiments/2026-11-10_sv1_D/train_summary.json`:

| Source | Hours | Clips | Labels |
|---|---|---|---|
| Role-play batch Q4, two training speakers | 0.958 | 946 | script lines auto-matched, verified against sv1_A's output |
| Earlier role-play batches, script + draft | 0.236 | 247 | script line matched to a model draft |
| Earlier role-play batches, matched transcripts | 0.196 | 228 | human transcripts matched to clips |
| IndicVoices Kannada (580 speakers, at most 20 clips each) | 0.470 | 580 | dataset labels |
| Synthetic empty-label clips | 0.049 | 33 | `""`: hold music, brown / white noise, hum and hiss, line tones, clicks |
| **Total after caps** | **1.909** | **2,034** | |

Caps applied in the build and again in `finetune_nemo.py`: clips longer than 8 s are dropped (a GPU memory fix of
2026-11-10), and at most 3 clips per identical sentence are kept (the role-play script repeats lines more than 100 times).
The repeat cap removed 84 of 2,118 clips.

Noise augmentation: 30% of the Kanglish clips (451) were replaced by a noisy copy, half pink noise and half IndicVoices
babble from training speakers only, SNR uniform 5–15 dB, label unchanged.

Tokenizer check: 18 of 2,034 labels (0.9%) contain a character the SentencePiece model cannot write (limit 2%).

### Splits

| Split | Clips | Hours | What |
|---|---|---|---|
| train | 2,034 | 1.909 | above |
| dev (`auto_v2/dev_script_tel.jsonl`) | 156 | 0.123 | scripted Kanglish, the same dev for every sv1 run |
| dev2 (`external/dev_natural_kn_tel.jsonl`) | 584 | 0.606 | natural Kannada, IndicVoices validation speakers |
| tests | see [DATASET_CARD.md](../DATASET_CARD.md#splits-and-locked-test-sets) | | locked; never trained on |

Splits are by conversation: no conversation is in two splits. Speakers `spk03` and `spk04` (pseudonymous codes) form
`test_new_speakers` and never appear in training or dev.

### Leakage protection

`kanglish_stt.split_guard` runs first in every training script and stops the run on any overlap. For sv1_D it compared
2,858 train and dev entries against 5 locked test sets, 24,501 public-benchmark audio hashes and 9,307 audio hashes of the
held-out speakers (`experiments/2026-11-10_sv1_D/leakage_guard.json`): no overlap. Since 2026-11-19 it also refuses an empty
exclusion list, after a smoke run emptied one ([STT_LESSONS.md](STT_LESSONS.md#data-loss-2026-11-19-a---help-smoke-run-executed-data-scripts)).

## 4. Hyperparameters

From `configs/finetune/sv1_D.yaml`:

| Setting | Value | Why |
|---|---|---|
| `mode`, `unfreeze_top_layers` | `top_encoder`, 2 | adapt the top of the encoder, keep the base's acoustics |
| `lr`, `min_lr` | 5e-5, 1e-6 | the sv1_A recipe |
| `warmup_steps` | 100 | about 1.5 epochs of 64 steps |
| `weight_decay` | 1e-3 | |
| `batch_size` × `accumulate_grad_batches` | 2 × 16 = 32 | 2 clips of up to 8 s fit in 6 GB |
| `precision` | 16-mixed | memory |
| `max_epochs`, `early_stopping_patience` | 25, 4 | |
| `spec_augment` | 2 frequency masks width 27, 2 time masks width 0.05 | |
| `gradient_clip_val` | 1.0 | |
| `train_max_duration` | 8.0 s | memory; the service also cuts turns at 8 s |
| `max_copies_per_text` | 3 | repeated script lines |
| `gpu_memory_fraction`, `max_peak_gpu_mib` | 0.88, 5632 | no spill into system RAM |
| `seed` | 20261110 | |

## 5. Compute

| | |
|---|---|
| Hardware | one NVIDIA GeForce RTX 3050, 6 GB; Ryzen 5 5600; 16 GB RAM; Windows 11 |
| Wall time | 63.5 minutes, 18 epochs of 64 optimiser steps |
| GPU memory | peak 4,555 MiB allocated, 5,392 MiB reserved |
| Network | none: `HF_HUB_OFFLINE=1` and a socket guard; 0 network attempts recorded |
| Best checkpoint | epoch 12, step 832, dev mean WER 0.261 (0.78 scripted / 0.62 natural before training) |

Nothing else may use the GPU during a training run.

## 6. Reproduction

PowerShell, from the repo folder. Every step that touches data or models needs the owner's approval first.

```powershell
# 1. trainable base (only if models/sravaani1_nemo/ is missing; needs the export, which is a download)
.venv\Scripts\python.exe scripts\train\rebuild_sravaani1_nemo.py

# 2. training list (CPU)
.venv\Scripts\python.exe scripts\data\build_sv1_D_data.py

# 3. dry run: leakage guard, data checks, tokenizer check, nothing trained
.venv\Scripts\python.exe scripts\train\finetune_nemo.py --config configs/finetune/sv1_D.yaml --dry-run

# 4. train, then gate (writes a PASS / FAIL row to experiments/eval_history.csv)
.venv\Scripts\python.exe scripts\train\train_and_gate.py --config configs/finetune/sv1_D.yaml

# 5. English forgetting check
.venv\Scripts\python.exe -X utf8 scripts\bench\vaani_en_check.py sv1_D

# 6. promotion: refused without a PASS row
.venv\Scripts\python.exe scripts\bench\eval_gate.py --promote sv1_D
```

**What cannot be reproduced exactly today.**

- Step 2's original output and the 33 original silence clips were overwritten on 2026-11-19. The 2,034 rows sv1_D trained on
  were reconstructed from `nemo_sv1_D/train.jsonl` and are marked `RECONSTRUCTED`; the 84 capped rows are gone.
- The held-out speakers' hash list (`data/work/locks/heldout_speaker_hashes.txt`) is empty: 4,139 of its 9,587 files are only
  on the archive drive, which is not connected. The guard now refuses an empty list, so step 3 stops until the list is rebuilt.
- GPU kernels are not bit-deterministic; expect the same epoch and close, not identical, numbers.

## 7. Evaluation against the base

Gate v2, 8 kHz telephone copies, whole pipeline, 2026-11-13 (`experiments/gate_report_2026-11-13.md`):

| Measure | Untouched SraVaani-1.0 | sv1_D |
|---|---|---|
| Kathbath known, 8 kHz WER | 27.04 | 29.83 |
| Kathbath unknown, 8 kHz WER | 26.62 | 28.47 |
| FLEURS, 8 kHz WER | 27.69 | 31.36 |
| `test_new_speakers` MER / CER | not comparable¹ | 8.5% / 4.0% |
| English words in Latin script, new speakers | not comparable¹ | 97.0% |
| Amount slot, `test_v2_meta` / new speakers | not comparable¹ | 88.5% / 93.2% |
| Vaani English, model only | 14.8 (its model card) | 15.8% |

¹ The base writes English loan words in Kannada script, which our references and slot extractors do not accept.

The price of Kanglish is 2–4 WER points on public Kannada and 1 point on English. The gate allows at most 2 points on a
public benchmark, so sv1_D fails the gate there; the owner chose it anyway ([adr/0001](adr/0001-single-model-sv1_D.md)).

## 8. Failed experiments

### More data, longer training: sv1_E, E2, E3, F

All four used sv1_D's base and trained layers. None was promoted ([STT_LESSONS.md](STT_LESSONS.md)).

| Run | Change | Vaani English | Outcome |
|---|---|---|---|
| sv1_E | 8.1 h: + IndicVoices to 1.9 h, pseudo-labels 1.9 h, unlocked Q4 2.2 h | 43.9% | not promoted |
| sv1_E2 | same data, at most 4 epochs | 24.1% | kept as the fallback (`fallback_model`), not promoted |
| sv1_E3 | + 30% speed copies, LR 2e-5 | 21.0% | not released |
| sv1_F | sv1_D's data + background-voice and high-voice copies, IndicVoices 40% female (2.85 h) | 21.5% | not promoted |

Each run improved what it targeted (E2: amounts 92.3% and `test_v2_meta` MER 9.2%), and each forgot English: the model
started writing English words in Kannada script, more with every epoch (sv1_F: 9.7% at epoch 0, 21.5% at epoch 6). A lower
LR only slowed it down. Checkpoint selection could not see it, because half of the selection score is a Kannada-only dev
set that rewards the slide.

### Noise suppressors in front of the model

RNNoise, DeepFilterNet3, DTLN and WebRTC NS all made sv1_D worse on clean and noisy speech (DeepFilterNet3: clean
9.58% → 14.10%, noisy 35.96% → 49.65%). sv1_D was trained on noisy telephone audio; the suppressors' artefacts hurt it more
than the noise ([adr/0002](adr/0002-noise-suppressors-dropped.md)).

### Voice lock

Speaker verification (TitaNet-L) against the caller's first turn, to drop other voices. It passed the drop rule after a
fair enrolment, but on short 8 kHz turns it accepted about 97% of other speakers at that threshold, so it acted as a slower
loudness gate, and TV WER rose 1.3 points. Removed 2026-11-21 ([adr/0003](adr/0003-adaptive-loudness-gate.md)).

### Lessons, as rules for the next run

1. Run the Vaani English check on every epoch; never select a checkpoint above 18%.
2. Use IndicVoices Kannada only as background chatter behind a Kanglish caller, not as Kannada-only lines.
3. Add English speech lines (source and licence approved first).
4. Prefer consented real-call turns and the amount recordings ("crore", "turnover") over more synthetic copies.
5. Keep: leakage guard first, every epoch saved, no other GPU job during training, each new mistake a regression test.

## 9. Versioning

| Item | How it is versioned |
|---|---|
| Model | file name `models/finetuned/<name>.nemo` plus its sha256 in [MODELS_AND_LICENCES.md](MODELS_AND_LICENCES.md); the service logs the sha256 at load |
| Recipe | `configs/finetune/<name>.yaml` in git, one file per run, never edited after the run |
| Data | `experiments/<date>_<name>_data/composition.json`; locked test sets by manifest digest and audio hashes in `configs/test_locks.json` |
| Run | `experiments/<date>_<name>/`: `train_summary.json`, `history.jsonl`, `leakage_guard.json`, the resolved config |
| Evaluation | one row per gate run in `experiments/eval_history.csv`; details in `experiments/<date>_gate_<name>.json` |
| Release | git tag (`stt-v1.0`); [RELEASE_STT_v1.md](RELEASE_STT_v1.md) |

Model files, audio and manifests are not in git.
