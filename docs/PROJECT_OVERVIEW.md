# Kanglish STT: project overview (as it runs today)

Snapshot 2026-11-17, layout and next steps updated 2026-11-19. This is the map of the whole STT project (and, in §7, the LLM brain). The current design is in [ARCHITECTURE.md](ARCHITECTURE.md), every file in [CODEBASE_GUIDE.md](CODEBASE_GUIDE.md). The detail lives in the linked docs; history is in
[PROGRESS.md](history/PROGRESS.md) (log) and [arch.md](history/arch.md) (2026-11-11 snapshot, superseded by this page).

Self-hosted streaming speech-to-text for Kannada-English (Kanglish) loan calls on one Windows PC (Ryzen 5 5600,
16 GB RAM, RTX 3050 6 GB). Everything runs on `127.0.0.1` only; no call audio leaves the machine.

## 1. The pipeline (one call = one WebSocket session)

```
client audio (PCM16, 8 or 16 kHz; with ref=1 interleaved stereo: caller mic + agent playback)
  -> [echo] WebRTC AEC3 on the mic, 8 kHz, in the AEC worker (.venv-ns)   (frontend.echo: aec; OFF until the orchestrator
                                                                     sends the playback; fallback: agent_speaking flag)
  -> endpointer (10 ms frames): start by energy; end confirmed by Silero VAD + a 0.7 s long-pause rule (phone
     comfort noise); max 8 s per turn, min 0.25 s
  -> partials every 0.2 s of speech (model decode of the turn so far)                   -> "partial"
  -> pause >= 100 ms: speculative decode of the turn                                    -> "final_candidate"
       speech again before the turn ends                                                -> "candidate_cancelled"
                                                                                           (words stay in the turn)
  -> pause >= 450 ms (or the 8 s cut): turn closed
  (every decode above: sv1_D, NeMo TDT, fp32, CUDA-graph decoder; 8 kHz audio upsampled to 16 kHz)
  -> adaptive loudness gate on the turn's audio, before the final is sent: turn level vs the caller's level
     (median of the last 5 accepted turns; +6 dB margin until 3 are known); more than 10 dB quieter = background,
     shorter than 0.25 s = too short, no words = noise                                  -> "turn_discarded"
                                                                                           (with words + levels)
  -> clean-up: place names -> amount-unit safety net -> back-transliteration (auto Kannada lexicon)
  -> slots (amount, loan type, purpose, yes/no, want, place, phone) + review flags (demo / real calls)
                                                                                        -> "end_of_turn" + "final"
  -> storage: real calls (consent only) to files or PostgreSQL; demo sessions to PostgreSQL on "Save"
```

Events and the client contract: [STT_API.md](STT_API.md). Every number above is in `configs/service.yaml`.
Latency (bench, 1 real-time stream): STT p90 about 129 ms from end of speech to usable text.

## 2. What runs, on which port

| Part | Port | Start | Stop | Config | Notes |
|---|---|---|---|---|---|
| STT service (sv1_D) | 8091 | `.venv\Scripts\python.exe -X utf8 scripts\run\serve_stt.py` | Ctrl+C / end the process | `configs/service.yaml` | `GET /health`, `POST /v1/transcribe`, `WS /v1/stream` |
| Call gateway | 8093 (+ AudioSocket 8094, RTP 8095) | `.venv\Scripts\python.exe -X utf8 scripts\run\serve_gateway.py --brain dialog` | Ctrl+C | command-line options | needs the STT service; no GPU; [GATEWAY.md](GATEWAY.md) |
| Live demo UI | 8092 | `.venv\Scripts\python.exe -X utf8 scripts\run\live_demo.py [--record-debug]` | Ctrl+C | `configs/service.yaml` (re-read per session) | the service + a page; [LIVE_DEMO.md](LIVE_DEMO.md) |
| Benchmark dashboard | 8096 | `.venv\Scripts\python.exe -X utf8 scripts\bench\bench.py serve` | Ctrl+C | `configs/bench.yaml` | reads the bench tables; [BENCHMARK.md](BENCHMARK.md) |
| Voice tool | 8090 | `.venv\Scripts\python.exe -X utf8 scripts\run\mytest_server.py` | Ctrl+C | `configs/service.yaml` (model) | sv1_D and the untouched SraVaani-1.0 reference side by side (NeMo, one process). Run it alone |
| PostgreSQL 18.7 | 5432 | `scripts\ops\db.py start` (log-on task does it) | `scripts\ops\db.py stop` | `configs/database.yaml` + `.env` | [DATABASE.md](DATABASE.md) |
| Label Studio (archived 2026-11-19) | 8080 | not runnable: `.venv-ls` deleted (owner OK); its scripts are in git tag `stt-pre-cleanup` (`scripts/archive/`) | | `configs/labelstudio/` | labels kept in `data/labelstudio/` |

GPU rule: one model-loading part at a time on the 6 GB card (service *or* demo *or* voice tool *or* a bench run or
training). `scripts/bench/bench.py run` refuses while 8090 / 8091 / 8092 are up.

**Scheduled tasks** (Windows Task Scheduler, run `scripts\real_calls_task.cmd <task>`; logs in `logs\`):

| Task | When | Does | State 2026-11-17 |
|---|---|---|---|
| STT db start | at log-on | `db.py start` | works |
| STT db backup | daily 02:30 | `pg_dump` to the backup drive | runs, but **SKIPPED: no backup drive set** (`configs/real_calls.yaml` `backup_dir`) |
| STT real_calls purge | daily 03:00 | delete calls past retention | works (0 calls) |
| STT real_calls backup | weekly Sun 04:00 | mirror real-call files | **SKIPPED: no backup drive** |

**Session recorder and replay:** `live_demo.py --record-debug` saves each session (mic audio, every event, the
settings) to `data/demo_debug/` (local, git-ignored). `scripts/run/replay_session.py [dir]` explains it turn by turn
(partials, candidates, cancels, final or drop reason with levels, mic level in dBFS) and replays it with other gate
settings. Built 2026-11-17 to find the live turn loss ([NOISE_FRONTEND.md](NOISE_FRONTEND.md)).

## 3. Models

| Model | File (git-ignored, `models/`) | Role |
|---|---|---|
| **sv1_D** | `finetuned/sv1_D.nemo` | **STT v1** (service, demo, bench main). SraVaani-1.0 fine-tune, 1.9 h |
| sv1_A … sv1_F | `experiments/` (numbers; sv1_F checkpoint kept) | earlier / failed runs ([STT_LESSONS.md](STT_LESSONS.md)) |
| SraVaani-1.0 (untouched) | `sravaani1_nemo/` (NeMo rebuild) | base model (sv1_F) and gate / bench reference |
| Silero VAD | `third_party/silero_vad/` | end-of-speech confirmation (service) |

Removed 2026-11-21 (single model; code in git tag `stt-pre-cleanup`): sv1_E2, SraVaani-0.5-live, IndicConformer, the
noise suppressors (DeepFilterNet3, DTLN, RNNoise, WebRTC NS), the TitaNet voice lock, Smart Turn, the learned turn
detector and loan-word boosting. The WebRTC echo canceller stays (`scripts/run/aec_worker.py` in `.venv-ns`).

Environments: `.venv` (main, Python 3.11, CUDA torch + NeMo 3.0), `.venv-ns` (the AEC venv, CPU: `scripts/run/aec_worker.py`; to be rebuilt as `.venv-aec` later with the owner's OK for downloads; its noise-suppression packages are then left out). The brain's
venvs (`.venv-brain`, `.venv-llmtrain`) are used by the Runamarga-LLM repo. `.venv-ls` (Label Studio) deleted 2026-11-19.

## 4. Data, test sets, evaluation

- **Raw recordings** `data/raw/` (read-only copies; E: is the original source). **Work** `data/work/` (manifests,
  8 kHz / 16 kHz copies, eval caches). **External** `data/external/` (IndicVoices Kannada, public benchmarks).
  **Bench audio** `data/bench/`. Training-only noises `data/train_noise/` ([TRAINING_SOURCES.md](TRAINING_SOURCES.md)).
- **Locked test sets** (`configs/test_locks.json`; every training run's leakage guard checks them):
  `test_v2`, `test_v2_core`, `test_v2_script`, `test_v2_meta` (2026-11-03, seen speakers), `test_new_speakers`
  (2026-11-10, held-out speakers), `bench_noisy_v1` (2026-11-16, the noisy benchmark set). Never trained on.
- **Eval gate** `scripts/bench/eval_gate.py` + `configs/eval_gate.yaml` (gate v3, 2026-12-01, [adr/0008](adr/0008-gate-v3-compare-with-main-model.md)):
  a candidate must be ≥ the main model on our locked sets (clean, noisy, slots, latency) and within 1.0 WER of it on
  the public benchmarks; the untouched model and the launch targets are reported only. Also the
  **regression list** `tests/regression/real_mistakes.yaml` (4 real mistakes; `scripts/bench/run_regression.py`,
  console only: the owner's own speech). sv1_D became v1 by owner decision (it failed gate v2); under gate v3 it is the
  baseline every candidate is compared with.
- **Benchmark** `scripts/bench/bench.py run` (clean, noisy by background / SNR, codecs, pitch, gain, no-speech, streams,
  reliability) into append-only PostgreSQL tables, viewed on the dashboard. [BENCHMARK.md](BENCHMARK.md).
- **Vaani English check** `scripts/bench/vaani_en_check.py` (model only, 150 clips): English forgetting; limit 18%.

## 5. Decisions and known limits

- STT v1 = sv1_D + adaptive loudness gate 10 dB + 5 s resume; AEC ready, off until the orchestrator sends the
  playback. [RELEASE_STT_v1.md](RELEASE_STT_v1.md).
- Retraining stopped; four retrains failed on English forgetting. Rules for the next one: [STT_LESSONS.md](STT_LESSONS.md).
- Front-end studies (denoisers and voice lock, both since removed; VAD, gate, echo, resume): [NOISE_FRONTEND.md](NOISE_FRONTEND.md).
- Turn-end timing: [TURN_LATENCY.md](TURN_LATENCY.md). Real-call test plan: [REAL_CALL_TEST.md](REAL_CALL_TEST.md).
- Known limits: speech in the background (TV / chatter) 54% WER; English "crore" / "turnover" unseen in training;
  casual Kannada weak; amount slot 88.5% vs a 98% target; no real calls tested yet; **no backup drive**; D: 83.3 GB
  free of 465.8 GB after the 2026-11-17/19 clean-ups (was 15 GB).

## 6. Where things are

| Path | What |
|---|---|
| `src/kanglish_stt/service/` | service: `app.py` (FastAPI), `pipeline.py` (session, events), `endpointer.py`, `frontend.py` (gate, AEC, resume), `recognizers.py`, `debug_record.py` |
| `src/kanglish_stt/demo/` | live demo app and page |
| `src/kanglish_stt/bench/` | benchmark runner, suite, variants, store, dashboard |
| `src/kanglish_stt/` (rest) | text clean-up (`backtranslit`, `placefix`, `unitfix`), `slots`, `scoring`, `split_guard`, `realcalls`, `db` |
| `scripts/` | entry points by job: `run/` (service, demo, voice tool, replay), `bench/` (bench, eval gate, regression), `data/` (data and test-set builds), `train/` (training), `ops/` (database, real calls), `tools/` (name check, history scan, network guard, file guide). `real_calls_task.cmd` stays in `scripts\` for the scheduled tasks. Every file: [FILE_GUIDE.md](FILE_GUIDE.md) |
| `configs/` | live: `service.yaml`, `bench.yaml`, `eval_gate.yaml`, `real_calls.yaml`, `database.yaml`, text-clean-up lists; `finetune/` = one config per training run |
| `db/migrations/` | numbered SQL migrations (0001 core, 0002 bench, 0003 bench front end, 0004 dialog for the brain, 0005 suppression list; all applied to `stt` and `stt_test` since 2026-11-25) |
| `experiments/` | numbers of every run (configs, histories, gate JSONs, reports); checkpoints git-ignored |
| `tests/` | unit and integration (867 tests on 2026-11-28; [TESTING.md](TESTING.md)), golden clips (local), regression list |
| `src/runamarga_gateway/`, `configs/gateway.yaml` | the call gateway; the brain comes from the Runamarga-LLM repo (§7) |
| `docs/history/` | superseded docs and old plans, kept as written |

## 7. LLM brain

Moved to its own repo, **Runamarga-LLM** (the folder next to this repo, `../Runamarga-LLM`, split from branch `llm-brain` at commit
`08a3435`, 2026-11-21): dialog manager, policy, extraction, LLM jobs, Stage-1 / Stage-2 training, their tests and
docs. The gateway imports it from `configs/gateway.yaml` `brain_src` (env `RUNAMARGA_BRAIN_SRC` overrides) and falls
back to the echo brain without it. That repo reads from this one, read-only: the text modules (drift check),
`data/private/speakers.json` (name scan), `db/migrations`, `.venv` (GGUF converter) and, for data builds only, the
locks / manifests / labels / eval outputs. Protocol: [DIALOG_API.md](DIALOG_API.md).

**Other open items:**
- `docs/Runamarga_Voice_Agent_PRD_v2.md` is not in the repo yet.
- The original download ("THE SH 01-…") can be deleted from the project once E: is connected and confirms the
  original (746 of 748 files verified in `data/raw/`).
- **Data loss 2026-11-19** (accepted by the owner; details in [STT_LESSONS.md](STT_LESSONS.md)): a `--help` smoke run
  executed three scripts. `train_tel.jsonl` (sv1_D's pre-split list) is lost and **RECONSTRUCTED** from
  `nemo_sv1_D/train.jsonl` (2,034 of 2,118 rows; note next to the file); the 33 `sv1_D_empty` silence clips were
  regenerated (synthetic, content differs); `data/work/locks/heldout_speaker_hashes.txt` was emptied and has been
  **rebuilt 2026-11-21** from the local copies (9,307 hashes, as before; [STT_LESSONS.md](STT_LESSONS.md)); an empty or
  missing lock list now fails loudly (`split_guard.lock_hashes`). Rule since: scripts are verified by compile / import only, never executed; every script answers `--help`
  without work (static test).
