# Kanglish STT: architecture, training and status

> **Superseded (2026-11-17).** This is the 2026-11-11 snapshot, kept as history: the service now runs **sv1_D**
> (not sv1_A) with the adaptive loudness gate, and sv1_E/E2/E3/F were tried and not promoted. The current map is
> [PROJECT_OVERVIEW.md](../PROJECT_OVERVIEW.md).

Snapshot: 2026-11-11 (after the sv1_D overnight run). Pseudonyms only (spk01-spk07). E: is the read-only raw source.
Detail and history live in [PROGRESS.md](PROGRESS.md); this file is the map.

---

## 1. Status right now

| Item | State |
|---|---|
| Last run | **sv1_D**, finished 2026-11-10 20:25 (18 epochs, 63.5 min, peak GPU 4.5 GB). Chain exit 0, no errors. |
| Model file | `models/finetuned/sv1_D.nemo` |
| Service model | still **sv1_A** (`configs/service.yaml`); not switched |
| Gate v2 verdict | sv1_D **FAIL**, sv1_A **FAIL** (details in section 8) |
| Commits | nothing since `db173f8` (2026-11-06); all work below is uncommitted, waiting for review |

sv1_D vs sv1_A on the main numbers (whole service pipeline, 8 kHz telephone audio):

| Metric | sv1_A | sv1_D |
|---|---|---|
| test_new_speakers CER (names either) | 6.3% | **4.0%** |
| test_new_speakers MER | 15.2% | **8.5%** |
| test_new_speakers amount slot | 77% | **93%** |
| test_v2_meta CER (names either) | 4.7% | **4.0%** |
| dev_natural_kn Kannada word accuracy | 37% | **54%** |
| hallucination rate (silence / noise / hold music) | 17% (hold music 45%) | **0%** |
| latency p90 | **59 ms** | 100 ms (limit 100) |
| Kathbath known, pipeline WER 16k (untouched pipeline ≈ 26) | 30.9 | 29.4 |
| Vaani English (info only) | **15.3** | 18.8 |

sv1_D is better than sv1_A on nearly every check: every paired-bootstrap check against sv1_A passes. The exceptions are latency and Vaani English.

---

## 2. Data

### 2.1 Hours

| Pool | Hours | Labelled how |
|---|---|---|
| Q4 recordings (36,667 new clips) | **9.0 h** pass the metadata rules | script line by (conversation, turn, side) |
| Q4 after sv1_A verification | **3.15 h kept** / 5.85 h dropped | draft must match own line ≥ 0.65 (C) / 0.70 (A), margin 0.05 |
| — of which training speakers (spk02, spk05) | 2.02 h | |
| — of which held-out speakers (spk03, spk04) | 1.13 h → test only | |
| Earlier script labels (auto_v2: matched transcript + script+draft) | 0.43 h | |
| IndicVoices Kannada (external, natural Kannada) | 0.48 h used (larger pool on disk) | its own transcripts |
| Synthetic empty-label clips | 0.05 h | label "" |

**sv1_D trained on 1.92 h** (2,034 clips after the 8 s cap and the 3-copies cap):

| Source | Hours | Share |
|---|---|---|
| q4_verified | 0.96 | 50% |
| script labels (matched_transcript 0.20 + script+draft 0.24) | 0.43 | 22% |
| indicvoices_kn | 0.48 | 25% |
| noise_empty | 0.05 | 2.5% |

Also: 451 Kanglish clips (30%) replaced by a noisy copy (pink or babble, 5–15 dB).

### 2.2 Labelled vs not

| Q4 stage | Clips | Hours |
|---|---|---|
| Excluded: conversation number missing or repeated across PDFs | 23,697 | the largest loss |
| Excluded: B-series (no script) | 1,567 | |
| Excluded: length, glyphs, locked test, no side, ambiguous line | 2,292 | |
| Metadata label candidates | 9,111 | 9.0 h |
| Verified (kept) | 3,564 | 3.15 h |
| Dropped by verification (4,136 below threshold, 1,411 margin) | 5,547 | 5.85 h |

### 2.3 Eval / dev sets

| Set | Role | Size |
|---|---|---|
| dev (scripted) | selection, half of `val_sel` | 156 clips, 0.12 h |
| dev_natural_kn (IndicVoices validation speakers) | selection, other half of `val_sel` | 584 clips, 0.61 h |
| test_v2_meta, test_v2_script | locked test | earlier locks |
| **test_new_speakers** | locked 2026-11-10 (spk03, spk04 never trained on) | 1,051 clips, 1.05 h (spk04 1.00 h, spk03 0.04 h) |
| real_speech | locked, empty for now | — |
| Public: Kathbath, FLEURS, IndicTTS, Vaani (info only) | benchmarks | seeded subsets |

### 2.4 Manifest columns (JSONL, one clip per line)

**Q4 verified** (`data/work/manifests/q4/verified_*_tel.jsonl`):

| Column | Meaning |
|---|---|
| `id` | `q4_<spk>_c<conv>_t<turn>_<side>[_vN]` |
| `audio_filepath` | 8 kHz telephone copy, stored at 16 kHz (`data/work/audio/q4/tel8k16k/`) |
| `duration` | seconds |
| `text` | label in STYLE_GUIDE form (English in Latin, Kannada in Kannada script) |
| `text_original` | the script line before glyph repair / style conversion |
| `conversation`, `turn`, `side` | script position (A = agent, C = customer) |
| `speaker`, `gender` | pseudonym; M/F |
| `batch` | `Q4` |
| `loan_type`, `loan_purpose`, `role` | from the recording sheet |
| `source_file`, `source_audio` | `q4_2026-11/...` key; D: copy of the original |
| `audio_sha256` | hash of the decoded original (the leakage guard uses it) |
| `label_source` | `q4_metadata` → `q4_verified` |
| `script_line_id`, `selection` | line index in `lines.jsonl`; `metadata_only` |
| `verify_score`, `verify_alt`, `verify_model` | similarity to own line, best other line; `sv1_A` |

**auto_v3 training manifest** (`data/work/manifests/auto_v3/train_tel.jsonl`) adds:

| Column | Meaning |
|---|---|
| `augment` | e.g. `babble_9db` (noisy copy) |
| `digits_recovered` | digits replaced by the draft's spoken number words |
| `noise_kind` | empty clips: hold_music, brown_noise, white_noise, hum_hiss, line_tones, clicks |
| `label_source` | `q4_verified`, `script`, `indicvoices_kn`, `noise_empty` |

---

## 3. Training architecture

```
models/sravaani1_nemo  (SraVaani-1.0 rebuilt in NeMo; FastConformer encoder + TDT decoder/joint, ~444 M params)
        │  init_from
        ▼
scripts/finetune_nemo.py  --config configs/finetune/sv1_D.yaml
        │
        ├─ leakage guard (src/kanglish_stt/split_guard.py)
        │     locks (configs/test_locks.json) · audio hashes · conversations · held-out speakers · benchmark hashes
        ├─ data filters: 0.3–8 s clips · max 3 copies per sentence · tokenizer round-trip (digits refused)
        ├─ trainable: top 2 encoder layers + decoder + joint  (61 M trainable / 382 M frozen)
        ├─ optimiser: LR 5e-5 → 1e-6, batch 2 × accumulate 16 = effective 32, fp32
        ├─ memory: torch limited to 88% of the 6 GB GPU (no spill into system RAM)
        ├─ validation each epoch on dev + dev2 ; val_sel = mean(dev_val_wer, dev2_val_wer)
        │     (CUDA-graph greedy decoder OFF for validation: it crashed)
        ├─ early stop: patience 4 on val_sel ; best checkpoint kept
        └─ export → models/finetuned/sv1_D.nemo + experiments/<date>_sv1_D/{train_summary.json, history.jsonl}
```

### Overnight chain (`scripts/run_sv1_D_chain.py`, detached; status in `logs/sv1_D_chain_status.json`)

```
dry_run → smoke (retry 1×32 once on OOM) → train → [wait for gate-v2 flag]
       → gate sv1_A (v2) → gate sv1_D (v2) → re-score untouched (v2) → pipeline_gap → gate_report → morning_summary
```

### Data build (CPU)

```
E:/RAW VOICE RECORDINGS (read-only)
   └─ scripts/audit_q4.py      → classes.jsonl (new / duplicate / B-series), D: copies, audio hashes
        └─ scripts/label_q4.py --prepare   → candidates_{train,heldout}_tel.jsonl (metadata labels, 8 kHz copies)
             └─ scripts/label_q4.py --verify  (GPU, sv1_A) → verified_{train,heldout}_tel.jsonl + drafts
                  ├─ scripts/make_test_new_speakers.py → locked test_new_speakers (spk03/spk04)
                  └─ scripts/build_sv1_D_data.py → auto_v3/train_tel.jsonl (+ IndicVoices, empty clips, noise aug)
```

---

## 4. End-to-end service pipeline (running now)

```
phone audio (8 kHz) ─► WebSocket  (src/kanglish_stt/service/app.py, port 8091, localhost only)
   ─► endpointer      (service/endpointer.py: energy rise 10 dB, 0.5 s silence ends, 8 s max utterance, 0.2 s pre-roll)
   ─► recogniser      (service/recognizers.py → models/sravaani1_nemo.py; sv1_A fp32, warm-up 1/3/6 s)
   ─► place names     (placefix.py, configs/place_names.yaml: phonetic match to known places, both scripts)
   ─► back-translit   (backtranslit.py: English words written in Kannada script → Latin; natural-Kannada guard
                       keeps the protected Kannada word list in Kannada)
   ─► final event     {text, raw, confidence, low_confidence_words, forced_cut, model_ms, model}
   ─► (downstream) slots (slots.py: amount, want/don't-want, yes/no, loan type, purpose, place, phone)
```

Config: `configs/service.yaml` (`model: sv1_A`, `postprocess: true`, `partial_interval: 0` = finals only).

**Improvements since Thursday:**
- sv1_A replaced the untouched model (fp32: fp16 cost ~650 ms on each new input length).
- Place-name correction added (2026-11-05).
- The back-translit natural-Kannada guard uses the larger protected list (confirmed ON).
- First-run latency was measured, and an upload warning was added to the voice test tool.
- sv1_D is ready to swap in, pending the latency fix (section 9).

---

## 5. Features (ground level)

**Data and labelling**
- Q4 audit: new / duplicate / B-series classes, audio hash per clip, D: copies; E: never written.
- Script PDF lines → `lines.jsonl`, with Kannada glyph repair and STYLE_GUIDE conversion.
- Strict metadata labelling: one block per conversation number, exactly one line per (conv, turn, side), 4–25 chars/s.
- Model verification of labels: own-line threshold plus a margin over the best other line (TF-IDF top-40).
- Digit recovery: digits in labels become the draft's spoken number words, only when the value matches.
- External corpus: IndicVoices Kannada (Kannada-only filter, 8 kHz copies, validation speakers excluded).
- Synthetic empty-label clips: hold music, noises, hum, ring/busy tones, clicks.
- Noise augmentation: pink or IndicVoices babble at 5–15 dB.

**Training**
- NeMo fine-tune with three modes (decoder only / top-N encoder layers / full). Dry run and smoke test before every run.
- Select on two dev sets (scripted + natural Kannada).
- 8 s clip cap and 3-copies cap; empty-label clips are exempt from the copy cap.
- 88% GPU memory limit, CUDA-graph decoder switch, automatic 1×32 retry on OOM.
- Detached overnight chain with a status file and a morning summary.

**Safety against leakage**
- `configs/test_locks.json`: five locks (test_v2_meta, test_v2_script, test_new_speakers, …).
- The guard refuses any training clip that shares a locked conversation, a held-out speaker or an audio hash (including external and synthetic clips).

**Evaluation (gate v2, `scripts/eval_gate.py`)**
- Whole-pipeline scoring: CER with names in either script, MER, English-in-Latin, Kannada kept, Kannada word accuracy, names.
- Slots: amount, want, yes/no, loan type, purpose, place (both scripts, aliases), phone.
- Hallucination on silence / noise / hold music; noise robustness (pink and babble at 5/10 dB); latency p90 for 1 and 2 streams.
- Public benchmarks: candidate pipeline vs untouched pipeline, at 16k and 8k. Vaani is info only.
- Paired bootstrap vs the main model, resampling whole conversations.
- `pipeline_gap.py`: WER raw → +endpointer → +place → +back-translit.
- Reports: `gate_report.py`, `morning_summary.py`, `experiments/eval_history.csv`.

**Service**
- WebSocket streaming, endpointer, finals (partials optional), confidence and low-confidence words.
- Model is a config setting.
- Voice test tool (`scripts/mytest_server.py`, port 8090).

---

## 6. New since Thursday (2026-11-05)

| Date | What | Where |
|---|---|---|
| 11-05 | sv1_A2 / sv1_B runs (all ~4 h), sentence-type and latency reports | commit 820e3ad |
| 11-05 | Place-name correction | `placefix.py`, `configs/place_names.yaml` |
| 11-05 | Gentle-retrain configs, external corpus support in fine-tune | commit 478341b |
| 11-06 | IndicVoices Kannada download / filter / 8 kHz; external clips in leakage guard | commit 051f9a5 |
| 11-06 | Back-translit update | commit db173f8 |
| 11-10 | sv1_C1 (decoder only) and sv1_C2 (top-2 encoder) on script + IndicVoices | uncommitted |
| 11-10 | Evaluation gate v1, then **gate v2** fixes | `eval_gate.py`, `configs/eval_gate.yaml` |
| 11-10 | Q4 labelling + verification | `label_q4.py`, `audit_q4.py` |
| 11-10 | test_new_speakers locked | `make_test_new_speakers.py`, `test_locks.json` |
| 11-10 | sv1_D data build, two-dev selection, empty-label clips, noise aug, digit recovery | `build_sv1_D_data.py`, `finetune_nemo.py` |
| 11-10 | Overnight chain + morning summary + pipeline-gap breakdown | `run_sv1_D_chain.py`, `morning_summary.py`, `pipeline_gap.py` |
| 11-10 | Slot extractor: places in both scripts; Kathbath speaker IDs fixed | `slots.py`, `benchmarks.py` |
| 11-11 | Gate: cer_natural now uses the first natural set that has a value | `eval_gate.py` |

---

## 7. Important files

| File | Purpose |
|---|---|
| `scripts/finetune_nemo.py` | the trainer (guard, filters, two-dev selection, export) |
| `configs/finetune/sv1_D.yaml` | latest recipe |
| `scripts/run_sv1_D_chain.py` | overnight chain |
| `scripts/label_q4.py` | Q4 metadata labels + sv1_A verification |
| `scripts/build_sv1_D_data.py` | training mix |
| `scripts/make_test_new_speakers.py`, `scripts/lock_test_set.py` | test set build and lock |
| `src/kanglish_stt/split_guard.py`, `configs/test_locks.json` | leakage guard and locks |
| `scripts/eval_gate.py`, `configs/eval_gate.yaml` | launch gate |
| `scripts/gate_report.py`, `scripts/morning_summary.py`, `scripts/pipeline_gap.py` | reports |
| `src/kanglish_stt/service/{app,pipeline,endpointer,recognizers}.py`, `configs/service.yaml` | the service |
| `src/kanglish_stt/models/sravaani1_nemo.py` | model load / transcribe |
| `src/kanglish_stt/{placefix,backtranslit,slots,numbers,transcripts,translit}.py` | post-processing and text tools |
| `docs/STYLE_GUIDE.md` | label rules |
| `docs/PROGRESS.md` | full log |
| `experiments/morning_summary_2026-11-10.md` | latest results |

---

## 8. Issues faced and how they were resolved

| Issue | Why it happened | Fix | Better now |
|---|---|---|---|
| Gate v1 failed every model, untouched included | it compared a model's **pipeline** with the untouched **raw** model; the pipeline itself costs ~10 WER points | v2 compares pipeline vs pipeline; raw is only the scorer check | benchmark checks are now fair |
| Vaani counted toward the gate | not the official split; SraVaani was trained on Vaani | info only | no false fails |
| cer_natural "–" FAIL | gate read a missing set; in v2 it picked the empty real_speech lock | measured on the first locked natural set with a value, else pending (fixed 11-11) | sv1_D's 4.0% on test_new_speakers counts |
| Place slot 7/35 | extractor read Latin only; models write ಬೆಂಗಳೂರು | romanise + phonetic match + aliases | 33/35 |
| Kathbath "2,199 speakers" | wrong part of the file name | take the middle part | 20 per split |
| Q4 labels contained digits | script PDFs write amounts as numbers; the tokenizer can't output digits | replace with the draft's number words when the value matches | 97 fixed, 29 dropped |
| CUDA illegal memory access | NeMo batched TDT CUDA-graph decoder | per-clip decode for verify; `use_cuda_graph_decoder=False` for validation | chain ran clean |
| 23.7k Q4 clips unusable | conversation number missing or repeated across PDFs | excluded (strict rules) | no wrong labels in training |
| spk01 / spk03 labels wrong | file numbering does not follow the script; no fixed offset | dropped by verification | wrong labels caught |
| Hold-music hallucination (sv1_A 45%) | model never saw empty audio | 2.5% empty-label clips | sv1_D 0% |
| Weak natural Kannada | Kanglish-only training | 25% IndicVoices + dev_natural_kn in selection | Kannada word accuracy 37% → 54% |
| OOM / RAM spill on 6 GB GPU | long clips | 8 s cap, 88% limit, batch 2 × 16 | peak 4.5 GB |
| Same lines read many times | speakers read one script | max 3 copies per sentence | less overfitting (but halves Q4) |

---

## 9. Open problems and next step

1. **Latency 100 ms p90 (sv1_A 59 ms).**
   - Likely cause: the training-time `use_cuda_graph_decoder=False` was saved into sv1_D.nemo, so the service decodes without CUDA graphs. Not verified yet.
   - Next: switch it back on at load in `sravaani1_nemo.py` and re-measure. Then sv1_D can replace sv1_A in `configs/service.yaml`.
2. **Benchmarks still fail on Kathbath / FLEURS**, about 2–4 points worse than the untouched pipeline.
   - pipeline_gap: sv1_D raw is 23.7 on Kathbath vs untouched 16.5. Most of the gap is in the model, not the post-processing.
   - Amount slot is 88% on test_v2_meta (target 98%).
   - Next: more IndicVoices share, or keep more frozen layers.
3. **Too little data (1.9 h), and test_new_speakers is unbalanced** (spk04 1.00 h vs spk03 0.04 h).
   - Next: recover the 23.7k blocked Q4 clips by letting sv1_A pick the matching block among the repeated conversation numbers.
   - Next: align spk01 / spk03 by draft instead of by file number.
   - Next: record a real_speech set.
