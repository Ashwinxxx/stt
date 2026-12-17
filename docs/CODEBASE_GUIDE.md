# Codebase guide

Every folder and every source file, script and config of this repo: what it does, what goes in and out, its main parts, who calls it, which config it reads and which tests cover it. Hand-written descriptions; the cross references were taken from the code on 2026-11-28. The generated per-file index (docstrings, imports) is [FILE_GUIDE.md](FILE_GUIDE.md): regenerate it with `scripts/tools/file_guide.py`. How the parts fit: [ARCHITECTURE.md](ARCHITECTURE.md).

Short paths in the tables: `gw/` = `src/runamarga_gateway/`, `s/` = `scripts/`, plain names = `src/kanglish_stt/` or a test file. Every script is also covered by `test_script_help_safety` (answers `--help` without work).

## Folders

| Folder | What | In git |
|---|---|---|
| `src/kanglish_stt/` | the STT: service, model wrapper, text, slots, scoring, storage, bench, demo | yes |
| `src/runamarga_gateway/` | the call gateway | yes |
| `scripts/` | entry points by job: `run/`, `bench/`, `data/`, `train/`, `ops/`, `tools/` | yes |
| `configs/` | every setting; `finetune/` one recipe per training run | yes |
| `db/migrations/` | PostgreSQL schema, numbered plain SQL | yes |
| `tests/` | `unit/`, `integration/` (needs the test database), `regression/` (real mistakes), `golden/` (local only) | yes, except golden clips |
| `docs/` | documentation; `adr/` decisions; `history/` superseded docs | yes |
| `experiments/` | numbers of every run (configs, histories, reports); checkpoints are not in git | numbers only |
| `requirements/`, `pyproject.toml` | pins and locks of the main environment | yes |
| `docker/` | a Dockerfile for a later Linux GPU server (not used now) | yes |
| `models/`, `data/`, `logs/` | model files, audio and labels, logs | **never** (git-ignored) |
| `.venv`, `.venv-ns`, `.venv-brain`, `.venv-llmtrain` | main, echo canceller, brain, LLM training environments | never |

Package markers (`__init__.py`) only make the folders importable and are not listed below; `src/kanglish_stt/bench/__init__.py` holds the bench's shared paths.

## Service (live STT pipeline)

The STT that a call talks to. Read `pipeline.py` first: everything else is called from `StreamSession.feed()`.

| File | What it does | In → out | Main parts | Called by | Config | Tests |
|---|---|---|---|---|---|---|
| `src/kanglish_stt/service/app.py` | The STT service: FastAPI app with the streaming WebSocket `/v1/stream`, the file API `POST /v1/transcribe` and `/health`. One `StreamSession` per socket; model calls behind one lock; sessions parked for resume; optional real-call and debug recording. | PCM16 frames, `end`, `agent_speaking` → JSON events | `decode`, `create_app` | `s/run/serve_stt.py`, `bench/dashboard.py`, `bench/suite.py`, `demo/app.py` | `real_calls.yaml`, `service.yaml` | `test_echo_api.py`, `test_realcalls.py`, `test_service.py`, `test_turn_loss.py` |
| `src/kanglish_stt/service/debug_record.py` | Opt-in recorder of live demo sessions (audio, every event, the settings) into `data/demo_debug/` for `replay_session.py`. | frames + events → files (git-ignored) | `DebugRecorder` | `service/app.py` | `service.yaml` | – |
| `src/kanglish_stt/service/endpointer.py` | Frame-by-frame endpointer: 25 ms windows every 10 ms, energy start over an adaptive floor, Silero confirmation inside a turn, long-pause rule, 8 s cut at the quietest frame, pre-roll and end padding. | samples → `Segment`s (start, end, audio, reason) | `EndpointerConfig`, `Segment`, `Endpointer` | `s/bench/endpointer_sweep.py`, `s/bench/turn_study.py`, `service/pipeline.py` | – | `test_service.py`, `test_turn_loss.py` |
| `src/kanglish_stt/service/frontend.py` | Optional layers around the endpointer, each behind a `frontend:` switch: AEC worker client (`AECWorker`, `StreamAEC`), the old echo gate (`EchoGate`), the barge-in gate (`BargeGate`, `EchoFront`, off), the caller's level for the loudness gate (`CallerProfile`), `active_level_db`. | mic + playback frames → cleaned frames / may-it-count flags | `FrontendConfig`, `active_level_db`, `AECWorker`, `CallerProfile`, `StreamAEC`, `EchoGate` | `s/bench/echo_options.py`, `s/run/replay_session.py`, `service/pipeline.py` | `service.yaml` | `test_barge_gate.py`, `test_echo_api.py`, `test_turn_loss.py` |
| `src/kanglish_stt/service/pipeline.py` | The per-call session and its settings. `ServiceConfig` (all of `configs/service.yaml`), `Postprocessor` (place names → amount units → back-transliteration), `StreamSession.feed()`: echo front end, endpointer, candidate / cancel / end-of-turn logic, speculative decode, loudness gate, finals, joined finals, slots. | float samples (+ playback copy) → event dicts | `ServiceConfig`, `Postprocessor`, `StreamSession`, `pcm16_to_float` | `s/bench/echo_options.py`, `s/bench/endpointer_sweep.py`, `s/bench/eval_gate.py`, `s/bench/turn_study.py` +8 | `service.yaml` | `test_barge_gate.py`, `test_echo_api.py`, `test_lang.py`, `test_live_demo.py`, `test_realcalls.py` +2 |
| `src/kanglish_stt/service/recognizers.py` | The model behind a name: `load_recognizer('sv1_D' / 'sravaani1' / '*.nemo' / 'fake')`. `NemoRecognizer` wraps the NeMo model; `FakeRecognizer` gives deterministic text for CPU tests. | 16 kHz audio → (text, word confidences) | `Recognizer`, `FakeRecognizer`, `NemoRecognizer`, `load_recognizer` | `s/bench/eval_gate.py`, `s/bench/turn_study.py`, `s/run/replay_session.py`, `bench/engines.py` +1 | `service.yaml` | `test_barge_gate.py`, `test_echo_api.py`, `test_live_demo.py`, `test_realcalls.py`, `test_service.py` |
| `src/kanglish_stt/service/turn.py` | Audio cues for the turn-end study (energy fall, pitch track, ending words). Not used live since the learned detector was removed. | turn audio + text → cue features | `norm`, `ending`, `f0_track`, `cues` | – | – | – |
| `src/kanglish_stt/service/vad_models.py` | Silero VAD on ONNX Runtime (CPU, one shared session, state per stream): speech probability every 32 ms. | 8 / 16 kHz samples → probabilities | `SileroVAD` | `s/run/fake_call.py`, `service/app.py`, `service/endpointer.py` | – | – |

## Front end

`frontend.py` is in the service table above. It holds the loudness gate (on), resume (on), and the two echo layers (barge-in gate, AEC), which are off until a real phone line is measured. Why each is on or off: [ARCHITECTURE.md §5](ARCHITECTURE.md#5-building-block-view), [NOISE_FRONTEND.md](NOISE_FRONTEND.md), [ECHO_OPTIONS.md](ECHO_OPTIONS.md). The echo canceller itself runs in a separate process, `scripts/run/aec_worker.py` (run scripts, below).

## Model

How sv1_D is loaded and decoded, and the audio it gets.

| File | What it does | In → out | Main parts | Called by | Config | Tests |
|---|---|---|---|---|---|---|
| `src/kanglish_stt/audio.py` | Audio reading (WAV directly, other formats through PyAV), mono mix, resampling (soxr), the clean 16 kHz path the model gets, the telephone 8 kHz copies. | files / arrays → float32 arrays | `warm_up`, `read_audio`, `load_mono`, `resample`, `to_clean16k`, `to_tel8k_16k` | `s/bench/endpointer_sweep.py`, `s/bench/eval_gate.py`, `s/bench/latency_bench.py`, `s/bench/live_latency_check.py` +8 | – | `test_audio.py`, `test_prep_timing.py` |
| `src/kanglish_stt/models/sravaani1_nemo.py` | Loads SraVaani-1.0 / sv1_* `.nemo` files the way the export computed them (`unmask_subsampling`), sets greedy TDT decoding with the CUDA-graph decoder and word confidence, times each stage. | `.nemo` + 16 kHz audio → text, confidences, timings, GPU memory | `UnmaskedConvSequential`, `unmask_subsampling`, `load`, `transcribe`, `SraVaani1Nemo` | `s/bench/latency_bench.py`, `s/bench/vaani_en_check.py`, `s/data/label_q4.py`, `s/run/mytest_server.py` +2 | – | – |
| `src/kanglish_stt/vad.py` | Offline energy VAD that splits a long recording into utterances (file API, voice tool). | 16 kHz signal → [(start, end)] | `frame_db`, `split` | `s/run/mytest_server.py` | – | `test_vad.py` |

## Text and slots

Live post-processing (`backtranslit`, `placefix`, `unitfix`), language and slots; `cleanup`, `spoken`, `translit` serve labels and scoring.

| File | What it does | In → out | Main parts | Called by | Config | Tests |
|---|---|---|---|---|---|---|
| `src/kanglish_stt/backtranslit.py` | English words that the model wrote in Kannada script → Latin script. Phonetic keys against an English word list and the product vocabulary; never converts a word the data-driven Kannada lexicon knows as Kannada; suffix-aware (ಲೋನ್ಗೆ → loanಗೆ). | text → text | `en_key`, `kn_key`, `BackTransliterator` | `s/bench/eval_gate.py`, `s/bench/report_by_sentence_type.py`, `s/bench/score_seen_unseen.py`, `s/data/build_kannada_lexicon.py` +5 | `backtranslit.yaml`, `domain_terms.yaml`, `kannada_lexicon.yaml` | `test_backtranslit.py`, `test_backtranslit_auto.py`, `test_backtranslit_natural.py`, `test_service.py` |
| `src/kanglish_stt/cleanup.py` | Script clean-up of model drafts for training labels: script of each character, mixed-script words, loan-word maps, the keep / drop decision. | draft text → `Cleaned` (status, text, reasons) | `script_of`, `other_script_name`, `word_ok`, `loanword_maps`, `Cleaned`, `inspect_words` | `s/bench/report_by_sentence_type.py`, `s/data/build_kannada_lexicon.py`, `s/data/cleanup_drafts.py`, `s/data/recover_labels.py` +6 | `domain_terms.yaml` | `test_cleanup.py` |
| `src/kanglish_stt/dryrun.py` | Dry run by default for scripts that change files: `Out` lists every write, copy and deletion, and makes them only with `--write` (owner rule 2026-11-21). | planned changes → files (with `--write`) | `Out`, `Out.add_flag`, `Out.open`, `Out.manifest`, `Out.done` | `s/data/*` (converted scripts) | – | `test_script_write_flag.py`, `test_script_help_safety.py` |
| `src/kanglish_stt/lang.py` | Per-turn language from the scripts of the letters: `kn`, `en`, `kn-en`, `other`, shares, the other script's name. | text → language fields | `turn_language` | `service/pipeline.py` | – | `test_gateway_compliance.py`, `test_lang.py` |
| `src/kanglish_stt/numbers.py` | Number words ↔ values for Kannada and Indian English (lakh, crore, mixed scripts, digits in text), runs of number words, normalisation. | text → values / normalised text | `word_value`, `parse_run`, `split_run`, `number_runs`, `digit_expressions`, `recover_digits` | `s/data/build_sv1_D_data.py`, `s/data/label_q4.py`, `s/data/match_transcripts.py`, `s/data/recover_labels.py` +5 | – | `test_numbers.py` |
| `src/kanglish_stt/periods.py` | The period an amount is said for (per month / per year) as a small generated grammar. | text → period | `forms`, `fold`, `period_of` | `slots.py` | – | – |
| `src/kanglish_stt/placefix.py` | Place-name correction by phonetic key against `configs/place_names.yaml` ("hasur road" → "Hosur road"). | text → (text, changes) | `places`, `correct` | `s/bench/report_by_sentence_type.py`, `s/run/mytest_server.py`, `service/pipeline.py`, `slots.py` | `place_names.yaml` | `test_placefix.py` |
| `src/kanglish_stt/slots.py` | Slots a loan call needs, from a transcript: amount (with unit form, ambiguity, corrections), period, loan type, purpose, yes / no, want, place, phone; slot hit counting for the benchmark. | text → slot values | `unit_forms`, `unread_tail`, `amount_info`, `amount`, `loan_type`, `yes_no` | `s/bench/eval_gate.py`, `s/data/audit_q4.py`, `bench/metrics.py`, `bench/runner.py` +3 | `backtranslit.yaml`, `place_names.yaml` | `test_slots.py` |
| `src/kanglish_stt/spoken.py` | Formal-script → spoken-form table learned from model drafts (scoring and label recovery, not the live path). | pairs of texts → table; text → spoken text | `kannada_only`, `align`, `build_table`, `apply_names`, `apply_spoken` | `s/bench/report_by_sentence_type.py`, `s/data/recover_labels.py`, `scoring.py` | `spoken_forms.yaml` | `test_spoken.py` |
| `src/kanglish_stt/translit.py` | Rough Kannada → Latin romanisation, only to compare texts across scripts. | text → comparable string, similarity | `romanize`, `comparable`, `char_error_rate`, `similarity` | `s/data/label_q4.py`, `s/data/make_meta_test.py`, `s/data/match_transcripts.py`, `s/data/recover_labels.py` +6 | – | `test_cleanup.py` |
| `src/kanglish_stt/unitfix.py` | Amount-unit safety net: a near-miss of crore / lakh right after a number becomes the unit. Deliberately narrow. | text → (text, words changed) | `is_number`, `fix_units` | `s/bench/eval_gate.py`, `s/bench/paired_compare.py`, `s/run/mytest_server.py`, `service/pipeline.py` | – | `test_unitfix.py` |

## Data, scoring, storage

Everything around the data: manifests, locks, the leakage guard, scoring, the real-call store, the database.

| File | What it does | In → out | Main parts | Called by | Config | Tests |
|---|---|---|---|---|---|---|
| `src/kanglish_stt/autolabel.py` | Decides a training label from two models' cleaned drafts (agree / prefer / drop). | two drafts → label decision | `decide` | `s/data/build_labels.py` | – | `test_autolabel.py` |
| `src/kanglish_stt/benchmarks.py` | Public Kannada benchmarks (FLEURS, Kathbath, IndicTTS, Vaani) loaded and scored as the SraVaani-1.0 paper does. | local benchmark files → (audio, reference) lists, WER | `normalise_official`, `word_edits`, `wer`, `fleurs_kn`, `kathbath_speaker`, `kathbath_kn` | `s/bench/eval_gate.py`, `s/bench/vaani_en_check.py`, `s/data/audit_q4.py` | – | `test_eval_gate.py`, `test_slots.py` |
| `src/kanglish_stt/db.py` | PostgreSQL connection (settings from `configs/database.yaml` + `.env`) and the migration runner (`migrate(conn, only=...)`, refuses a changed migration). | settings → connection; migrations → applied versions | `settings`, `connect`, `migrations`, `migrate` | `s/ops/db.py`, `s/ops/suppression.py`, `bench/dashboard.py`, `bench/store.py` +3 | `database.yaml` | `test_realcalls_db.py`, `test_suppression_db.py`, `test_bench.py`, `test_live_demo.py` |
| `src/kanglish_stt/labelstudio.py` | Rules from the Label Studio phase (drafts allowed, progress, reference gate). Label Studio itself is archived; the rules are still tested. | manifest rows → task data / checks | `DraftNotAllowed`, `token`, `api`, `projects_by_title`, `all_tasks`, `task_data` | – | `test_locks.json` | `test_labelstudio_rules.py` |
| `src/kanglish_stt/manifest.py` | NeMo JSONL manifests: read, write, validate, parse our file names. | manifest files ↔ rows | `parse_filename`, `validate_entry`, `read_manifest`, `write_manifest` | `s/bench/check_text_overlap.py`, `s/bench/eval_gate.py`, `s/bench/report_by_sentence_type.py`, `s/bench/score_seen_unseen.py` +8 | – | `test_data_files.py`, `test_manifest.py`, `test_split_guard.py` |
| `src/kanglish_stt/realcalls.py` | Real-call test storage (consent only): recorder per call side, file or PostgreSQL store, salted customer key and hold-out, review flags, export, deletion and retention, BitLocker check. | events + audio → stored call; queries → review queue, export | `RealCallsConfig`, `bitlocker_on`, `valid_call_id`, `customer_key`, `split_for`, `load_holdout` | `s/ops/backup_real_calls.py`, `s/ops/db.py`, `s/ops/real_calls.py`, `bench/runner.py` +5 | `database.yaml`, `real_calls.yaml` | `test_realcalls_db.py`, `test_realcalls.py`, `test_slots.py`, `test_turn_loss.py` |
| `src/kanglish_stt/regression.py` | The real-mistakes regression list: load cases, check a model's text. | `tests/regression/real_mistakes.yaml` → pass / fail | `load_cases`, `has`, `check`, `run` | `s/bench/eval_gate.py`, `s/bench/run_regression.py` | – | – |
| `src/kanglish_stt/scoring.py` | Scoring against the script references: normalisation, edit distance, numbers, domain terms, English-in-Latin, names, want polarity, bootstrap confidence intervals. | (reference, hypothesis) → metrics | `normalise`, `edit_distance`, `numbers_in`, `term_forms`, `terms_in`, `english_words` | `s/bench/check_text_overlap.py`, `s/bench/eval_gate.py`, `s/bench/report_by_sentence_type.py`, `s/bench/score_seen_unseen.py` +6 | `domain_terms.yaml` | `test_scoring.py` |
| `src/kanglish_stt/split_guard.py` | Locked test sets and the leakage guard every training script calls first: manifest digests, audio-hash index, lock hash lists (an empty list fails). | manifests + locks → pass or `LeakageError` | `LeakageError`, `manifest_digest`, `hash_list_digest`, `audio_hash_index`, `load_locks`, `lock_hashes` | `s/bench/check_text_overlap.py`, `s/bench/eval_gate.py`, `s/bench/report_by_sentence_type.py`, `s/bench/score_seen_unseen.py` +8 | `test_locks.json` | `test_data_files.py`, `test_realcalls.py`, `test_split_guard.py` |
| `src/kanglish_stt/transcripts.py` | Parses the existing transcript PDFs (read-only) into turn lines and repairs broken Kannada text. | extracted PDF text → turn lines | `repair_kannada`, `parse_extracted`, `to_style` | `s/data/convert_matched.py`, `s/data/label_q4.py`, `s/data/make_meta_test.py`, `s/data/make_script_test.py` +2 | – | `test_transcripts.py` |

## Benchmark

The benchmark runs the real streaming pipeline and stores append-only rows ([BENCHMARK.md](BENCHMARK.md)).

| File | What it does | In → out | Main parts | Called by | Config | Tests |
|---|---|---|---|---|---|---|
| `src/kanglish_stt/bench/dashboard.py` | The benchmark dashboard (FastAPI + static page): aggregates from the bench tables, uploads, live turns. | HTTP → JSON / page | `agg_sql`, `rates`, `where`, `disk_usage`, `pct`, `SingleEngine` | `s/bench/bench.py`, `demo/app.py` | `bench.yaml`, `service.yaml` | `test_bench.py` |
| `src/kanglish_stt/bench/engines.py` | The models the bench can run, behind the service's recogniser interface, with call and time counting. | name → counted recogniser | `Counted`, `model_file`, `sha256_file`, `load` | `s/bench/echo_options.py`, `bench/dashboard.py`, `bench/runner.py`, `bench/suite.py` | – | – |
| `src/kanglish_stt/bench/metrics.py` | Per-response counts (alignment, WER / MER / CER parts, script, slot outcomes) that every dashboard number sums. | (reference, hypothesis) → counts | `align`, `counts`, `word_script`, `by_script`, `slot_outcomes`, `score` | `s/bench/echo_options.py`, `bench/dashboard.py`, `bench/runner.py` | – | `test_bench.py` |
| `src/kanglish_stt/bench/resources.py` | GPU, process and RAM sampling during a run, without extra packages. | → resource rows | `ram_mib`, `rss_mib`, `gpu`, `gpu_proc_mib`, `hardware`, `Sampler` | `bench/dashboard.py`, `bench/suite.py` | – | – |
| `src/kanglish_stt/bench/runner.py` | Runs audio through the real `StreamSession` and turns the events into rows; settings overrides from the command line. | audio → finals, events, timing rows | `bench_config`, `parse_overrides`, `apply_overrides`, `Engine`, `stream_clip`, `recovery` | `s/bench/bench.py`, `s/bench/echo_options.py`, `bench/dashboard.py`, `bench/suite.py` | `bench.yaml`, `service.yaml` | – |
| `src/kanglish_stt/bench/static/app.js` | Dashboard page logic. | – | – | – | `bench.yaml` | – |
| `src/kanglish_stt/bench/static/index.html` | Dashboard page. | – | – | `bench/dashboard.py`, `demo/app.py` | – | – |
| `src/kanglish_stt/bench/static/styles.css` | Dashboard styles. | – | – | `bench/static/index.html`, `demo/static/index.html`, `demo/static/tests.html` | – | `test_live_demo.py` |
| `src/kanglish_stt/bench/store.py` | Append-only writes to the bench tables (`Store`). | rows → PostgreSQL | `git_state`, `Store` | `s/bench/bench.py`, `bench/dashboard.py`, `bench/suite.py` | – | `test_bench.py` |
| `src/kanglish_stt/bench/suite.py` | A full benchmark run of one model: clean sets, the locked noisy set (noise, codecs, pitch, gain, line), no-speech clips, reliability (loss, jitter, gaps, barge-in, reconnect), real-time streams. | model name → rows in the bench tables | `test_clips`, `pitch_info`, `seed_of`, `build_noisy`, `noisy_conditions`, `load_noisy` | `s/bench/bench.py`, `s/bench/echo_options.py`, `s/data/build_sv1_F_data.py`, `bench/dashboard.py` | `bench.yaml`, `service.yaml` | – |
| `src/kanglish_stt/bench/variants.py` | Deterministic audio variants from a spec: noise at an SNR, codecs, pitch, gain, dropouts, jitter, barge-in echo, line noise. | clip + spec → variant audio | `noise_source`, `available_noise_types`, `noise_signal`, `mix_snr`, `codec_roundtrip`, `pitch_shift` | `s/bench/echo_options.py`, `s/data/build_sv1_F_data.py`, `bench/dashboard.py`, `bench/suite.py` | – | `test_bench.py` |

## Live demo

The browser demo ([LIVE_DEMO.md](LIVE_DEMO.md)).

| File | What it does | In → out | Main parts | Called by | Config | Tests |
|---|---|---|---|---|---|---|
| `src/kanglish_stt/demo/app.py` | The live demo: the STT service plus a page with microphone streaming, live turns, slots, dropped turns shown greyed, sessions saved on request. | browser audio → page | `save_session`, `create_demo_app` | `s/run/live_demo.py` | `backtranslit.yaml`, `service.yaml` | `test_live_demo.py` |
| `src/kanglish_stt/demo/static/app.js` | Demo page wiring: microphone, WebSocket, rendering. | – | – | – | – | – |
| `src/kanglish_stt/demo/static/client.js` | Demo client logic without the DOM: framing for `/v1/stream`, session state from the events. | – | – | `demo/static/app.js`, `demo/static/tests.html`, `demo/static/tests.js` | – | `test_live_demo.py` |
| `src/kanglish_stt/demo/static/index.html` | Demo page. | – | – | `bench/dashboard.py`, `demo/app.py` | – | – |
| `src/kanglish_stt/demo/static/styles.css` | Demo styles. | – | – | `bench/static/index.html`, `demo/static/index.html`, `demo/static/tests.html` | – | `test_live_demo.py` |
| `src/kanglish_stt/demo/static/tests.html` | Page that runs `tests.js`. | – | – | `demo/app.py`, `demo/static/client.js`, `demo/static/index.html`, `demo/static/tests.js` | – | `test_live_demo.py` |
| `src/kanglish_stt/demo/static/tests.js` | Browser tests of `client.js` (run headless by `tests/unit/test_live_demo.py`). | – | – | `demo/static/tests.html` | – | `test_live_demo.py` |
| `src/kanglish_stt/demo/static/worklet.js` | Audio worklet: hands each 128-sample block to the page. | – | – | `demo/static/app.js` | – | `test_live_demo.py` |

## Gateway

The call path between the phone and the STT / brain / TTS ([GATEWAY.md](GATEWAY.md)). Read `call.py` first.

| File | What it does | In → out | Main parts | Called by | Config | Tests |
|---|---|---|---|---|---|---|
| `src/runamarga_gateway/brain.py` | Where the brain comes from: `make_brain('auto' / 'dialog' / 'echo')` imports the pinned Runamarga-LLM (`brain_src`) or falls back to `EchoBrain`; warm-up. | settings → brain object | `EchoBrain`, `brain_src`, `make_brain`, `warm_up`, `brain_kind` | `gw/server.py` | `gateway.yaml` | `test_gateway.py`, `test_gateway_acks.py`, `test_gateway_compliance.py`, `test_gateway_turns.py` |
| `src/runamarga_gateway/call.py` | One phone call: the 20 ms clock, playback and barge-in, STT events → Dialog API messages (speculative turn, cancel, abort, commit, early commit), acknowledgement clips on `ack_ok`, `spoken`, disclosure and compliance rules, silence after a refusal / deletion confirmation, timings. | caller frames + STT events + brain answers → agent audio, brain messages, timeline | `discloses`, `lead_honorific`, `CallMeta`, `Turn`, `Candidate`, `Playing` | `gw/server.py` | `gateway.yaml` | `test_gateway.py`, `test_gateway_compliance.py`, `test_gateway_turns.py`, `test_integration_guide.py`, `test_suppression.py` |
| `src/runamarga_gateway/clips.py` | Acknowledgement clips: the folder loader with its rules (`clips.yaml`, 8 kHz, 0.2–0.4 s, at least 6 per language, honorific declared), placeholder tones, rotation per call. | folder → `ClipBank`; (lang, hon) → next clip | `Clip`, `ClipBank`, `Rotation` | `s/run/fake_call.py`, `gw/call.py`, `gw/server.py` | `gateway.yaml` | `test_gateway_acks.py`, `test_integration_guide.py` |
| `src/runamarga_gateway/codecs.py` | G.711 μ-law / A-law and PCM16 codecs, names and aliases. | bytes ↔ float frames | `ulaw_decode`, `alaw_decode`, `ulaw_encode`, `alaw_encode`, `slin_decode`, `slin_encode` | `s/bench/gateway_acceptance.py`, `s/run/fake_call.py`, `gw/call.py`, `gw/clips.py` +4 | – | `test_gateway.py`, `test_gateway_acks.py`, `test_integration_guide.py` |
| `src/runamarga_gateway/jitter.py` | Jitter buffer with loss concealment and catch-up after a burst. | (seq, frame) → frames on the clock | `JitterBuffer` | `gw/call.py` | – | `test_gateway.py` |
| `src/runamarga_gateway/mock_tts.py` | Stand-in TTS: a speech-like tone whose length follows the text; names its voices (`langs`). | text → 20 ms frames | `MockTTS` | `gw/call.py`, `gw/server.py` | – | `test_gateway.py`, `test_gateway_acks.py`, `test_gateway_compliance.py`, `test_integration_guide.py` |
| `src/runamarga_gateway/server.py` | Gateway server: `GatewayConfig` (from `configs/gateway.yaml`), the three transports (telephony WebSocket dialects, AudioSocket, RTP), call details (`/v1/calls/meta`), `/v1/outbound/check`, timelines, health; the suppression list's hooks and the actions spool. | provider connections → calls; HTTP → JSON | `GatewayConfig`, `Gateway`, `create_app` | `s/ops/suppression.py`, `s/run/serve_gateway.py` | `gateway.yaml` | `test_gateway.py`, `test_gateway_acks.py`, `test_gateway_compliance.py`, `test_gateway_turns.py`, `test_integration_guide.py` +1 |
| `src/runamarga_gateway/speech.py` | A reply as it is played: clauses with their frames, heard-clause counting, the interface for a streaming TTS (`Speech`, `speak`). | text → `Speech`; frames sent → clauses heard | `split_clauses`, `Clause`, `Speech`, `speak` | `gw/call.py` | – | `test_gateway_acks.py`, `test_integration_guide.py` |
| `src/runamarga_gateway/stt.py` | The STT side of a call: `ServiceStt` (WebSocket client, stereo frames) and `ScriptedStt` (energy-based stand-in for tests). | frames → STT events | `stereo_pcm16`, `ServiceStt`, `ScriptedStt` | `gw/server.py` | – | `test_gateway.py` |
| `src/runamarga_gateway/suppression.py` | The suppression list: number normalisation and keyed hash, the fail-closed check, the background writer with retries, the spool sync, operator functions. | numbers / actions → table rows; number → `Decision` | `SuppressionError`, `load_key`, `create_key`, `key_id`, `normalise`, `number_hash` | `s/ops/suppression.py`, `gw/server.py` | `gateway.yaml` | `test_suppression_db.py`, `test_integration_guide.py`, `test_suppression.py` |
| `src/runamarga_gateway/wire.py` | RTP packets and Asterisk AudioSocket frames. | bytes ↔ packets / frames | `RtpPacket`, `rtp_parse`, `rtp_build`, `SeqUnwrap`, `as_frame`, `as_uuid_frame` | `s/run/fake_call.py`, `gw/server.py` | – | `test_gateway.py`, `test_suppression.py` |

## Scripts: run

Entry points that start something.

| File | What it does | In → out | Main parts | Called by | Config | Tests |
|---|---|---|---|---|---|---|
| `scripts/run/aec_worker.py` | The echo canceller worker (WebRTC AEC3 through the LiveKit SDK) in `.venv-ns`, binary pipe protocol, state per stream. | mic + reference → cleaned mic | `rs`, `Methods`, `align`, `read_exact`, `main` | `service/frontend.py` | `service.yaml` | `test_script_help_safety.py` |
| `scripts/run/fake_call.py` | A fake phone call against the gateway in real time, with jitter and loss; prints the timings. | clip → timing report | `load_clip`, `pick_clip`, `speech_end_frame`, `vad_speech_end_s`, `Phone`, `run_call` | – | – | `test_gateway_acks.py`, `test_script_help_safety.py` |
| `scripts/run/live_demo.py` | Starts the live demo (8092). | → running demo | `main` | `s/run/replay_session.py`, `demo/app.py`, `demo/static/tests.js`, `service/debug_record.py` | `service.yaml` | `test_script_help_safety.py` |
| `scripts/run/mytest_server.py` | Voice test tool (8090): sv1_D and the untouched SraVaani-1.0 side by side on recorded or uploaded audio, with tags and scores. | audio → comparison page | `with_conf`, `cleaned`, `back_transliterated`, `script_mix`, `word_diff`, `score_card` | – | `backtranslit.yaml`, `place_names.yaml`, `service.yaml` | `test_mytest_helpers.py`, `test_script_help_safety.py` |
| `scripts/run/replay_session.py` | Explains a recorded demo session turn by turn and replays it with other front-end settings. | session folder → report | `load_wav`, `levels`, `level_verdict`, `turns`, `render`, `lost` | `s/run/live_demo.py`, `service/debug_record.py` | `service.yaml` | `test_script_help_safety.py` |
| `scripts/run/serve_gateway.py` | Starts the call gateway (8093 / 8094 / 8095). | flags → running gateway | `main` | `configs/gateway.yaml` | – | `test_gateway_acks.py`, `test_script_help_safety.py` |
| `scripts/run/serve_stt.py` | Starts the STT service (port 8091) with the outbound network blocked and recorded. | → running service | `main` | `configs/service.yaml`, `s/run/serve_gateway.py` | `service.yaml` | `test_script_help_safety.py` |

## Scripts: bench

Measurements: benchmark, gate, studies, acceptance.

| File | What it does | In → out | Main parts | Called by | Config | Tests |
|---|---|---|---|---|---|---|
| `scripts/bench/bench.py` | Benchmark command: `run` (one model, all parts, refuses while a model-loading service is up), `build-noisy` (once, locked), `serve` (dashboard 8096). | → bench tables / dashboard | `busy_ports`, `main` | `configs/bench.yaml`, `s/bench/latency_bench.py`, `bench/dashboard.py`, `bench/static/app.js` +1 | – | `test_script_help_safety.py` |
| `scripts/bench/check_text_overlap.py` | How much of a locked set's reference text appears in the training labels. | manifests → overlap | `grams`, `main` | `s/bench/score_seen_unseen.py` | – | `test_script_help_safety.py` |
| `scripts/bench/echo_options.py` | The echo study: options in front of the session (AEC, alignment, gates, half-duplex, provider cancellation) in three scenes. | clips → merge / self-stop / WER per option | `db`, `echo_ir`, `speech_span`, `Align`, `Barge`, `Option` | – | – | `test_barge_gate.py`, `test_script_help_safety.py` |
| `scripts/bench/endpointer_sweep.py` | End-of-speech silence threshold sweep (CPU, no model). | clips → cut / latency table | `line_noise`, `run`, `main` | `s/bench/turn_study.py` | `service.yaml` | `test_script_help_safety.py` |
| `scripts/bench/eval_gate.py` | The permanent evaluation gate: public benchmarks, our sets, launch targets, robustness, paired checks, regression list; one verdict per model. | model → gate JSON | `Pipeline`, `audio_at`, `section_a`, `mer`, `clip_metrics`, `group_metrics` | `configs/eval_gate.yaml`, `configs/finetune/sv1_D.yaml`, `db/migrations/0002_bench.sql`, `s/bench/gate_report.py` +5 | `eval_gate.yaml` | `test_script_help_safety.py` |
| `scripts/bench/gate_report.py` | One pass / fail report over several gate runs (numbers only). | gate JSONs → markdown | `as_pct`, `latest`, `fmt`, `table`, `metric_rows`, `build` | – | `eval_gate.yaml` | `test_script_help_safety.py` |
| `scripts/bench/gateway_acceptance.py` | The gateway acceptance test: 50 locked clips as fake calls; per-stage times and counts. | running services → result JSON | `pick`, `vram`, `Call`, `run`, `pct`, `report` | – | – | `test_script_help_safety.py` |
| `scripts/bench/latency_bench.py` | Per-utterance model latency of a `.nemo` model. | model → latency stats | `pct`, `stats`, `main` | – | – | `test_script_help_safety.py` |
| `scripts/bench/live_latency_check.py` | Wall-clock latency of the running service with clips streamed in real time. | service → latency | `stream`, `main` | – | – | `test_script_help_safety.py` |
| `scripts/bench/paired_compare.py` | Paired checks between two models' cached gate outputs, without transcribing again. | cached texts → comparison | `rows`, `main` | – | `eval_gate.yaml` | `test_script_help_safety.py` |
| `scripts/bench/report_by_sentence_type.py` | Kannada-only, English-only and mixed sentences scored apart. | outputs → per-type scores | `is_kn`, `sentence_type`, `kn_words`, `metrics`, `paired`, `main` | – | – | `test_script_help_safety.py` |
| `scripts/bench/run_regression.py` | Runs the regression list on one model through the gate pipeline. | model → pass / fail per case | `main` | – | – | `tests/regression/real_mistakes.yaml`, `test_script_help_safety.py` |
| `scripts/bench/score_seen_unseen.py` | Re-scores saved outputs split by whether the sentence was seen in training. | outputs → split scores | `near_duplicate`, `main` | `s/bench/report_by_sentence_type.py` | – | `test_script_help_safety.py` |
| `scripts/bench/turn_analyse.py` | Turn-end study stage 2 (CPU): text-completeness model, detector, policy sweep. | rows → policy numbers | `spec_start`, `norm`, `ending`, `load`, `text_corpus`, `train_text_model` | `configs/service.yaml`, `service/pipeline.py`, `service/turn.py` | – | `test_script_help_safety.py` |
| `scripts/bench/turn_study.py` | Turn-end study stage 1 (GPU): every pause in every turn, with text so far and cues. | clips → training rows | `line_noise`, `f0_track`, `cues`, `train_rows`, `collect` | `configs/service.yaml`, `s/bench/turn_analyse.py`, `service/turn.py` | `service.yaml` | `test_script_help_safety.py` |
| `scripts/bench/vaani_en_check.py` | Vaani English, model only: the English-forgetting check. | model → WER | `measure`, `main` | – | – | `test_script_help_safety.py` |

## Scripts: data

Data and test-set builds. They read `data/` (git-ignored); test sets once locked are never rebuilt.

| File | What it does | In → out | Main parts | Called by | Config | Tests |
|---|---|---|---|---|---|---|
| `scripts/data/audit_batch.py` | Read-only audit of every raw file (format, duration, hash). | data/raw → audit | `audio_hash`, `main` | `s/data/build_manifest.py`, `split_guard.py` | – | `test_script_help_safety.py` |
| `scripts/data/audit_q4.py` | Overlap check and copy of a new recording batch (read-only on the source). | source drive → new clips | `low_priority`, `person_of`, `script_line`, `loan_type_of`, `key_of`, `features` | `s/data/label_q4.py` | – | `test_script_help_safety.py` |
| `scripts/data/build_kannada_lexicon.py` | Data-driven Kannada lexicon for back-transliteration. | labels + IndicVoices → `configs/kannada_lexicon.yaml` data | `kn_word`, `sounds_like`, `main` | `configs/backtranslit.yaml`, `backtranslit.py`, `slots.py` | – | `test_backtranslit_auto.py`, `test_script_help_safety.py` |
| `scripts/data/build_labels.py` | Automatic training labels and their sources (train / dev only). | drafts → label manifest | `load_jsonl`, `main` | – | – | `test_script_help_safety.py` |
| `scripts/data/build_manifest.py` | Builds `manifest_all.jsonl` from the raw clips. | data/raw → manifest | `main` | – | – | `test_script_help_safety.py` |
| `scripts/data/build_product_vocab.py` | Generates `configs/product_vocab.yaml` from the product spec. | spec → vocabulary | `spec_terms`, `main` | `configs/product_vocab.yaml`, `backtranslit.py` | `product_vocab.yaml` | `test_script_help_safety.py` |
| `scripts/data/build_sv1_D_data.py` | Builds sv1_D's training list (with IndicVoices share and empty clips). | labels → train manifest | `pink`, `mix`, `empty_clip`, `main` | `configs/finetune/sv1_D.yaml`, `configs/finetune/sv1_F.yaml` | – | `test_script_help_safety.py` |
| `scripts/data/build_sv1_F_data.py` | Builds sv1_F's background-voice training copies (not released). | clips + noises → copies | `bench_iv_clips`, `iv_gender`, `load8`, `norm`, `mix`, `segment` | `configs/finetune/sv1_F.yaml` | – | `test_script_help_safety.py` |
| `scripts/data/cleanup_drafts.py` | Runs `cleanup` over model drafts. | drafts → cleaned drafts | `main` | – | – | `test_script_help_safety.py` |
| `scripts/data/convert_matched.py` | Converts matched transcript lines to the style guide. | matches → labels | `main` | – | – | `test_script_help_safety.py` |
| `scripts/data/data_audit.py` | Audio checks of a clip (level, clipping, silence). | clip → measures | `rms_db`, `analyse_clip`, `main` | – | – | `test_script_help_safety.py` |
| `scripts/data/heldout_hashes.py` | Builds the held-out speakers' audio-hash list for the leakage guard. | clips → hash list | `one`, `main` | – | – | `test_script_help_safety.py` |
| `scripts/data/indicvoices_kn.py` | Prepares the IndicVoices Kannada subset and its guards. | dataset → manifests | `token`, `kannada_files`, `reasons`, `hash_like_audit`, `build_guard`, `prepare` | `backtranslit.py` | – | `test_backtranslit_natural.py`, `test_script_help_safety.py` |
| `scripts/data/label_q4.py` | Labels and verifies a new recording batch. | clips → verified labels | `copy_path`, `vocab`, `audio_job`, `prepare`, `verify`, `main` | `s/data/lock_test_set.py`, `s/data/make_test_new_speakers.py` | – | `test_script_help_safety.py` |
| `scripts/data/lock_test_set.py` | Locks a test set: digests and audio hashes into `configs/test_locks.json`. | split dir → lock entry | `main` | `configs/bench.yaml`, `s/bench/bench.py`, `s/data/make_core_test.py`, `s/data/make_meta_test.py` +3 | `test_locks.json` | `test_script_help_safety.py` |
| `scripts/data/make_audio_copies.py` | 16 kHz clean and 8 kHz telephone copies of every clip. | clips → copies | `main` | – | – | `test_script_help_safety.py` |
| `scripts/data/make_core_test.py` | Builds the human-checked core test set. | → test_v2_core | `main` | – | – | `test_script_help_safety.py` |
| `scripts/data/make_meta_test.py` | Builds the metadata-only (unbiased) script test set. | → test_v2_meta | `build_index`, `pick`, `main` | `s/data/label_q4.py` | – | `test_script_help_safety.py` |
| `scripts/data/make_real_speech_test.py` | Builds the real-speech set from approved voice-tool clips. | approved clips → set | `approved`, `main` | `split_guard.py` | `test_locks.json` | `test_script_help_safety.py` |
| `scripts/data/make_script_test.py` | Builds the script-reference test set. | → test_v2_script | `main` | – | – | `test_script_help_safety.py` |
| `scripts/data/make_split.py` | Train / dev / test split by conversation. | manifest → split | `stats`, `hash_order`, `main` | – | – | `test_script_help_safety.py` |
| `scripts/data/make_test_new_speakers.py` | Builds the held-out-speaker test set. | → test_new_speakers | `main` | – | – | `test_script_help_safety.py` |
| `scripts/data/match_transcripts.py` | Matches transcript lines to train / dev clips. | lines + clips → matches | `similarity`, `load`, `main` | `s/data/label_q4.py`, `s/data/make_script_test.py`, `s/data/recover_labels.py`, `autolabel.py` | – | `test_script_help_safety.py` |
| `scripts/data/parse_transcripts.py` | Extracts the transcript PDFs into turn lines. | PDFs → lines.jsonl | `main` | – | – | `test_script_help_safety.py` |
| `scripts/data/recover_labels.py` | Recovers more train / dev labels from the matched role-play script. | drafts + script → labels | `load`, `table_form`, `main` | `configs/spoken_forms.yaml`, `s/data/build_labels.py`, `s/data/build_sv1_D_data.py`, `autolabel.py` | `spoken_forms.yaml` | `test_script_help_safety.py` |

## Scripts: train

Training. The method, the data and the exact commands: [FINE_TUNING.md](FINE_TUNING.md). Stopped until real-call data exists ([STT_LESSONS.md](STT_LESSONS.md)).

| File | What it does | In → out | Main parts | Called by | Config | Tests |
|---|---|---|---|---|---|---|
| `scripts/train/fetch_models.py` | Downloads the base model (only with the owner's approval). | → models/ | `hf_token`, `main` | – | – | `test_script_help_safety.py` |
| `scripts/train/finetune_nemo.py` | Fine-tunes a NeMo transducer from one config (data checks, tokenizer checks, leakage guard, capped durations, early stop). | config → checkpoints + `.nemo` | `public`, `sha256`, `training_text`, `cap_copies`, `has_text`, `prepare` | `s/bench/vaani_en_check.py`, `s/data/build_sv1_D_data.py`, `s/data/build_sv1_F_data.py`, `s/train/train_and_gate.py` | `finetune/sv1_D.yaml`, `finetune/sv1_F.yaml` | `test_script_help_safety.py` |
| `scripts/train/rebuild_sravaani1_nemo.py` | Rebuilds a trainable NeMo model from the SraVaani-1.0 export. | export → `.nemo` | `sha256`, `config`, `main` | `s/train/fetch_models.py`, `models/sravaani1_nemo.py` | – | `test_script_help_safety.py` |
| `scripts/train/train_and_gate.py` | Train, then gate: the only way a new model can replace the main one. | config → model + gate verdict | `main` | `configs/finetune/sv1_D.yaml` | `finetune/sv1_D.yaml` | `test_script_help_safety.py` |

## Scripts: ops

Database, real calls, suppression list, scheduled tasks.

| File | What it does | In → out | Main parts | Called by | Config | Tests |
|---|---|---|---|---|---|---|
| `scripts/ops/backup_real_calls.py` | Weekly mirror of the real-call files to a second drive. | store → backup | `main` | `configs/real_calls.yaml`, `s/real_calls_task.cmd` | `real_calls.yaml` | `test_script_help_safety.py` |
| `scripts/ops/db.py` | Local PostgreSQL: start, stop, status, migrate (`--only`), backup. | command → cluster | `pg`, `ctl`, `backup`, `main` | `configs/database.yaml`, `configs/real_calls.yaml`, `s/ops/pg_setup.py` | `real_calls.yaml` | `test_script_help_safety.py` |
| `scripts/ops/pg_setup.py` | One-time setup of the local cluster and its users. | → cluster, `.env` | `set_env`, `main` | `s/ops/db.py`, `db.py` | `database.yaml` | `test_script_help_safety.py` |
| `scripts/ops/real_calls.py` | Real-call store: status, review queue, export, deletion. | command → store | `status`, `main` | `configs/real_calls.yaml`, `s/ops/backup_real_calls.py`, `s/real_calls_task.cmd` | `real_calls.yaml` | `test_script_help_safety.py` |
| `scripts/ops/suppression.py` | Suppression list for a person: init (key), status, check, add, unresolved, sync. Numbers come from standard input. | command → table | `main` | `configs/gateway.yaml`, `db/migrations/0005_suppression.sql`, `gw/call.py`, `gw/suppression.py` | `gateway.yaml` | `test_suppression.py`, `test_script_help_safety.py` |
| `scripts/real_calls_task.cmd` | Wrapper for the scheduled tasks (purge, backup, database start and backup). | task name → script run | – | `s/ops/backup_real_calls.py` | – | – |

## Scripts: tools

Safety checks and helpers.

| File | What it does | In → out | Main parts | Called by | Config | Tests |
|---|---|---|---|---|---|---|
| `scripts/tools/check_private_names.py` | Pre-commit check: refuses staged changes with a recording speaker's real name. | staged diff → pass / refuse | `patterns`, `staged`, `main` | – | – | `test_script_help_safety.py` |
| `scripts/tools/file_guide.py` | Generates `docs/FILE_GUIDE.md` from the files themselves. | repo → FILE_GUIDE.md | `rel`, `module_name`, `summary`, `functions`, `project_imports`, `main` | – | – | `test_script_help_safety.py` |
| `scripts/tools/gpu_smoke_test.py` | Checks that torch sees the GPU and a small NeMo Conformer runs. | → OK / error | `main` | `docker/Dockerfile`, `s/tools/network_audit.py` | – | `test_script_help_safety.py` |
| `scripts/tools/network_audit.py` | Runs a script with all outbound network blocked and recorded. | script → audit | `main` | – | – | `test_script_help_safety.py` |
| `scripts/tools/scan_history.py` | Scan of the whole git history before a push: paths, binaries, secrets, phone numbers, names, transcript lines. | history → findings | `git`, `main` | – | – | `test_script_help_safety.py` |

## Configs

| File | What it holds | Read by |
|---|---|---|
| `configs/backtranslit.yaml` | Back-transliteration thresholds and protection mode. | `s/run/mytest_server.py`, `backtranslit.py`, `demo/app.py`, `slots.py` |
| `configs/bench.yaml` | Benchmark: test sets, the noisy set's recipe, reliability conditions, offline overrides. | `bench/dashboard.py`, `bench/runner.py`, `bench/static/app.js`, `bench/suite.py` |
| `configs/database.yaml` | PostgreSQL host, port, database names, users (secrets in `.env`). | `s/ops/pg_setup.py`, `db.py`, `realcalls.py` |
| `configs/domain_terms.yaml` | Loan-domain terms: canonical spellings, match patterns. | `backtranslit.py`, `cleanup.py`, `scoring.py` |
| `configs/eval_gate.yaml` | Evaluation gate rules: main model, sets, targets, paired checks. | `s/bench/eval_gate.py`, `s/bench/gate_report.py`, `s/bench/paired_compare.py` |
| `configs/finetune/sv1_D.yaml` | sv1_D's training recipe. | `s/train/finetune_nemo.py`, `s/train/train_and_gate.py` |
| `configs/finetune/sv1_F.yaml` | sv1_F's draft recipe (not released). | `s/train/finetune_nemo.py` |
| `configs/gateway.yaml` | Gateway settings: silence timeout, clip wait and folder, abort message, actions spool, suppression list, `brain_src` (the pinned brain). | `s/ops/suppression.py`, `gw/brain.py`, `gw/call.py`, `gw/clips.py` +2 |
| `configs/kannada_lexicon.yaml` | Kannada words never turned into English (plus the data-driven lexicon). | `backtranslit.py` |
| `configs/labelstudio/transcription.xml` | Label Studio labelling interface (archived phase). | – |
| `configs/place_names.yaml` | Place names for the correction and the checks. | `s/run/mytest_server.py`, `placefix.py`, `slots.py` |
| `configs/product_vocab.yaml` | Generated product vocabulary (do not edit by hand). | `s/data/build_product_vocab.py`, `backtranslit.py` |
| `configs/real_calls.yaml` | Real-call storage: switch, root, retention, backup drive. | `s/ops/backup_real_calls.py`, `s/ops/db.py`, `s/ops/real_calls.py`, `realcalls.py` +1 |
| `configs/service.yaml` | The live STT settings: model, dtype, partials, turn mode and timings, endpointer, front end (loudness gate, resume, echo, barge-in gate). | `s/bench/endpointer_sweep.py`, `s/bench/turn_study.py`, `s/run/aec_worker.py`, `s/run/live_demo.py` +12 |
| `configs/spoken_forms.yaml` | Decisions on the learned formal → spoken table. | `s/data/recover_labels.py`, `backtranslit.py`, `spoken.py` |
| `configs/test_locks.json` | The locked test sets: digests, clip counts, hashes (never edit by hand). | `s/data/lock_test_set.py`, `s/data/make_real_speech_test.py`, `labelstudio.py`, `split_guard.py` |

## Database migrations

| File | Adds |
|---|---|
| `db/migrations/0001_initial.sql` | real-call store: calls, audio paths, turns, slots, flags, reviews, model versions, demo sessions |
| `db/migrations/0002_bench.sql` | benchmark tables, append-only by trigger |
| `db/migrations/0003_bench_frontend.sql` | the front end's record per bench response |
| `db/migrations/0004_dialog.sql` | the brain's dialogue store |
| `db/migrations/0005_suppression.sql` | the suppression list, append-only |

Run them with `scripts/ops/db.py migrate` (`--only NNNN_name` for one). Never edit an applied migration: add a new one ([DATABASE.md](DATABASE.md)).

## Tests

| File | Covers |
|---|---|
| `tests/integration/test_realcalls_db.py` | Real-call storage on the test database (synthetic data). |
| `tests/integration/test_suppression_db.py` | The suppression table on the test database. |
| `tests/regression/real_mistakes.yaml` | Real mistakes that must not come back (run by `run_regression.py`). |
| `tests/unit/conftest.py` | Test settings: the brain runs rules-only, writes no metrics. |
| `tests/unit/test_audio.py` | Audio reading, resampling, codecs. |
| `tests/unit/test_autolabel.py` | Label decisions. |
| `tests/unit/test_backtranslit.py` | Back-transliteration rules. |
| `tests/unit/test_backtranslit_auto.py` | The data-driven lexicon (needs the local lexicon). |
| `tests/unit/test_backtranslit_natural.py` | Natural Kannada stays Kannada (needs local data). |
| `tests/unit/test_barge_gate.py` | The barge-in gate and AEC-when-measured, and that it equals the studied gate. |
| `tests/unit/test_bench.py` | Bench metrics, variants, store (append-only), dashboard. |
| `tests/unit/test_cleanup.py` | Draft clean-up and romanisation. |
| `tests/unit/test_data_files.py` | Consistency of the local data files (skipped without them). |
| `tests/unit/test_docs.py` | The docs stay true: links resolve, every source file in the codebase guide, every package in the licence list. |
| `tests/unit/test_echo_api.py` | Stereo reference frames, `agent_speaking`, the echo layers. |
| `tests/unit/test_eval_gate.py` | Gate rules and reports. |
| `tests/unit/test_finetune_cap.py` | Duration cap and copies in fine-tuning. |
| `tests/unit/test_gateway.py` | Codecs, jitter buffer, wire formats, a call end to end, transports, brain source. |
| `tests/unit/test_gateway_acks.py` | Clips on `ack_ok`, the clip folder and rotation, clauses and `spoken`, abort, timings. |
| `tests/unit/test_gateway_compliance.py` | Disclosure, deletion requests, delete-confirm silence, Hindi, the real brain. |
| `tests/unit/test_gateway_turns.py` | Nothing waits for the brain, cancel, barge-in, refusal silence, honorific. |
| `tests/unit/test_integration_guide.py` | The integration guide's examples against the gateway. |
| `tests/unit/test_labelstudio_config.py` | Label Studio interface file. |
| `tests/unit/test_labelstudio_rules.py` | Label Studio rules. |
| `tests/unit/test_lang.py` | Per-turn language. |
| `tests/unit/test_live_demo.py` | Demo app and its browser tests (headless). |
| `tests/unit/test_manifest.py` | Manifest reading and validation. |
| `tests/unit/test_mytest_helpers.py` | Voice tool helpers. |
| `tests/unit/test_numbers.py` | Number words and values. |
| `tests/unit/test_placefix.py` | Place-name correction. |
| `tests/unit/test_prep_timing.py` | Timing of the audio preparation. |
| `tests/unit/test_realcalls.py` | Real-call storage, flags, hold-out, consent, BitLocker refusal. |
| `tests/unit/test_scoring.py` | Scoring functions. |
| `tests/unit/test_script_help_safety.py` | Every script answers `--help` without doing work (static and run). |
| `tests/unit/test_service.py` | STT session: endpointer, candidate / cancel / end of turn, finals, file API, resume. |
| `tests/unit/test_slots.py` | Amount, period, loan type and the other slots. |
| `tests/unit/test_split_guard.py` | Leakage guard and locks. |
| `tests/unit/test_spoken.py` | Formal → spoken table. |
| `tests/unit/test_suppression.py` | Number hashing, fail-closed checks, the writer, the gateway's hooks. |
| `tests/unit/test_transcripts.py` | Transcript parsing. |
| `tests/unit/test_turn_loss.py` | No caller turn is lost in long or noisy streams. |
| `tests/unit/test_unitfix.py` | Amount-unit safety net. |
| `tests/unit/test_vad.py` | Offline VAD. |

How to run them, and the other kinds of test: [TESTING.md](TESTING.md).

## Other files

| File | What |
|---|---|
| `pyproject.toml` | package name and the pytest settings (`pythonpath = src`) |
| `requirements/base.txt`, `constraints.txt` | top-level pins of the main environment |
| `requirements/lock-win-gpu.txt` | the resolved Windows GPU environment |
| `requirements/lock-labelstudio.txt` | the archived Label Studio environment |
| `docker/Dockerfile`, `docker/wslconfig.example` | later Linux GPU server; not used now |
| `.gitignore`, `.gitattributes`, `.dockerignore` | what never goes into git (audio, data, models, secrets), line endings |

## Where to change X

| To change | Where | Then |
|---|---|---|
| End-of-turn timing (450 ms) or the candidate (100 ms) | `configs/service.yaml` `eot_fallback_ms`, `candidate_silence_ms` (`decode_budget_ms` = how early the speculative decode starts) | `tests/unit/test_service.py`; the benchmark (`bench.py run`), [TURN_LATENCY.md](TURN_LATENCY.md) |
| Speech start / end rules, the 8 s cap | `configs/service.yaml` `endpointer:` (`min_rise_db`, `start_frames`, `end_vad`, `long_pause_s`, `max_utterance`) | `test_service.py`, `test_turn_loss.py`, benchmark |
| The loudness gate | `configs/service.yaml` `frontend.loudness_gate_db`, `loudness_gate_mode` | benchmark front-end parts ([NOISE_FRONTEND.md](NOISE_FRONTEND.md)) |
| Turn on the barge-in gate | `configs/service.yaml` `frontend.barge_gate: true` (and `aec_when_measured`) | a real phone line first ([ECHO_OPTIONS.md](ECHO_OPTIONS.md)) |
| A word the slots should know (amount unit, loan type, place) | **not by hand for a single mistake.** Add the case to `tests/regression/real_mistakes.yaml`; extend the data or the grammar in `numbers.py` / `periods.py` / `slots.py`; places in `configs/place_names.yaml` | `test_slots.py`, `test_numbers.py`, `run_regression.py` |
| The product vocabulary | the spec in [LOAN_QUESTIONNAIRES.md](LOAN_QUESTIONNAIRES.md), then `scripts/data/build_product_vocab.py` (never edit `configs/product_vocab.yaml`) | `test_backtranslit*.py` |
| A Kannada word turned into English by mistake | regression case + rebuild the lexicon (`scripts/data/build_kannada_lexicon.py`); `configs/kannada_lexicon.yaml` only for a reviewed guard word | `test_backtranslit_natural.py` |
| An acknowledgement clip | the clip folder (`configs/gateway.yaml` `ack_clips`): add the WAV and its line in `clips.yaml` (8 kHz mono, 0.2–0.4 s, `hon` if it says sir / madam) | the gateway refuses a bad folder at start; `test_gateway_acks.py` |
| When a clip may play (150 ms wait) | `configs/gateway.yaml` `ack_wait_ms`; which sentences never get one: `NO_CLIP_BEFORE` in `call.py` | `test_gateway_acks.py`, `test_gateway_compliance.py` |
| Silence after a refusal / deletion confirmation (6 s) | `configs/gateway.yaml` `refusal_silence_s` | `test_gateway_turns.py` |
| The brain version | a new tag in Runamarga-LLM, then check out the pinned worktree (owner's word, no call running); `configs/gateway.yaml` `brain_src` stays | `test_gateway_compliance.py` (real-brain tests), a 10-clip acceptance run |
| A new provider dialect | `OUT_DIALECT` and `media_stream` in `gw/server.py` | `test_gateway.py`, `test_integration_guide.py`, [INTEGRATION_GUIDE.md](INTEGRATION_GUIDE.md) |
| The TTS | an object with `langs` and `speak()` / `synthesize()` (`gw/speech.py`), passed where `MockTTS()` is made in `gw/server.py` | `test_gateway_acks.py` (streaming-TTS tests) |
| The suppression rules | `gw/suppression.py` (`normalise`, `check`); the table: a new migration | `test_suppression.py`, `test_suppression_db.py` |
| The model | `configs/service.yaml` `model:`; a new model only through `scripts/train/train_and_gate.py` and the gate | `eval_gate.py`, benchmark |
| A database table | a new `db/migrations/NNNN_name.sql` | `tests/integration/` |
| A locked test set | never: build a new one and lock it (`lock_test_set.py`) | `test_split_guard.py` |
