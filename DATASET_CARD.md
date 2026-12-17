# Dataset card: Kanglish loan-call speech

The speech data behind the STT model sv1_D and its tests. The structure follows the Hugging Face dataset card and
*Datasheets for Datasets* (Gebru et al.). **No audio, transcript or name of a person is in this repository**: the data
lives on the project machine under `data/` (git-ignored) with the originals on a separate archive drive. Status
2026-11-28.

## Motivation

**Why it was created.** No public corpus has Kanglish telephone speech: Kannada sentences with English loan words, about
loans, amounts and places, at 8 kHz. Public Kannada models write the English words in Kannada script, and our slot
extractors cannot read them. We recorded role-play loan calls to fine-tune and test a model for exactly this.

**Who created it.** Runamarga, for its own loan-qualification calls. Speakers recorded role-play conversations from scripts
written for the project.

## Composition

### What an instance is

One clip = one side of one turn of a role-play conversation: either the agent (side `A`) or the customer (side `C`).
Each clip has its audio and one line in a NeMo JSONL manifest.

| Field | Meaning |
|---|---|
| `audio_filepath`, `duration` | the clip; the original, plus a 16 kHz mono copy and an 8 kHz telephone copy (G.711 band) |
| `text` | what was said: Kannada words in Kannada script, English words in Latin script, numbers as words ([transcription style guide](docs/STYLE_GUIDE.md)) |
| `id`, `conversation`, `turn`, `side` | where the clip sits in its conversation |
| `speaker` | a pseudonymous code (`spk01` … `spk07` for batch Q4); none for Q1–Q3 |
| `batch`, `label_source` | which recording batch, how the label was made |
| hashes | audio sha256, used by the locks and the leakage guard |

### Sources and size

| Source | Size | Owner / licence | Use |
|---|---|---|---|
| Role-play batch Q1 | 307 clips, 16.3 min, 52 conversations | Runamarga | training, dev, test |
| Role-play batch Q2 | 250 clips, 18.4 min, 23 conversations | Runamarga | training, dev, test |
| Role-play batch Q3 | 3,731 clips, 202.2 min, 564 conversations | Runamarga | training, dev, test |
| Role-play batch Q4 (2026-11), seven speakers | 9,111 clips (9.0 h) matched a script line; 3.15 h passed verification | Runamarga | training (spk02, spk05), held-out test (spk03, spk04) |
| Amount and real-speech sheets | small sets of read sentences and voice-tool clips approved by their speaker | Runamarga | targeted tests, regression list |
| IndicVoices Kannada (AI4Bharat) | 0.47 h in training (580 speakers); 584 clips as `dev_natural_kn` | CC BY 4.0 | training, dev |
| Kathbath, FLEURS, IndicTTS, Vaani | as published | see [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md) | **evaluation only** |

sv1_D trained on 2,034 clips, 1.909 h; the split is in [docs/FINE_TUNING.md §3](docs/FINE_TUNING.md#3-data).

### Who is in it

Q1–Q3 came without speaker identities. We assume the agent side is one small group of speakers in every conversation and
one customer per conversation (not verified), so speaker-independent scores use the customer side only. Batch Q4 has seven
pseudonymous speakers. Ages, accents and handsets were not recorded.

### What is missing

- **Real calls.** All of it is role-play: read or semi-read lines, cleaner and more regular than real customers.
- **English "crore" and "turnover".** No training label contains "crore" (crore amounts are written ಕೋಟಿ), and "turnover"
  is rare.
- **Voices.** The held-out test is mostly one male speaker (1.00 of 1.05 h).
- **Noise.** Noise in training is synthetic (pink noise, IndicVoices babble, generated hold music).

## Collection and consent

The conversations were recorded for the project from role-play scripts covering the loan types, amounts, periods and places
of the questionnaire ([LOAN_QUESTIONNAIRES.md](docs/LOAN_QUESTIONNAIRES.md)). Q4 voiced the same scripts with more
speakers. Devices and recording conditions were not documented for any batch. Recording instructions for new sets:
[RECORDING_SHEET.md](docs/RECORDING_SHEET.md), [AMOUNT_RECORDING_SHEET.md](docs/AMOUNT_RECORDING_SHEET.md).

**Consent: open item for legal review.** The recordings were made for the project; written confirmation that every speaker
agreed to model training is being reviewed. Real customer calls are stored only with consent given and the AI disclosed
(`configs/real_calls.yaml`, [REAL_CALL_TEST.md](docs/REAL_CALL_TEST.md)); none are stored yet.

## Labelling and quality checks

No clip was transcribed word by word by a person for training. Labels come from the role-play scripts:

1. **Script matching** (`scripts/data/build_labels.py`, `scripts/data/label_q4.py --prepare`): a clip gets the script line
   at its (conversation, turn, side), only if the conversation number appears in exactly one script block, the text converts
   cleanly to the style guide, and the speech rate is 4–25 characters per second. For Q4, 9,111 clips passed; 23,697 failed
   on the conversation number (missing from or repeated across the script files).
2. **Verification against a model draft** (`label_q4.py --verify`): the line is kept only if a model's draft matches it
   (romanised similarity ≥ 0.65 for customers, ≥ 0.70 for agents) clearly better than any other line (margin ≥ 0.05).
   4,136 Q4 clips fell below the threshold and 1,411 below the margin. Two speakers' file numbering did not follow the script;
   their clips were dropped, not guessed.
3. **Matched transcripts** (`scripts/data/match_transcripts.py`): human transcripts of earlier batches matched to clips.
4. **Test references** are either human-checked (`test_v2_core`), taken from the script (`test_v2_script`), or chosen from
   metadata alone without any model output (`test_v2_meta`), so no model is favoured.

**Known label bias.** Verification with a model keeps the clips that model already gets right; `test_new_speakers` was
verified with sv1_A, so it favours sv1_A-like models. Script references follow the written line, not every spoken word: WER
on the script sets is approximate.

## Splits and locked test sets

Splits are by conversation (`scripts/data/make_split.py`): no conversation is in two splits. Held-out speakers never appear
in training or dev.

| Set | Locked | Clips | Duration | What |
|---|---|---|---|---|
| `test_v2` | 2026-11-03 | 803 | 45.1 min | seen speakers (likely optimistic) |
| `test_v2_core` | 2026-11-03 | 100 | 5.6 min | human-checked |
| `test_v2_script` | 2026-11-03 | 138 | 7.4 min | script references |
| `test_v2_meta` | 2026-11-03 | 203 | 10.3 min | references chosen without model output |
| `test_new_speakers` | 2026-11-10 | 1,051 | 62.8 min | two held-out speakers, 149 conversations |
| `bench_noisy_v1` | 2026-11-16 | 100 | 5.9 min | held-out clips with seeded noise, codecs and dropouts |

A lock (`configs/test_locks.json`, in git) stores the manifest digest and the audio hash of every clip. A locked set is
never rebuilt or edited. **The leakage guard** (`kanglish_stt.split_guard`) runs first in every training script and stops
the run on any clip whose audio hash is in a locked set, a public benchmark or the held-out speakers' list, and on an empty
list. Known gap: the held-out speakers' hash list is empty since 2026-11-19 and must be rebuilt from the archive drive before
the next training ([STT_LESSONS.md](docs/STT_LESSONS.md)).

## Privacy and personal data

| Risk | What we do |
|---|---|
| Voices are personal data | audio never enters git; it stays on the project machine and the archive drive |
| Names | speakers are pseudonymous codes; the mapping is in a git-ignored private file; a pre-commit check refuses known names |
| Content | role-play scripts; no real customer's loan data |
| Real calls (future) | customer reference stored as a salted hash; retention and purge by schedule; deletion by call id; encrypted drive only |
| Phone numbers | the suppression list keeps keyed hashes only |
| Leaks through git | every push is preceded by a scan of the whole history for audio, binaries, secrets, phone numbers, names and script lines |

## Licence

The role-play recordings, labels and manifests belong to Runamarga and are not published. IndicVoices clips stay under CC BY
4.0 and must be credited wherever they go. Public benchmarks are used for evaluation only and are not redistributed.

## Maintenance

The STT team maintains the data. Changes are recorded in [docs/history/PROGRESS.md](docs/history/PROGRESS.md) with the date,
the sets and their hashes. A locked set is never changed; a new test set gets a new name and a new lock. A known data loss
(2026-11-19, the sv1_D training list reconstructed: 2,034 of 2,118 rows) is described in
[STT_LESSONS.md](docs/STT_LESSONS.md#data-loss-2026-11-19-a---help-smoke-run-executed-data-scripts).

## Access and sharing with the STT team

Access is by request to the repository owner, for project work only.

1. Share manifests and audio together, on an encrypted drive or an encrypted transfer between our own machines; never through
   git, chat or a public cloud.
2. Send the lock file and the hash lists in `data/work/locks/` with them, so the receiving machine's leakage guard works.
3. Never move a locked test clip into a training list; never train on public benchmark audio.
4. The private speaker mapping stays on the project machine.
5. Credit IndicVoices (CC BY 4.0) wherever its clips go.
6. Record what was shared in `docs/history/PROGRESS.md`.

## Citation

Cite the public datasets used: IndicVoices, Kathbath / IndicSUPERB, FLEURS, Vistaar. BibTeX entries are in
[CITATIONS.bib](CITATIONS.bib).
