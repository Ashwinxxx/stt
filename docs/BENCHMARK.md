# STT benchmark and dashboard

A local dashboard for the team: accuracy, latency, resources, audio robustness and reliability of the STT pipeline,
for any model. Every number is computed from single responses, and every number drills down to the responses behind it.

```
.venv\Scripts\python.exe -X utf8 scripts\bench\bench.py serve                 # dashboard: http://127.0.0.1:8096
.venv\Scripts\python.exe -X utf8 scripts\bench\bench.py run --model sv1_D      # a full run (stop the live demo first)
.venv\Scripts\python.exe -X utf8 scripts\bench\bench.py run --model sravaani1 --parts clean noisy   # some parts only
.venv\Scripts\python.exe -X utf8 scripts\bench\bench.py disk                   # disk used
```

- **Models:**
  - `sv1_D` (STT v1, the main model) and `sravaani1` (the untouched SraVaani-1.0 reference, NeMo copy in `models/sravaani1_nemo`). Other engines were removed 2026-11-21 (git tag `stt-pre-cleanup`); their old runs stay in the database.
  - Each model goes through the same streaming service pipeline.
- **GPU:** `run` refuses while the voice tool (8090), the STT service (8091) or the live demo (8092) is running. The dashboard's "Benchmark one response" also loads a model; close it before a full run.
- **Local only:** the dashboard binds 127.0.0.1, refuses other Host headers and sends a Content-Security-Policy that allows only this origin. It loads nothing from the internet (the fonts are the live demo's bundled fonts).

## What a run does (`src/kanglish_stt/bench/suite.py`)

Each response is one clip, or one variant of a clip, through a fresh `StreamSession`. The session uses the service settings from `configs/service.yaml`: candidate turn mode, the 450 ms end of turn, clean-up and slots.

For offline parts, the audio is fed in 20 ms frames as fast as the model allows. Latency there is **stream time**: the silence actually waited plus the measured decode time. Partials and turn joining are off offline; neither changes the final text.

| Part | What | Size per model |
|---|---|---|
| `clean` | every clip of the locked test sets, fed at 8 kHz (telephone copies) | 1,854 unique clips: 1,324 with a reference, 530 without |
| `noisy` | `bench_noisy_v1` × 8 background sounds × SNR 20 / 10 / 5 / 0 dB, pitch ±4 semitones, soft / loud, 7 codecs | 100 clips × 43 conditions |
| `reliability` | packet loss 1 / 3 / 5 / 10%, jitter (2 levels), one 600 ms gap, barge-in over the agent's echo | 100 clips × 8 |
| `turnend` (2026-11-18, runs 39+) | a 1 s pause + 1.5 s tail filled with line hiss / phone comfort noise / a loudspeaker phone call in a room (`variants.line_channel`): max-length turns, turns never ended, cancellations, end-of-turn time | 100 clips × 3 |
| `reconnect` | a **real** WebSocket to the service app: drop the connection mid-speech, reconnect, send the rest | 30 clips |
| `nospeech` | silence and background sounds with no speech (hallucination) | 9 kinds × 20 clips |
| `streams` | 1, 2 and 4 real-time streams at once on one loaded model, with the service settings unchanged (partials every 0.2 s); latency is wall-clock | 60 s per level |

Resources are sampled every 2 s for the whole run:
- **GPU:** memory and utilisation from `nvidia-smi`.
- **Per process:** dedicated GPU memory of the benchmark process, from Windows performance counters (`nvidia-smi` reports N/A per process on Windows).
- **Machine:** CPU % and RAM, plus the benchmark process's own working set.

### Test sets and references

- **With references:** `test_new_speakers`, `test_v2_meta` and `test_v2_script`.
- **Without references:** `test_v2` and `test_v2_core` have no reference text in their manifests (checked 2026-11-16; core's human references were never finished).
  - Their clips are still run, for latency, RTF and the output.
  - They are scored only where meta or script gives a reference. Otherwise they are shown as "unscored".
- **Shared clips:** a clip in several sets is transcribed once and tagged with every set it belongs to. The 68 clips shared by meta and script have identical references.

### The noisy test set `bench_noisy_v1` (locked 2026-11-16)

- **Contents:** 100 `test_new_speakers` clips (60 customer, 40 agent; 73 conversations; all speakers new). The order is seeded (`configs/bench.yaml` `noisy_set.seed`).
- **Locked like every test set:** `configs/test_locks.json` and `data/work/locks/bench_noisy_v1_audio_hashes.txt`. The leakage guard refuses these clips in training. Never train on it, and never rebuild it.
- **Why 100 instead of 200:** it was planned at 200, half from `test_v2`. That half was empty because `test_v2` has no references.
- **Spec:** `data/work/manifests/bench_noisy_v1/variants.json` (git-ignored, next to the manifests). It holds the configuration, the sha256 of every noise source and the barge-in agent clips.
- **Variants are not stored:** each one is re-created from the source clip plus its spec and seed (`bench_responses.variant`), for scoring and for playback on the dashboard.
- **Saved audio:** only for the 3 worst responses per condition, and for every response where a slot came out wrong or a no-speech clip produced text (`data/bench/audio/run_<id>/`).

## Definitions (`src/kanglish_stt/bench/metrics.py`)

| Metric | Formula |
|---|---|
| WER | (S + D + I) / N on the scorer's normalised words (`kanglish_stt.scoring.normalise`: numbers to digits, Latin lower-cased, punctuation removed). This is the evaluation gate's "MER" (mixed error rate). |
| MER | (S + D + I) / (H + S + D + I), the standard **match** error rate |
| CER | (S + D + I) / N on characters of the normalised text, spaces kept. "CER, names either script" is the gate's headline CER. |
| Kannada vs English words | S, D and H by the reference word's script; I by the output word's script |
| Kannada kept / English in Latin | same functions as the gate (`score_pair`) |
| Slots | amount, loan type, want / don't want, place, phone (+ purpose, yes / no). **correct**, **wrong** (both found, different), **missed** (expected, not found), **extra** (found, not expected). Accuracy = correct / (correct + wrong + missed). |
| Hallucination | a no-speech clip that produced any text. Headline: silence, street, office, home, fan and music. Cafe, TV and Kannada babble contain real speech and are shown separately. |
| STT latency | `final_candidate`: end of speech → usable text |
| End of turn | end of speech → `end_of_turn` |
| VAD ms | endpointer CPU time attributed to the turn |
| Cold / warm | the first turn of a session vs later turns. The run also records the first turn after the model loaded (service warm-up done) and one decode with no warm-up at all. |
| RTF | model compute of every decode for the response (speculative decodes at pauses included) ÷ audio length |
| Gap recovery | 0 when the turn simply continued over the gap; otherwise gap end → next `speech_start` |
| Barge-in recovery | 0 when the agent's echo had already opened a turn (merged: echo words may be inserted); otherwise customer start → next `speech_start` |
| Reconnect | drop → new connection ready (duration); ready → first event (recovery); whether the turn in progress was lost |

Pass / fail targets for the Compare tab are in `configs/bench.yaml` `targets`: STT p90 ≤ 150 ms, slots ≥ 95%, English in Latin ≥ 95%, Kannada kept ≥ 97%, hallucination ≤ 1%, and the others listed there.

## Storage

- **Database:** PostgreSQL migration `db/migrations/0002_bench.sql`.

  | Table | One row per |
  |---|---|
  | `bench_runs` | run: type full / single / live, model + sha256, git commit, hardware, full config snapshot, status |
  | `bench_responses` | single response: clip, audio path, reference, raw + cleaned output, S / D / I / N / H (words, Kannada, English, characters), gate counts, alignment, slots expected vs got, confidence, noise type + SNR, codec, pitch band, gain, dropout settings, RTF |
  | `bench_timings` | turn: speech start / end, `final_candidate`, `end_of_turn`, VAD / model / clean-up / slots ms, cold / warm, streams |
  | `bench_resources` | 2-second resource sample |
  | `bench_events` | event: dropouts, late frames, gaps, barge-ins, reconnects, cancelled candidates, with recovery times |
  | `bench_audio` | saved audio file |

- **Append-only, enforced by the database:** triggers refuse DELETE, TRUNCATE and UPDATE on every bench table. The one exception: a running run may set its own status, `finished_at` and progress. A closed run can never be reopened or changed.
- **Deleting anything** needs the owner's explicit OK, and then an admin session that sets `bench.allow_delete = 'owner-approved'`.
- **Files:** `data/bench/` (git-ignored; `data/` is never committed).

  | Folder | Contents |
  |---|---|
  | `audio/` | saved audio: worst / flagged variants (`run_<id>/`), uploads (`single/`), live-demo turns (`live/`) |
  | `audio_testdb/` | audio of runs against the test database (plumbing checks) |
  | `noise_sources/` | the background sounds (below) |
  | `cache/` | rebuildable: decoded noise, model hashes, pitch |

- **Disk used:** shown on the dashboard (top right) and by `bench.py disk`.
- **Backup:** the nightly `STT db backup` task (02:30) dumps the whole `stt` database, bench tables included, and copies `data/bench/` (except `cache/`) to `<backup_dir>\bench`. It copies without mirroring, so the backup never deletes a file. Like every backup here it runs only once `backup_dir` is set in `configs/real_calls.yaml` (a second, BitLocker-protected drive); until then it logs SKIPPED.

## Dashboard (`src/kanglish_stt/bench/dashboard.py`, `bench/static/`)

| Tab | Shows |
|---|---|
| 1 Accuracy | WER, CER, MER, CER names-either, Kannada kept, English in Latin, WER for Kannada / English words, the 5 slots, hallucination. Models side by side; by test set, by speaker; slots as correct / wrong / missed / extra; hallucination by kind |
| 2 Latency | STT and end-of-turn p50 / p90 / p99 against targets. The pipeline strip speech end → `final_candidate` → `end_of_turn` → LLM → TTS (LLM and TTS greyed out, "coming next"; full response time = STT + LLM first token + TTS first audio, added later). Parts per turn (VAD / model / clean-up / slots / silence waited), a distribution, cold vs warm, real-time streams, models side by side |
| 3 Resources | hardware; per phase VRAM (card and this run), GPU %, CPU %, RAM; charts over time; RTF; 1 / 2 / 4 streams |
| 4 Audio robustness | heat table of background sound × SNR for any metric; codecs, pitch-shifted and soft / loud voices against the same speakers' clean audio; real voices by pitch band; models side by side |
| 5 Reliability | accuracy under loss, jitter, gap, barge-in and reconnect; events with recovery p50 / p90, not recovered, merged with echo, turn lost at drop |
| 6 Compare | up to 4 runs side by side with deltas and pass / fail against the targets; any two responses side by side |
| Benchmark one response | upload or record a clip, with an optional reference. The full response card appears at once and is saved as a `single` run (audio + record) |

**Drill-down:** click any number to get its formula and components, then the breakdowns (test set, speaker, side, condition), then the list of single responses (worst first), then the full response card.

**The full response card has:**
- the audio (saved, or re-created from the seed);
- reference vs output with substitutions, deletions and insertions highlighted;
- the metrics, and slots expected vs got;
- a timeline of speech, `final_candidate`, `end_of_turn` and events;
- the variant settings;
- the same clip in other runs, comparable side by side.

**Sharing:**
- A link opens a tab (`#latency`) or a response (`#response=<id>`).
- **Export:** CSV (responses, timings, events, resources) or PDF (prints the current tab).

**Live demo:** each finished turn has a **Save to benchmark** button, for your own test speech only. It saves that turn's audio, cut from what the page sent, together with the service's own final event (text, timings, slots). It can also take an optional reference. All turns of one demo session go into one `live` run.

## Background sounds (`data/bench/noise_sources/`, downloaded 2026-11-16 with the owner's approval)

Used only to build benchmark audio, never for training. All files were checked against the source's checksum.

| Type | Source | Licence | Size |
|---|---|---|---|
| street | DEMAND STRAFFIC + SPSQUARE, channel 1 (Zenodo 10.5281/zenodo.1227121) | CC BY 4.0 | 118.6 + 110.9 MB zips |
| office | DEMAND OOFFICE | CC BY 4.0 | 89.0 MB zip |
| cafe | DEMAND PCAFETER | CC BY 4.0 | 107.4 MB zip |
| home | DEMAND DLIVING | CC BY 4.0 | 80.2 MB zip |
| fan | Wikimedia Commons: "WWS Ventilationfan.ogg", "WWS Vacuumfan.ogg" (CC BY 4.0); "Sounds made by a fan.wav" (CC BY-SA 3.0) | as listed | 5.6 MB |
| music | Wikimedia Commons: Beethoven Piano Sonata 28 mvt I, Musopen (public domain); Kevin MacLeod "Windswept", "Gustav Holst Thaxted" (CC BY 3.0) | as listed | 12.2 MB |
| tv | English radio news from Wikimedia Commons (2 × AFN Naples Radio News, "Radio Iran English news (1970)", public domain) + music at −9 dB | as listed | 13.2 MB |
| babble_kn | 3 Kannada voices at once from the local IndicVoices train clips (already on disk) | CC BY 4.0 | – |

**Credits:**
- J. Thiemann, N. Ito, E. Vincent, "DEMAND: a collection of multi-channel recordings of acoustic noise in diverse environments" (2013).
- Wikimedia Commons authors as listed in `data/bench/noise_sources/wikimedia/sources.json` (author, licence URL, sha1 per file).
- Kevin MacLeod (incompetech.com).
- Musopen.
- AI4Bharat IndicVoices.

**Codecs** use the project's PyAV (FFmpeg): μ-law, A-law, AMR-NB 12.2k, Opus 12k, MP3 16k, AAC 16k. GSM uses an ffmpeg with libgsm (`STT_FFMPEG` in `.env`), because PyAV has no GSM encoder.

## Tests

`tests/unit/test_bench.py` covers:
- the metric maths (S / D / I, script split, WER / MER from sums) and slot outcomes;
- variant determinism, the SNR mix and G.711;
- dashboard local-only and CSP;
- the append-only triggers;
- a live turn saved end to end (test database).
