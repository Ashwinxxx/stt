# STT fine-tuning: lessons (sv1_E, E2, E3, F)

Written 2026-11-17, when STT training experiments were stopped. **STT v1 = sv1_D** with the loudness gate at 10 dB
(`docs/RELEASE_STT_v1.md`). Four fine-tunes after sv1_D were tried and none was promoted. This page records why they
failed, and the rules any future retrain must follow.

## What happened

All four runs used sv1_D's base and layers (top 2 encoder layers + decoder + joint). Vaani English is the model-only
check on 150 fixed clips; sv1_D scores **15.8%**.

| Run | What changed vs sv1_D | Selected checkpoint | Vaani English | Outcome |
|---|---|---|---|---|
| sv1_E | 8.1 h (IndicVoices Kannada 1.9 h, pseudo-labels 1.9 h, Q4 unlocked 2.2 h) | 1,911 steps | 43.9% | not promoted |
| sv1_E2 | same data, max 4 epochs | epoch 3, 1,092 steps | 24.1% | kept as an alternative, not promoted |
| sv1_E3 | + 30% speed copies, LR 2e-5 | epoch 5, 1,638 steps | 21.0% | not released |
| sv1_F | sv1_D's data + background-voice copies + high-voice copies, IndicVoices re-drawn 40% female (2.85 h) | epoch 6, 686 steps | 21.5% | not promoted |

Every run improved what it targeted on Kanglish test sets: sv1_E2 improved MER and Kannada words, and sv1_F improved
background speech by 2 pt and pitch by 1.2 pt. But every run **lost general English**, and the gate and pass
conditions caught it each time. Sources: `experiments/summary_sv1_E2_2026-11-13.md`,
`experiments/summary_sv1_E3_2026-11-13.md`, `experiments/2026-11-17_gate_sv1_F.json`, `experiments/*_vaani_en/`.

## Why

**1. English is forgotten as training goes on, under every mix we tried.** In each run, English is at its best in the
first epoch and gets worse with every epoch after that:

| Epoch | 0 | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|---|---|
| sv1_E2 | 14.0 | 27.9 | 24.0 | 24.1 | – | – | – |
| sv1_E3 | 10.7 | 12.4 | 15.5 | 18.0 | 20.6 | 21.0 | – |
| sv1_F | 9.7 | 11.8 | 13.6 | 13.4 | 16.9 | 18.5 | 21.5 |

The failure is always the same kind: English words get written in Kannada script. For sv1_F, that count rose from
0 words at epoch 0 to 49 at epoch 6. A lower learning rate (E3) only slowed the slide down.

**2. The training data pulls toward Kannada script.** The only training lines with no English in them at all are the
Kannada-only IndicVoices lines: 1.9 h in sv1_E / E2 / E3, and about 0.5 h in sv1_D and sv1_F. In sv1_E, 62% of the
Kannada-script words written on Vaani English were spellings that appear in no training label. The model was
generalising "write it in Kannada", not copying bad labels.
*Not yet proven:* no run has removed the IndicVoices lines on their own, so how much of the forgetting they cause is
not measured. sv1_F had a smaller Kannada-only share than sv1_D and still forgot. The rules below treat this as the
likely cause.

**3. Checkpoint selection could not see English.** Selection is the mean of the scripted Kanglish dev and
dev_natural_kn. dev_natural_kn is 100% Kannada script (Latin share 0), so half of the selection score *rewards*
moving toward Kannada. In E2, E3 and F the dev score kept improving while English got worse, so selection always
picked a late epoch. sv1_F's epoch 0–3 checkpoints were within the English limit (9.7–13.6%), but selection chose
epoch 6.

**4. The synthetic data did not deliver enough.** sv1_F's background copies gained only 2 pt on TV / chatter / cafe
(54.4 → 52.5%). They also cost 0.7 pt of clean WER, 1.1 pt on codecs and 2.3 pt on volume changes, and the "two
crores" regression case broke. Mixed-in backgrounds are not a substitute for real noisy calls.

## Rules for any future retrain

1. **Select checkpoints on English too.** Run the Vaani English check on every epoch. A checkpoint above **18%** can
   never be selected, whatever its dev score. Better still, add a non-benchmark English dev set to the selection
   score itself, so it sees the trade-off.
2. **Kannada voices only as background.** IndicVoices Kannada may be used as chatter mixed *behind* a Kanglish
   caller, where the label is the caller's words. It is not used as Kannada-only training lines.
3. **Add English lines.** Use general English speech, telephone-style where possible, to replay English during
   training. The source and licence need approval before any download.
4. **Prefer real-call data.** Use reviewed, consented real-call turns (`docs/REAL_CALL_TEST.md`) and the amount
   recordings (crore and turnover lines) over more synthetic copies.
5. **Kept from before:**
   - leakage guard first;
   - every epoch saved;
   - no heavy jobs while training;
   - each new mistake becomes a regression test, not a rule;
   - no promotion without the gate, the bench (gate on) and the owner's OK.

## Data loss, 2026-11-19: a `--help` smoke run executed data scripts

**What happened.** After the scripts moved into folders, each moved script that imports another was run with
`--help` to check its imports. Three scripts ignore `--help` and did their full job:

| Script | What it overwrote | State now |
|---|---|---|
| `scripts/data/build_sv1_D_data.py` | `data/work/manifests/auto_v3/train_tel.jsonl` (2,118 rows, built 2026-11-10) and the 33 silence clips in `data/work/audio/sv1_D_empty/` | **Lost** (no backup drive). Reconstructed from `nemo_sv1_D/train.jsonl`, the 2,034 rows sv1_D actually trained on, marked `RECONSTRUCTED` (see the note next to it). The 84 rows the copy cap dropped and the original silence audio are not recoverable. |
| `scripts/data/heldout_hashes.py` | `data/work/locks/heldout_speaker_hashes.txt` (held-out speakers' audio hashes, used by the leakage guard) | **Empty**: E: was not connected, so no file could be hashed. 4,139 of the 9,587 held-out files exist only on E:. To rebuild when E: is connected. |
| `scripts/bench/report_by_sentence_type.py` | wrote a new `experiments/2026-11-19_sentence_type.json` | deleted (owner OK) |

sv1_D itself, its training list, the locked test sets and the bench were not touched.

**Fixes (tests, not single-case rules):**
- `tests/unit/test_script_help_safety.py`: every script must answer `-h` / `--help` without work, checked statically
  (no script is run); 28 scripts got a help guard at the top of their `__main__` block.
- The leakage guard now refuses an *empty* exclusion list (before, an empty list let everything through);
  `tests/unit/test_split_guard.py::test_empty_exclusion_list_is_refused`. The real-data guard test
  (`test_data_files.py::test_real_train_dev_pass_leakage_guard`) stays red until the held-out list is rebuilt.
- Owner rule: verify scripts by compile / import only, never by executing them.
- Open: the backup drive (`configs/real_calls.yaml` `backup_dir`) is still not set; it would have saved both files.

### Held-out lock rebuilt (2026-11-21)
`data/work/locks/heldout_speaker_hashes.txt` rebuilt from the local copies (E: still not connected, not needed):
9,307 hashes, the same count as the 2026-11-10 build, covering all 3,524 held-out hashes in the Q4 manifests; the
empty file is kept as `heldout_speaker_hashes.*.bak`. `scripts/data/heldout_hashes.py` now hashes the local copies
too and refuses to write an empty list or one that drops a hash the current file has. Data builds and LLM training
read the locks through `split_guard.lock_hashes()`, which fails loudly on a missing or empty list. Re-check: the
Stage-1 corpus and the mined Stage-2 pairs contain no held-out audio (0 of 16,343 source clips).
