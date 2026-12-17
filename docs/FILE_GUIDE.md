# File guide

Every live file of the project: what it does, what it uses, who uses it. Part 1 explains the core files simply (hand-written); Part 2 is generated from the files themselves by `scripts/tools/file_guide.py` (re-run it after changes). End-to-end flow: [CODE_WALKTHROUGH.md](CODE_WALKTHROUGH.md). Map: [PROJECT_OVERVIEW.md](PROJECT_OVERVIEW.md).

<!-- MANUAL START -->

# Part 1: the core files, explained simply

## STT (speech to text): `src/kanglish_stt/`

**`service/app.py`: the STT server.** A FastAPI app with a WebSocket `/v1/stream`. `create_app()` loads the model
once and warms it up (decoder, slot extractors, Silero). `stream()` handles one call: it reads binary frames (PCM16,
8 or 16 kHz; with `ref=1`, stereo mic + agent playback), turns them into floats (`pipeline.pcm16_to_float`), gives them
to a `StreamSession` and sends back every event as JSON. It also does reconnect / resume (`resume_token`), the
`agent_speaking` control message and the optional debug recording (`debug_record.DebugRecorder`).
*In:* audio frames. *Out:* events (`speech_start`, `partial`, `final_candidate`, `candidate_cancelled`,
`end_of_turn`, `final`, `turn_discarded`). Contract: [STT_API.md](STT_API.md).

**`service/pipeline.py`: one call's brain on the STT side.** `ServiceConfig.load()` reads `configs/service.yaml`.
`StreamSession.feed(samples)` runs every 10 ms frame through: echo cancellation (if on) → endpointer → turn logic
(`_turn_step`: speculative decode at a pause, `final_candidate`, `candidate_cancelled`) → `_end_of_turn` / `_final`
(loudness gate check, decode, clean-up, level, language, slots) → events. `Postprocessor` is the text clean-up
(place names → amount units → back-transliteration). `_too_short` closes a turn that was only a click.

**`service/endpointer.py`: where speech starts and stops.** `Endpointer.feed()` cuts audio into 25 ms frames every
10 ms and `_step()` decides speech / silence: speech STARTS by energy (a frame 10 dB over the adaptive noise floor);
the END is confirmed by Silero VAD (`end_vad`, with guards so a channel Silero cannot hear never loses words) and by a
speaker-relative long-pause rule. `_close()` returns a `Segment` (the turn's audio); `_cut()` cuts at 8 s.

**`service/frontend.py`: optional layers around the endpointer.** `CallerProfile` = the adaptive loudness gate (the
caller's level = median of recent turns; a turn far quieter is background). `StreamAEC` = echo cancellation (WebRTC
AEC3, in `scripts/run/aec_worker.py` (`.venv-ns`, the AEC venv) via `AECWorker`). `EchoGate` = the "agent is speaking" fallback.

**`service/recognizers.py` + `models/sravaani1_nemo.py`: the model.** `load_recognizer("sv1_D")` gives a
`NemoRecognizer`; its `transcribe(audio16k)` calls `SraVaani1Nemo.transcribe_detailed()` (NeMo TDT, fp32, CUDA-graph
greedy decoder) and returns the text and per-word confidence. `load_recognizer("sravaani1")` gives the untouched SraVaani-1.0
(NeMo copy), the gate / bench reference.

**`numbers.py` + `slots.py`: numbers and slot values.** `numbers.normalise_numbers()` turns number words (Kannada and
English) into digits; `split_run()` keeps "fifty thousand sixty thousand" as two numbers. `slots.amount()` /
`amount_info()` read an amount ("ಐವತ್ತು ಅಲ್ಲ ಅರವತ್ತು ಸಾವಿರ" → 60000; two amounts back to back → ambiguous);
`SLOTS` = amount, loan type, purpose, yes/no, want, place, phone.

**`backtranslit.py`, `placefix.py`, `unitfix.py`: text clean-up.** English words the model wrote in Kannada
script go back to Latin (`BackTransliterator.convert`, with a data-driven Kannada lexicon so real Kannada is kept);
place names get their canonical spelling (`placefix.correct`); "two crows" after a number becomes "two crores"
(`unitfix.fix_units`).

**`lang.py`: the language of a turn.** `turn_language(text)` → `kn` / `en` / `kn-en` / `other` + confidence +
`other_script` (e.g. Devanagari), from the scripts of the letters.

**`realcalls.py`: real-call storage and review flags.** `CallRecorder` stores a consented call (files or
PostgreSQL); `flag_turns()` marks turns for review (low confidence, negation near an amount, ambiguous amount…).

**`demo/app.py` + `demo/static/`: the live demo page.** The same service plus a page: `client.js` (no DOM: audio
framing, the session state built from the events) and `app.js` (drawing). Dropped turns stay visible, greyed.

**`bench/`: the benchmark.** `suite.FullRun` builds every condition (clean, noise, codecs, pitch, gain, turn end,
no-speech, streams) from the locked noisy set; `runner.stream_clip()` streams one clip through a `StreamSession`;
`metrics.score()` scores it; `store` writes append-only rows to PostgreSQL; `dashboard` shows them.

**`db.py`: the database.** `connect()` (settings from `configs/database.yaml` + `.env`), `migrate()` (numbered SQL files
in `db/migrations/`).

## Brain

The brain (dialog manager, policy, extraction, LLM) lives in its own repo, Runamarga-LLM (since 2026-11-21).
The gateway imports it from `configs/gateway.yaml` `brain_src` (env `RUNAMARGA_BRAIN_SRC`), else uses the echo brain.

<!-- MANUAL END -->

# Part 2: every file (generated)

## STT package: service (live pipeline)

### `src/kanglish_stt/service/app.py`
Kanglish streaming STT service (FastAPI). Model = configs/service.yaml `model` (STT v1: sv1_D).
- **Uses:** `kanglish_stt.audio`, `kanglish_stt.realcalls`, `kanglish_stt.service.debug_record`, `kanglish_stt.service.pipeline`, `kanglish_stt.service.recognizers`, `kanglish_stt.service.vad_models`, `kanglish_stt.slots`, `configs/real_calls.yaml`, `configs/service.yaml`
- **Used by (code):** `scripts/run/serve_stt.py`, `src/kanglish_stt/bench/dashboard.py`, `src/kanglish_stt/bench/suite.py`, `src/kanglish_stt/demo/app.py`, `tests/unit/test_echo_api.py`, `tests/unit/test_realcalls.py`, `tests/unit/test_service.py`, `tests/unit/test_turn_loss.py`
- **Mentioned in (docs):** `docs/ARCHITECTURE.md`, `docs/CODEBASE_GUIDE.md`, `docs/CODE_WALKTHROUGH.md`, `docs/FILE_GUIDE.md`, `docs/LIVE_DEMO.md`, `docs/NOISE_FRONTEND.md`, `docs/PROJECT_OVERVIEW.md`, `docs/STT_API.md`
- **Main functions / classes:**<br>`decode` (def)<br>`create_app` (def): config_loader: re-read the settings for every new stream (turn end, partials, endpointer, post-processing);

### `src/kanglish_stt/service/debug_record.py`
Debug recording of live sessions (opt-in: scripts/run/live_demo.py --record-debug). Local only, git-ignored (data/).
- **Uses:** `configs/service.yaml`
- **Used by (code):** `src/kanglish_stt/service/app.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/CODE_WALKTHROUGH.md`, `docs/FILE_GUIDE.md`, `docs/PROJECT_OVERVIEW.md`
- **Main functions / classes:**<br>`DebugRecorder` (class)<br>&nbsp;&nbsp;`DebugRecorder.add_audio`<br>&nbsp;&nbsp;`DebugRecorder.add_event`<br>&nbsp;&nbsp;`DebugRecorder.close`

### `src/kanglish_stt/service/endpointer.py`
Streaming energy endpointer: decides, frame by frame, where utterances start and end in live audio.
- **Uses:** `kanglish_stt.service.vad_models`
- **Used by (code):** `scripts/bench/endpointer_sweep.py`, `scripts/bench/turn_study.py`, `src/kanglish_stt/service/pipeline.py`, `tests/unit/test_service.py`, `tests/unit/test_turn_loss.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/CODE_WALKTHROUGH.md`, `docs/FILE_GUIDE.md`, `docs/PROJECT_OVERVIEW.md`
- **Main functions / classes:**<br>`EndpointerConfig` (class)<br>`Segment` (class)<br>`Endpointer` (class)<br>&nbsp;&nbsp;`Endpointer.active_audio`: The utterance so far (for partial results), empty when idle.<br>&nbsp;&nbsp;`Endpointer.feed`: ref: the agent's playback on the same clock (frontend echo gate), or None.<br>&nbsp;&nbsp;`Endpointer.flush`: End of stream: close an open utterance.

### `src/kanglish_stt/service/frontend.py`
Noise front end of the STT pipeline: optional layers in front of / around the endpointer, each behind a switch in configs/service.yaml `frontend:` (all OFF by default). Benchmarked one at a time (docs/NOISE_FRONTEND.md).
- **Uses:** `configs/service.yaml`
- **Used by (code):** `configs/service.yaml`, `scripts/bench/echo_options.py`, `scripts/run/replay_session.py`, `src/kanglish_stt/service/pipeline.py`, `tests/unit/test_barge_gate.py`, `tests/unit/test_echo_api.py`, `tests/unit/test_turn_loss.py`
- **Mentioned in (docs):** `docs/ARCHITECTURE.md`, `docs/CODEBASE_GUIDE.md`, `docs/CODE_WALKTHROUGH.md`, `docs/ECHO_OPTIONS.md`, `docs/FILE_GUIDE.md`, `docs/NOISE_FRONTEND.md`, `docs/PROJECT_OVERVIEW.md`, `docs/STT_API.md`
- **Main functions / classes:**<br>`FrontendConfig` (class)<br>`active_level_db` (def): Speech level: mean power (dB) of the 20 ms frames within 30 dB of the loudest one.<br>`AECWorker` (class): Client of scripts/run/aec_worker.py. process(method, x8k, ref) -> (y8k, {cpu_ms_per_20ms, algo_delay_ms}).<br>&nbsp;&nbsp;`AECWorker.get`<br>&nbsp;&nbsp;`AECWorker.process`<br>`CallerProfile` (class)<br>&nbsp;&nbsp;`CallerProfile.enrol`<br>&nbsp;&nbsp;`CallerProfile.accepted`: A turn of the caller was accepted: the adaptive gate follows the caller's level (live level swings:<br>&nbsp;&nbsp;`CallerProfile.enrolled`<br>&nbsp;&nbsp;`CallerProfile.check`: (reason to drop the turn or None, measurements). confidence: the model's mean word confidence for this<br>`StreamAEC` (class): The live service's echo canceller: WebRTC AEC3 at 8 kHz in the .venv-ns worker, one state per session.<br>&nbsp;&nbsp;`StreamAEC.process`<br>&nbsp;&nbsp;`StreamAEC.close`<br>`EchoGate` (class): While the agent plays (reference above -50 dBFS), a mic frame counts as speech only when it is echo_margin_db<br>… +10 more

### `src/kanglish_stt/service/pipeline.py`
Service configuration, post-processing and the per-call stream session.
- **Uses:** `kanglish_stt.audio`, `kanglish_stt.backtranslit`, `kanglish_stt.lang`, `kanglish_stt.placefix`, `kanglish_stt.realcalls`, `kanglish_stt.service.endpointer`, `kanglish_stt.service.frontend`, `kanglish_stt.slots`, `kanglish_stt.unitfix`, `configs/service.yaml`
- **Used by (code):** `scripts/bench/echo_options.py`, `scripts/bench/endpointer_sweep.py`, `scripts/bench/eval_gate.py`, `scripts/bench/turn_study.py`, `scripts/run/live_demo.py`, `scripts/run/replay_session.py`, `scripts/run/serve_stt.py`, `src/kanglish_stt/bench/dashboard.py` (+12 more)
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/CODE_WALKTHROUGH.md`, `docs/FILE_GUIDE.md`, `docs/PROJECT_OVERVIEW.md`, `docs/STT_API.md`, `docs/TURN_LATENCY.md`
- **Main functions / classes:**<br>`ServiceConfig` (class)<br>&nbsp;&nbsp;`ServiceConfig.load`<br>&nbsp;&nbsp;`ServiceConfig.public`<br>`Postprocessor` (class)<br>`StreamSession` (class): One call: feed raw PCM (any sample rate); get events. Model calls go through `run` (serialised by the app).<br>&nbsp;&nbsp;`StreamSession.enrol`: Set the caller's level from known caller audio (the benchmark: another turn of the same speaker).<br>&nbsp;&nbsp;`StreamSession.set_agent_speaking`: The orchestrator's "agent is playing" flag: the echo gate's fallback when no playback reference is sent.<br>&nbsp;&nbsp;`StreamSession.feed`: ref: the agent's playback, same clock and rate (frontend echo canceller / gate); None = agent silent.<br>&nbsp;&nbsp;`StreamSession.close`<br>&nbsp;&nbsp;`StreamSession.release`: Free per-session state outside this process (the echo canceller in the AEC worker, .venv-ns).<br>`pcm16_to_float` (def)

### `src/kanglish_stt/service/recognizers.py`
Speech recognisers the service can run, chosen by name in configs/service.yaml (STT v1: sv1_D).
- **Uses:** `kanglish_stt.models.sravaani1_nemo`, `configs/service.yaml`
- **Used by (code):** `scripts/bench/eval_gate.py`, `scripts/bench/turn_study.py`, `scripts/run/replay_session.py`, `src/kanglish_stt/bench/engines.py`, `src/kanglish_stt/service/app.py`, `tests/unit/test_barge_gate.py`, `tests/unit/test_echo_api.py`, `tests/unit/test_live_demo.py` (+2 more)
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/CODE_WALKTHROUGH.md`, `docs/FILE_GUIDE.md`, `docs/PROJECT_OVERVIEW.md`
- **Main functions / classes:**<br>`Recognizer` (class)<br>&nbsp;&nbsp;`Recognizer.transcribe`<br>`FakeRecognizer` (class): Text = "kannada <n> words" style placeholder from duration; confidence 0.9. For tests and dry runs.<br>&nbsp;&nbsp;`FakeRecognizer.transcribe`<br>`NemoRecognizer` (class)<br>&nbsp;&nbsp;`NemoRecognizer.transcribe`<br>`load_recognizer` (def)

### `src/kanglish_stt/service/turn.py`
Fast end of turn: audio cues and the data-driven turn detector (scripts/bench/turn_study.py, scripts/bench/turn_analyse.py).
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/TURN_LATENCY.md`
- **Main functions / classes:**<br>`norm` (def)<br>`ending` (def)<br>`f0_track` (def): Autocorrelation pitch per frame (Hz, 0 = unvoiced), 70-400 Hz.<br>`cues` (def): (energy fall dB: last 200 ms vs the utterance's median speech level, pitch fall in semitones: last 300 ms vs

### `src/kanglish_stt/service/vad_models.py`
Third-party voice models run with ONNX Runtime on the CPU (no internet at run time; files in models/third_party/, git-ignored, each with its licence):
- **Used by (code):** `scripts/run/fake_call.py`, `src/kanglish_stt/service/app.py`, `src/kanglish_stt/service/endpointer.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`
- **Main functions / classes:**<br>`SileroVAD` (class)<br>&nbsp;&nbsp;`SileroVAD.available`<br>&nbsp;&nbsp;`SileroVAD.reset`<br>&nbsp;&nbsp;`SileroVAD.feed`: Speech probabilities of every complete 32 ms chunk in x (plus what was left over before).

## STT package: text, slots, scoring, data

### `src/kanglish_stt/audio.py`
Audio loading and resampling.
- **Used by (code):** `scripts/bench/endpointer_sweep.py`, `scripts/bench/eval_gate.py`, `scripts/bench/latency_bench.py`, `scripts/bench/live_latency_check.py`, `scripts/bench/turn_study.py`, `scripts/bench/vaani_en_check.py`, `scripts/data/audit_batch.py`, `scripts/data/audit_q4.py` (+16 more)
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/CODE_WALKTHROUGH.md`, `docs/FILE_GUIDE.md`
- **Main functions / classes:**<br>`warm_up` (def): Import PyAV and run the resampler once. The first import loads ffmpeg's DLLs (~1-8 s on Windows); a server<br>`read_audio` (def): Read a file as float32 (frames, channels). WAV etc. via soundfile, .m4a via PyAV.<br>`load_mono` (def): Read any supported file as mono float32 in [-1, 1]. Returns (samples, sample_rate).<br>`resample` (def)<br>`to_clean16k` (def)<br>`to_tel8k_16k` (def): Simulate telephone bandwidth: down to 8 kHz, then up to 16 kHz for the model.<br>`save_wav16` (def): Write 16-bit PCM WAV, clipping to [-1, 1] first.

### `src/kanglish_stt/autolabel.py`
Label sources for training clips (maximum-automation plan, 2026-11-03; questionnaire mapping retired).
- **Uses:** `kanglish_stt.translit`
- **Used by (code):** `scripts/data/build_labels.py`, `tests/unit/test_autolabel.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`
- **Main functions / classes:**<br>`decide` (def): primary/secondary: cleaned drafts {"status", "text"} from the two models (None if that model hasn't run).

### `src/kanglish_stt/backtranslit.py`
Back-transliteration: English words written in Kannada script -> Latin (for SraVaani-1.0 / IndicConformer output).
- **Uses:** `kanglish_stt.cleanup`, `kanglish_stt.translit`, `configs/backtranslit.yaml`, `configs/domain_terms.yaml`, `configs/kannada_lexicon.yaml`, `configs/product_vocab.yaml`, `configs/spoken_forms.yaml`
- **Used by (code):** `configs/backtranslit.yaml`, `configs/domain_terms.yaml`, `configs/kannada_lexicon.yaml`, `scripts/bench/eval_gate.py`, `scripts/bench/report_by_sentence_type.py`, `scripts/bench/score_seen_unseen.py`, `scripts/data/build_kannada_lexicon.py`, `scripts/data/build_product_vocab.py` (+9 more)
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`
- **Main functions / classes:**<br>`en_key` (def)<br>`kn_key` (def)<br>`BackTransliterator` (class)<br>&nbsp;&nbsp;`BackTransliterator.use_auto_lexicon`: Data-driven protection (2026-11-13) instead of the hand-written lists: a Kannada-script word is never<br>&nbsp;&nbsp;`BackTransliterator.from_config`: Tuned settings (configs/backtranslit.yaml) + the learned back-conversion list.<br>&nbsp;&nbsp;`BackTransliterator.match`: Best English match for a pure-Kannada word with its evidence, or None:<br>&nbsp;&nbsp;`BackTransliterator.lookup`: English word for a pure-Kannada word, or None. A phonetic match must pass min_sim / margin; with the<br>&nbsp;&nbsp;`BackTransliterator.convert`: (text with Kannada-script English words in Latin, number of words converted).<br>&nbsp;&nbsp;`BackTransliterator.is_kannada`: Protected. Auto lexicon: a clipped colloquial form (final ್) also counts when its full form is in the

### `src/kanglish_stt/benchmarks.py`
Public Kannada benchmarks for the evaluation gate, scored the way the SraVaani-1.0 paper describes (arXiv 2608.08235: "lowercasing, punctuation removal ... standard jiwer convention"): NFC, zero-width characters removed, lower case, every Unicode punctuation/symbol character -> space, whitespace collapsed; corpus WER = word edits / reference words.
- **Used by (code):** `scripts/bench/eval_gate.py`, `scripts/bench/vaani_en_check.py`, `scripts/data/audit_q4.py`, `tests/unit/test_eval_gate.py`, `tests/unit/test_slots.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`
- **Main functions / classes:**<br>`normalise_official` (def)<br>`word_edits` (def)<br>`wer` (def)<br>`fleurs_kn` (def)<br>`kathbath_speaker` (def)<br>`kathbath_kn` (def): split: test_known | test_unknown. Audio and transcripts extracted (Kannada only) by scripts/bench/eval_gate.py<br>`indictts_vistaar` (def): AI4Bharat Vistaar's IndicTTS Kannada test split (100 clips; the published IndicTTS benchmark).<br>`indictts_subset` (def): Seeded ~1 h subset of SPRINGLab/IndicTTS_Kannada (scripts/bench/eval_gate.py --prepare-benchmarks). NOT the official<br>`vaani_refs` (def): (official reference, Latin-English reference or None). Noise tags <...> and markers [...] removed. Vaani writes<br>`vaani` (def): Vaani-transcription-part test split for Kannada or English (ARTPARK / IISc, CC BY 4.0). Audio is written to

### `src/kanglish_stt/cleanup.py`
Automatic script clean-up of model drafts (maximum-automation plan, 2026-11-03).
- **Uses:** `configs/domain_terms.yaml`
- **Used by (code):** `configs/domain_terms.yaml`, `scripts/bench/report_by_sentence_type.py`, `scripts/data/build_kannada_lexicon.py`, `scripts/data/cleanup_drafts.py`, `scripts/data/recover_labels.py`, `scripts/run/mytest_server.py`, `src/kanglish_stt/backtranslit.py`, `src/kanglish_stt/bench/metrics.py` (+4 more)
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`
- **Main functions / classes:**<br>`script_of` (def): kannada | latin | digit | other (a letter/mark of another script) | neutral (space, punctuation, ZWJ/ZWNJ).<br>`other_script_name` (def)<br>`word_ok` (def): One script, or English stem + Kannada suffix starting with a full letter (STYLE_GUIDE §5).<br>`loanword_maps` (def): (kannada spelling -> English, lowercase Latin -> canonical casing) from domain_terms.yaml.<br>`Cleaned` (class)<br>`inspect_words` (def): Word-by-word view for display (the local test tool), never for labels: every word that can be converted is<br>`clean` (def): extra_map: additional Kannada-script -> English words (e.g. the learned back-conversion list for IndicConformer).

### `src/kanglish_stt/db.py`
Project database (PostgreSQL): connection from configs/database.yaml + .env, numbered SQL migrations.
- **Uses:** `configs/database.yaml`
- **Used by (code):** `configs/database.yaml`, `configs/real_calls.yaml`, `scripts/ops/db.py`, `scripts/ops/pg_setup.py`, `scripts/real_calls_task.cmd`, `tests/integration/test_suppression_db.py`, `tests/unit/test_suppression.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/DATABASE.md`, `docs/FILE_GUIDE.md`, `docs/PROJECT_OVERVIEW.md`, `docs/REAL_CALL_TEST.md`, `docs/RUNBOOK.md`, `docs/TESTING.md`
- **Main functions / classes:**<br>`settings` (def)<br>`connect` (def)<br>`migrations` (def)<br>`migrate` (def): Applies the pending migrations (only: just that one); returns their versions.

### `src/kanglish_stt/labelstudio.py`
Local Label Studio client and the rules for drafts, progress and the Phase 6 gate.
- **Uses:** `configs/test_locks.json`
- **Used by (code):** `tests/unit/test_labelstudio_rules.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`
- **Main functions / classes:**<br>`DraftNotAllowed` (class)<br>`token` (def)<br>`api` (def)<br>`projects_by_title` (def)<br>`all_tasks` (def)<br>`task_data` (def): Label Studio task data for one manifest entry. Every task starts as 'scratch' with no draft.<br>`check_drafts_allowed` (def): Raise DraftNotAllowed for the test project, or for any clip that belongs to a locked test set.<br>`locked_test_ids` (def): Clip ids of every locked test set (from configs/test_locks.json + its split manifests).<br>`progress` (def): Counts and hours for one project, from Label Studio task dicts. No transcript text is read.<br>`reference_gate_problems` (def): Why the test project isn't ready as Phase 6 references (empty list = ready).

### `src/kanglish_stt/lang.py`
Per-turn language of a transcript, from the scripts of its letters (kanglish_stt.cleanup.script_of; no word lists).
- **Uses:** `kanglish_stt.cleanup`
- **Used by (code):** `src/kanglish_stt/service/pipeline.py`, `tests/unit/test_gateway_compliance.py`, `tests/unit/test_lang.py`
- **Mentioned in (docs):** `docs/ARCHITECTURE.md`, `docs/CODEBASE_GUIDE.md`, `docs/CODE_WALKTHROUGH.md`, `docs/FILE_GUIDE.md`, `docs/STT_API.md`
- **Main functions / classes:**<br>`turn_language` (def)

### `src/kanglish_stt/manifest.py`
NeMo JSONL manifest reading and validation.
- **Used by (code):** `scripts/bench/check_text_overlap.py`, `scripts/bench/eval_gate.py`, `scripts/bench/report_by_sentence_type.py`, `scripts/bench/score_seen_unseen.py`, `scripts/bench/turn_analyse.py`, `scripts/data/audit_batch.py`, `scripts/data/audit_q4.py`, `scripts/data/build_kannada_lexicon.py` (+23 more)
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`
- **Main functions / classes:**<br>`parse_filename` (def): Return {conversation, turn, side, variant, copy, recorded_at, extra} or None if no match.<br>`validate_entry` (def): Return a list of problems with one manifest entry (empty list = valid).<br>`read_manifest` (def)<br>`write_manifest` (def)

### `src/kanglish_stt/numbers.py`
Number words <-> values for Kanglish (Kannada + Indian English), used three ways:
- **Used by (code):** `scripts/data/build_sv1_D_data.py`, `scripts/data/label_q4.py`, `scripts/data/match_transcripts.py`, `scripts/data/recover_labels.py`, `src/kanglish_stt/periods.py`, `src/kanglish_stt/realcalls.py`, `src/kanglish_stt/scoring.py`, `src/kanglish_stt/slots.py` (+2 more)
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`
- **Main functions / classes:**<br>`word_value` (def): (value, kind) for one number word; kind 'small' (< 1000 incl. hundreds) or 'mult'; None if not a number word.<br>`parse_run` (def): Value of a run of number words (Indian system). Digit-by-digit runs of >= 4 single digits -> digit string.<br>`split_run` (def): Where a run of number words holds MORE THAN ONE number: the start index of each number after the first.<br>`number_runs` (def): [(start_word, end_word_exclusive, value)] for maximal runs of number words in text; a run holding two numbers<br>`digit_expressions` (def): [(char_start, char_end, value)] for digit expressions in script text: '45 lakh', '₹2,00,000', '780', phone numbers.<br>`recover_digits` (def): Replace each digit expression in the script line by the draft's spoken number words of the SAME value.<br>`normalise_numbers` (def): Number words and digit expressions -> plain digits (₹ and thousands commas removed), for scoring/matching.

### `src/kanglish_stt/periods.py`
The period an amount is said for (owner 2026-11-21): "per month" vs "per year", as a small closed grammar, generated like the amount-unit vocabulary (kanglish_stt.numbers) instead of a cue list.
- **Uses:** `kanglish_stt.numbers`
- **Used by (code):** `src/kanglish_stt/slots.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`forms` (def): {word: (period, role)}; role: dative (a period by itself) / plain (needs context) / ablative (a duration).<br>`fold` (def): Dotted abbreviations of the grammar ("p.a.", "p.m") -> their plain form ("pa", "pm"), before a text is split<br>`period_of` (def): "month" / "year" when the words say the amount is per month / per year (or for last / this month / year);

### `src/kanglish_stt/placefix.py`
Post-correction of place names (configs/place_names.yaml): "hasur road" -> "Hosur road".
- **Uses:** `kanglish_stt.backtranslit`, `configs/place_names.yaml`
- **Used by (code):** `configs/place_names.yaml`, `scripts/bench/report_by_sentence_type.py`, `scripts/run/mytest_server.py`, `src/kanglish_stt/service/pipeline.py`, `src/kanglish_stt/slots.py`, `tests/unit/test_placefix.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`
- **Main functions / classes:**<br>`places` (def): phonetic key of the place written as one word -> canonical spelling.<br>`correct` (def): (text with place names fixed, [(was, now)]).

### `src/kanglish_stt/realcalls.py`
Real-call test: per-call storage (consent only), review flags, locked hold-out, retention. docs/REAL_CALL_TEST.md, docs/DATABASE.md.
- **Uses:** `kanglish_stt`, `kanglish_stt.numbers`, `kanglish_stt.slots`, `configs/database.yaml`, `configs/real_calls.yaml`
- **Used by (code):** `scripts/ops/backup_real_calls.py`, `scripts/ops/db.py`, `src/kanglish_stt/bench/runner.py`, `src/kanglish_stt/bench/suite.py`, `src/kanglish_stt/demo/app.py`, `src/kanglish_stt/service/app.py`, `src/kanglish_stt/service/pipeline.py`, `src/kanglish_stt/split_guard.py` (+3 more)
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/DATABASE.md`, `docs/FILE_GUIDE.md`, `docs/REAL_CALL_TEST.md`
- **Main functions / classes:**<br>`RealCallsConfig` (class)<br>&nbsp;&nbsp;`RealCallsConfig.load`<br>&nbsp;&nbsp;`RealCallsConfig.dir`<br>`bitlocker_on` (def): True when the drive holding `path` is BitLocker-protected (Windows shell property, no admin rights needed:<br>`valid_call_id` (def)<br>`customer_key` (def): Salted hash: the raw customer reference is never stored.<br>`split_for` (def): Deterministic: the same customer is always hold-out or always pool.<br>`load_holdout` (def)<br>`flag_turns` (def): Adds `flags` (list of reasons) to every turn, in call order. Reasons:<br>`FileStore` (class)<br>&nbsp;&nbsp;`FileStore.load`<br>&nbsp;&nbsp;`FileStore.save`<br>&nbsp;&nbsp;`FileStore.calls`<br>&nbsp;&nbsp;`FileStore.set_review`<br>… +19 more

### `src/kanglish_stt/regression.py`
Regression list of real mistakes (tests/regression/real_mistakes.yaml): load the cases and check a model's text.
- **Uses:** `kanglish_stt.audio`
- **Used by (code):** `scripts/bench/eval_gate.py`, `scripts/bench/run_regression.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/PROJECT_OVERVIEW.md`, `docs/TESTING.md`
- **Main functions / classes:**<br>`load_cases` (def)<br>`has` (def)<br>`check` (def)<br>`run` (def): transcribe(audio_samples, sample_rate) -> final text (the service pipeline). Telephone cases are fed at 8 kHz.

### `src/kanglish_stt/scoring.py`
Scoring against the locked script references (test_v2_script). Headline metrics (decision 2026-11-03):
- **Uses:** `kanglish_stt.cleanup`, `kanglish_stt.numbers`, `kanglish_stt.spoken`, `kanglish_stt.translit`, `configs/domain_terms.yaml`
- **Used by (code):** `scripts/bench/check_text_overlap.py`, `scripts/bench/eval_gate.py`, `scripts/bench/report_by_sentence_type.py`, `scripts/bench/score_seen_unseen.py`, `scripts/data/build_kannada_lexicon.py`, `scripts/run/mytest_server.py`, `scripts/tools/scan_history.py`, `src/kanglish_stt/bench/metrics.py` (+3 more)
- **Mentioned in (docs):** `docs/BENCHMARK.md`, `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`
- **Main functions / classes:**<br>`normalise` (def)<br>`edit_distance` (def)<br>`numbers_in` (def)<br>`term_forms` (def): term key -> set of normalised surface forms (canonical + variants, both scripts).<br>`terms_in` (def)<br>`english_words` (def): Latin-script words, lowercased. In a reference, only lowercase words and acronyms count as English:<br>`is_name` (def): Reference word that is a name: capitalised Latin, not an acronym, not a known brand/term (WhatsApp, Runamarga).<br>`name_variants` (def): (ref with names in the hypothesis's script where they match, ref without names, hyp without the words aligned to<br>`want_polarity` (def): 'dont' if the text says don't want / not needed (ಬೇಡ, ಬೇಡಿ, ಬೇಡ್ರಿ, ಬೇಕಿಲ್ಲ, ...), else 'want' if it says want /<br>`kannada_kept` (def): (Kannada-script reference words, how many are aligned to a Kannada-script hypothesis word, [(ref word, hyp word)]<br>`score_pair` (def)<br>`aggregate` (def)<br>`bootstrap_ci` (def): 95% interval of a corpus-level metric, resampling whole conversations (groups).

### `src/kanglish_stt/slots.py`
Slot values a loan call needs, read from a transcript (reference or model output), for slot accuracy.
- **Uses:** `kanglish_stt.backtranslit`, `kanglish_stt.numbers`, `kanglish_stt.periods`, `kanglish_stt.placefix`, `kanglish_stt.scoring`, `kanglish_stt.translit`, `configs/backtranslit.yaml`, `configs/place_names.yaml`
- **Used by (code):** `scripts/bench/eval_gate.py`, `scripts/data/audit_q4.py`, `src/kanglish_stt/bench/metrics.py`, `src/kanglish_stt/bench/runner.py`, `src/kanglish_stt/realcalls.py`, `src/kanglish_stt/service/app.py`, `src/kanglish_stt/service/pipeline.py`, `tests/unit/test_slots.py`
- **Mentioned in (docs):** `docs/ARCHITECTURE.md`, `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/NOISE_FRONTEND.md`, `docs/REAL_CALL_TEST.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`unit_forms` (def): {scale value: "en" | "kn"} for each amount scale said in `text`, by the form used: Kannada script or romanised<br>`unread_tail` (def): An amount whose lower part was not understood (owner 2026-11-21: a misheard unit is never guessed): after a<br>`amount_info` (def): {"value": the amount or None, "ambiguous": two amounts with no correction (value is None then), "unclear": a<br>`amount` (def): The amount in text (the largest, as said; "X ಅಲ್ಲ Y": Y). None when two amounts are said back to back with<br>`loan_type` (def)<br>`yes_no` (def)<br>`loan_purpose` (def): The purposes a sentence states ({"education"}, {"medical", "wedding"}, ...), or None. "<type> loan" names the<br>`places_in` (def): Places in either script (gate v2 fix, 2026-11-10): the models write ಬೆಂಗಳೂರು / ಉಡುಪಿ in Kannada script while<br>`phone` (def): Digits of a phone number, also partial: digits spoken one by one ("nine eight four ..."), written in groups<br>`slot_hits` (def): {slot: (counted, hit)} for one clip.

### `src/kanglish_stt/split_guard.py`
Locked test sets and the leakage guard that every training script must call first.
- **Uses:** `kanglish_stt.manifest`, `kanglish_stt.realcalls`, `configs/test_locks.json`
- **Used by (code):** `scripts/bench/check_text_overlap.py`, `scripts/bench/eval_gate.py`, `scripts/bench/report_by_sentence_type.py`, `scripts/bench/score_seen_unseen.py`, `scripts/bench/turn_analyse.py`, `scripts/data/audit_q4.py`, `scripts/data/build_kannada_lexicon.py`, `scripts/data/build_labels.py` (+12 more)
- **Mentioned in (docs):** `docs/BENCHMARK_LICENCES.md`, `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/FINE_TUNING.md`, `docs/REAL_CALL_TEST.md`, `docs/STT_LESSONS.md`
- **Main functions / classes:**<br>`LeakageError` (class)<br>`manifest_digest` (def)<br>`hash_list_digest` (def)<br>`audio_hash_index` (def): source_file (path under data/raw, posix; my_tests/<file> for real-speech clips) -> decoded-audio sha256, from<br>`load_locks` (def)<br>`lock_hashes` (def): Every locked / excluded audio hash (data/work/locks/*.txt) for data builds and training outside the STT trainer<br>`check_no_leakage` (def): Raise LeakageError on any problem; return a small summary dict when clean.

### `src/kanglish_stt/spoken.py`
Formal script word -> spoken (colloquial) form, learned from model drafts. Step 2b of the automation plan.
- **Uses:** `kanglish_stt.scoring`, `kanglish_stt.translit`, `configs/spoken_forms.yaml`
- **Used by (code):** `configs/spoken_forms.yaml`, `scripts/bench/report_by_sentence_type.py`, `scripts/data/recover_labels.py`, `src/kanglish_stt/scoring.py`, `tests/unit/test_spoken.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`
- **Main functions / classes:**<br>`kannada_only` (def)<br>`align` (def): Index pairs (i, j) of aligned script/draft words (substitutions only), minimum-cost alignment.<br>`build_table` (def): examples: (script_text, draft_text). Returns {script_word: spoken_form} accepted by the rules above.<br>`apply_names` (def): Names in Kannada script from IndicConformer (decision 2026-11-03: it is much better at names).<br>`apply_spoken` (def): Swap script words for their spoken form where this clip's draft has it. Returns (text, [(formal, spoken)]).

### `src/kanglish_stt/transcripts.py`
Parse the existing transcripts (Google Docs PDFs in data/raw/transcripts_raw/, read-only) into turn lines.
- **Uses:** `kanglish_stt.cleanup`
- **Used by (code):** `scripts/data/convert_matched.py`, `scripts/data/label_q4.py`, `scripts/data/make_meta_test.py`, `scripts/data/make_script_test.py`, `scripts/data/match_transcripts.py`, `scripts/data/parse_transcripts.py`, `scripts/data/recover_labels.py`, `src/kanglish_stt/autolabel.py` (+1 more)
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`
- **Main functions / classes:**<br>`repair_kannada` (def)<br>`parse_extracted` (def): Tokens (one per line) -> [{doc, conversation, turn, side, text, damaged}] in document order.<br>`to_style` (def): Convert a repaired transcript line to STYLE_GUIDE form. Returns (text, issues); any issue = not usable as a label.

### `src/kanglish_stt/translit.py`
Kannada -> rough Latin romanisation, ONLY for comparing texts across scripts (model agreement, script matching).
- **Used by (code):** `configs/backtranslit.yaml`, `configs/kannada_lexicon.yaml`, `scripts/data/label_q4.py`, `scripts/data/make_meta_test.py`, `scripts/data/match_transcripts.py`, `scripts/data/recover_labels.py`, `scripts/run/mytest_server.py`, `src/kanglish_stt/autolabel.py` (+5 more)
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`
- **Main functions / classes:**<br>`romanize` (def): Lowercase Latin approximation of mixed Kannada/Latin text.<br>`comparable` (def): Romanised, letters/digits/spaces only, single spaces: the form both sides are compared in.<br>`char_error_rate` (def): Levenshtein distance / len(ref) on characters (0 = identical).<br>`similarity` (def): Symmetric 0..1 similarity of two texts in any mix of Kannada/Latin script.

### `src/kanglish_stt/unitfix.py`
Amount-unit safety net: a clear near-miss of "crore" / "lakh" right AFTER a number becomes the unit.
- **Uses:** `kanglish_stt.numbers`
- **Used by (code):** `scripts/bench/eval_gate.py`, `scripts/bench/paired_compare.py`, `scripts/run/mytest_server.py`, `src/kanglish_stt/service/pipeline.py`, `tests/unit/test_unitfix.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`
- **Main functions / classes:**<br>`is_number` (def)<br>`fix_units` (def): (text with near-miss units after a number replaced, number of words changed).

### `src/kanglish_stt/vad.py`
Energy VAD: split a long recording into utterances, the way a call endpointer would.
- **Used by (code):** `scripts/run/mytest_server.py`, `src/kanglish_stt/service/endpointer.py`, `tests/unit/test_vad.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`
- **Main functions / classes:**<br>`frame_db` (def)<br>`split` (def): [(start_sample, end_sample)] of utterances in a 16 kHz mono signal ([] if there is no speech).

## STT package: model wrappers

### `src/kanglish_stt/models/__init__.py`
Model adapters. Each exposes name, version and transcribe_text(samples_16k) -> str.
- **Used by (code):** `scripts/bench/latency_bench.py`, `scripts/bench/vaani_en_check.py`, `scripts/data/label_q4.py`, `scripts/run/mytest_server.py`, `scripts/tools/file_guide.py`, `scripts/train/finetune_nemo.py`, `src/kanglish_stt/service/recognizers.py`, `tests/unit/test_docs.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`

### `src/kanglish_stt/models/sravaani1_nemo.py`
Load the rebuilt SraVaani-1.0 NeMo model (scripts/train/rebuild_sravaani1_nemo.py) so it computes what the export does.
- **Uses:** `kanglish_stt.audio`
- **Used by (code):** `scripts/bench/latency_bench.py`, `scripts/bench/vaani_en_check.py`, `scripts/data/label_q4.py`, `scripts/run/mytest_server.py`, `scripts/train/fetch_models.py`, `scripts/train/finetune_nemo.py`, `scripts/train/rebuild_sravaani1_nemo.py`, `src/kanglish_stt/service/recognizers.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/CODE_WALKTHROUGH.md`, `docs/FILE_GUIDE.md`, `docs/FINE_TUNING.md`
- **Main functions / classes:**<br>`UnmaskedConvSequential` (class): MaskedConvSequential without the masks: same layers, same output lengths.<br>&nbsp;&nbsp;`UnmaskedConvSequential.forward`<br>`unmask_subsampling` (def)<br>`load` (def)<br>`transcribe` (def): Greedy TDT on one 16 kHz clip (features in fp32, encoder/decoder in the model's dtype).<br>`SraVaani1Nemo` (class): The rebuilt (or fine-tuned) model for the voice test tool: same interface as SraVaani1.transcribe_detailed.<br>&nbsp;&nbsp;`SraVaani1Nemo.transcribe_detailed`<br>&nbsp;&nbsp;`SraVaani1Nemo.transcribe_paths`<br>&nbsp;&nbsp;`SraVaani1Nemo.transcribe_paths_detailed`: [(text, word confidence or None)] per file, one clip at a time.

## STT package: benchmark

### `src/kanglish_stt/bench/__init__.py`
Benchmark: storage, metrics, audio variants, runner and dashboard (docs/BENCHMARK.md).
- **Used by (code):** `scripts/bench/bench.py`, `scripts/bench/echo_options.py`, `scripts/data/build_sv1_F_data.py`, `scripts/tools/file_guide.py`, `src/kanglish_stt/bench/dashboard.py`, `src/kanglish_stt/bench/engines.py`, `src/kanglish_stt/bench/runner.py`, `src/kanglish_stt/bench/store.py` (+5 more)
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`

### `src/kanglish_stt/bench/dashboard.py`
Benchmark dashboard: a local web UI over the bench_* tables (docs/BENCHMARK.md). scripts/bench/bench.py serve.
- **Uses:** `kanglish_stt`, `kanglish_stt.audio`, `kanglish_stt.bench`, `kanglish_stt.bench.metrics`, `kanglish_stt.bench.runner`, `kanglish_stt.bench.store`, `kanglish_stt.bench.suite`, `kanglish_stt.service.app`, `kanglish_stt.service.pipeline`, `configs/bench.yaml`, `configs/service.yaml`
- **Used by (code):** `scripts/bench/bench.py`, `src/kanglish_stt/demo/app.py`, `tests/unit/test_bench.py`
- **Mentioned in (docs):** `docs/BENCHMARK.md`, `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`
- **Main functions / classes:**<br>`agg_sql` (def)<br>`rates` (def): Rates from sums. WER=(S+D+I)/N, MER=(S+D+I)/(H+S+D+I), CER on characters.<br>`where` (def)<br>`disk_usage` (def)<br>`pct` (def)<br>`SingleEngine` (class): The model the dashboard loads (on first use) for 'Benchmark one response'.<br>&nbsp;&nbsp;`SingleEngine.get`<br>&nbsp;&nbsp;`SingleEngine.loaded`<br>`decode_upload` (def)<br>`create_dashboard` (def)<br>`save_live_turn` (def): One live-demo turn -> bench: one 'live' run per demo session (X-Session header), one response per turn with the

### `src/kanglish_stt/bench/engines.py`
Models the benchmark can run, behind the service's Recognizer protocol (transcribe(audio16k) -> text, confidences), so every model goes through the same streaming pipeline (kanglish_stt.service.pipeline.StreamSession).
- **Uses:** `kanglish_stt.bench`, `kanglish_stt.service.recognizers`
- **Used by (code):** `src/kanglish_stt/bench/runner.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`
- **Main functions / classes:**<br>`Counted` (class): Wraps a recogniser: counts calls and model milliseconds since the last reset().<br>&nbsp;&nbsp;`Counted.transcribe`<br>&nbsp;&nbsp;`Counted.reset`<br>`model_file` (def)<br>`sha256_file` (def)<br>`load` (def): (recogniser, load seconds, first-decode ms without warm-up).

### `src/kanglish_stt/bench/metrics.py`
Per-response metrics. Every dashboard number is a sum over these per-response counts.
- **Uses:** `kanglish_stt.cleanup`, `kanglish_stt.scoring`, `kanglish_stt.slots`
- **Used by (code):** `src/kanglish_stt/bench/dashboard.py`
- **Mentioned in (docs):** `docs/BENCHMARK.md`, `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`
- **Main functions / classes:**<br>`align` (def): Minimum-edit alignment: [(op, ref_item, hyp_item)], op '=' hit, 'S', 'D' (hyp None), 'I' (ref None).<br>`counts` (def)<br>`word_script` (def): 'kn' when the word has any Kannada letter, 'en' when it has Latin letters, else 'other' (digits).<br>`by_script` (def)<br>`slot_outcomes` (def)<br>`score` (def): All per-response metric columns for bench_responses (reference None: only the slots found).<br>`rate` (def)

### `src/kanglish_stt/bench/resources.py`
Machine and process resources while a benchmark runs, with no extra packages (Windows): GPU memory used and utilisation (nvidia-smi), each process's dedicated GPU memory (Windows "GPU Process Memory" counters; nvidia-smi shows N/A per process on Windows), machine CPU % (GetSystemTimes), RAM (GlobalMemoryStatusEx)
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`
- **Main functions / classes:**<br>`ram_mib` (def): (used, total) MiB of the machine.<br>`rss_mib` (def)<br>`gpu` (def)<br>`gpu_proc_mib` (def): Sum of the dedicated GPU memory of these processes (Windows performance counters).<br>`hardware` (def)<br>`Sampler` (class): Background sampler: one row per `every` seconds into `sink(row)`. The phase can change while it runs.<br>&nbsp;&nbsp;`Sampler.start`<br>&nbsp;&nbsp;`Sampler.stop`

### `src/kanglish_stt/bench/runner.py`
Run audio through the service's streaming pipeline and turn the events into bench rows.
- **Uses:** `kanglish_stt.bench`, `kanglish_stt.bench.engines`, `kanglish_stt.realcalls`, `kanglish_stt.service.pipeline`, `kanglish_stt.slots`, `configs/bench.yaml`, `configs/service.yaml`
- **Used by (code):** `scripts/bench/bench.py`, `scripts/bench/echo_options.py`, `src/kanglish_stt/bench/dashboard.py`, `src/kanglish_stt/bench/suite.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`
- **Main functions / classes:**<br>`bench_config` (def)<br>`parse_overrides` (def): ["frontend.loudness_gate_db=10", "endpointer.vad=hybrid", "partial_interval=0.2"] -> {dotted key: typed value}.<br>`apply_overrides` (def): Dotted keys into the service config (one level of nesting: endpointer.*, frontend.*); unknown keys fail.<br>`Engine` (class): A loaded model + the service pipeline settings. `run` serialises model calls like the service app does.<br>&nbsp;&nbsp;`Engine.run`<br>`stream_clip` (def): Feed x (float32) through a new session. Returns finals, all events (with 't' stream seconds), timing rows.<br>`recovery` (def): Gap / outage recovery: 0 when the turn simply continued (no turn closed during the gap); otherwise the stream<br>`response_row` (def): bench_responses row: metadata + outputs + metrics.<br>`save_wav` (def)

### `src/kanglish_stt/bench/store.py`
Benchmark rows in PostgreSQL (db/migrations/0002_bench.sql). Inserts only; a run is closed by setting its status. The database refuses edits and deletes itself (append-only triggers).
- **Uses:** `kanglish_stt`, `kanglish_stt.bench`
- **Used by (code):** `scripts/bench/bench.py`, `src/kanglish_stt/bench/dashboard.py`, `src/kanglish_stt/bench/suite.py`, `tests/unit/test_bench.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/CODE_WALKTHROUGH.md`, `docs/FILE_GUIDE.md`
- **Main functions / classes:**<br>`git_state` (def)<br>`Store` (class)<br>&nbsp;&nbsp;`Store.start_run`<br>&nbsp;&nbsp;`Store.progress`<br>&nbsp;&nbsp;`Store.close_run`<br>&nbsp;&nbsp;`Store.add_response`<br>&nbsp;&nbsp;`Store.add_event`<br>&nbsp;&nbsp;`Store.add_resource`<br>&nbsp;&nbsp;`Store.add_audio`<br>&nbsp;&nbsp;`Store.close`

### `src/kanglish_stt/bench/suite.py`
The full benchmark run for one model (scripts/bench/bench.py run --model X) and the locked noisy test set.
- **Uses:** `kanglish_stt.bench`, `kanglish_stt.bench.runner`, `kanglish_stt.bench.store`, `kanglish_stt.manifest`, `kanglish_stt.realcalls`, `kanglish_stt.service.app`, `kanglish_stt.service.pipeline`, `kanglish_stt.split_guard`, `configs/bench.yaml`, `configs/service.yaml`
- **Used by (code):** `scripts/bench/bench.py`, `src/kanglish_stt/bench/dashboard.py`
- **Mentioned in (docs):** `docs/BENCHMARK.md`, `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`
- **Main functions / classes:**<br>`test_clips` (def): Unique clips (by source file) of the locked test sets, each with 'sets' = every set it is in.<br>`pitch_info` (def): {audio_filepath: median F0 Hz} for the clean clips (cached in data/bench/cache/pitch.json).<br>`seed_of` (def)<br>`build_noisy` (def): Write data/work/manifests/bench_noisy_v1/{test_clean,test_tel}.jsonl + variants.json. Refuses to overwrite.<br>`noisy_conditions` (def): [(condition, family, variant spec)] for one noisy-set clip. Seeds come from the set seed + clip + condition.<br>`load_noisy` (def)<br>`nospeech_audio` (def)<br>`regenerate` (def): Re-create the audio a response heard, from its source path + variant spec (dashboard playback).<br>`FullRun` (class)<br>&nbsp;&nbsp;`FullRun.start`<br>&nbsp;&nbsp;`FullRun.run`<br>&nbsp;&nbsp;`FullRun.record`<br>&nbsp;&nbsp;`FullRun.wanted`<br>&nbsp;&nbsp;`FullRun.part_clean`<br>… +7 more

### `src/kanglish_stt/bench/variants.py`
Audio variants for the benchmark, all deterministic from a spec (a dict stored in bench_responses.variant).
- **Uses:** `kanglish_stt.audio`, `kanglish_stt.bench`, `kanglish_stt.manifest`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`
- **Main functions / classes:**<br>`noise_source` (def): Cached 8 kHz mono copy of a noise source (data/bench/cache/noise/<name>.npy).<br>`available_noise_types` (def)<br>`noise_signal` (def)<br>`mix_snr` (def): Speech power is measured on the active part (frames within 30 dB of the loudest) so pauses don't lower it.<br>`codec_roundtrip` (def)<br>`pitch_shift` (def): method None: librosa's phase vocoder with its default 2048-sample window (256 ms at 8 kHz), the method of<br>`median_f0` (def): Median F0 (Hz) of the voiced frames, YIN on 8 kHz audio; None when nothing voiced.<br>`pitch_band` (def)<br>`make` (def): x: the clean 8 kHz clip. Returns the variant and its events (stream seconds) for bench_events.<br>`comfort_noise` (def): Phone comfort noise (DTX): band-limited noise in 20-160 ms blocks whose level steps by +-6 dB, with ~25% of<br>`line_channel` (def): End-of-turn test (2026-11-18, live phone calls on loudspeaker never ended their turns): the clip with a lead,<br>`spec_key` (def)

## STT package: live demo

### `src/kanglish_stt/demo/app.py`
Runamarga Live STT: the live demo UI on top of the STT service (docs/LIVE_DEMO.md).
- **Uses:** `kanglish_stt`, `kanglish_stt.bench.dashboard`, `kanglish_stt.realcalls`, `kanglish_stt.service.app`, `kanglish_stt.service.pipeline`, `configs/backtranslit.yaml`, `configs/service.yaml`
- **Used by (code):** `scripts/run/live_demo.py`, `tests/unit/test_live_demo.py`
- **Mentioned in (docs):** `docs/ARCHITECTURE.md`, `docs/CODEBASE_GUIDE.md`, `docs/CODE_WALKTHROUGH.md`, `docs/FILE_GUIDE.md`, `docs/LIVE_DEMO.md`, `docs/NOISE_FRONTEND.md`, `docs/PROJECT_OVERVIEW.md`, `docs/STT_API.md`
- **Main functions / classes:**<br>`save_session` (def): One demo session -> demo_sessions (transcript and settings as jsonb). Audio is not saved.<br>`create_demo_app` (def): config_path: configs/service.yaml, re-read for every stream and for /api/info (turn-end settings change live).

## Scripts: run (service, demo, voice tool, replay)

### `scripts/run/aec_worker.py`
Echo cancellation worker (WebRTC AEC3, livekit APM) for the service front end (configs/service.yaml frontend.echo: aec / aec+gate) and the benchmark. Runs in .venv-ns (the AEC venv; to be rebuilt as .venv-aec, without the old noise-suppression packages, once downloads are approved):
- **Uses:** `configs/service.yaml`
- **Used by (code):** `src/kanglish_stt/service/frontend.py`
- **Mentioned in (docs):** `docs/ARCHITECTURE.md`, `docs/CODEBASE_GUIDE.md`, `docs/CODE_WALKTHROUGH.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/NOISE_FRONTEND.md`, `docs/PROJECT_OVERVIEW.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`rs` (def)<br>`Methods` (class)<br>&nbsp;&nbsp;`Methods.aec_stream`<br>&nbsp;&nbsp;`Methods.aec`: Offline AEC3 + high-pass at 16 kHz over a whole clip (the benchmark's barge-in conditions).<br>`align` (def): Delay of y behind x (samples) by cross-correlation of the envelopes; returns (y re-aligned, delay).<br>`read_exact` (def)<br>`main` (def)

### `scripts/run/fake_call.py`
Fake phone call against the gateway: streams a test clip as 8 kHz G.711 in real time, with network jitter and packet loss, waits for the agent's reply and reports the timings (docs/GATEWAY.md).
- **Uses:** `kanglish_stt.service.vad_models`, `runamarga_gateway.clips`, `runamarga_gateway.codecs`, `runamarga_gateway.wire`
- **Used by (code):** `scripts/bench/gateway_acceptance.py`, `tests/unit/test_gateway_acks.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/GATEWAY.md`, `docs/STT_BACKLOG.md`, `docs/TESTING.md`
- **Main functions / classes:**<br>`load_clip` (def)<br>`pick_clip` (def)<br>`speech_end_frame` (def)<br>`vad_speech_end_s` (def): True end of speech: end of the last 32 ms Silero window with speech probability >= p_min, on the clean 8 kHz<br>`Phone` (class): Sends 20 ms frames on a real-time schedule; each one is delayed by U(0, jitter) (so frames can arrive out of<br>&nbsp;&nbsp;`Phone.got_audio`<br>&nbsp;&nbsp;`Phone.stream`<br>&nbsp;&nbsp;`Phone.agent_quiet_since`<br>`run_call` (def)<br>`report` (def)<br>`main` (def)

### `scripts/run/live_demo.py`
Runamarga Live STT: start the local live demo UI (one command). docs/LIVE_DEMO.md.
- **Uses:** `kanglish_stt.demo.app`, `kanglish_stt.service.pipeline`, `configs/service.yaml`
- **Used by (code):** `scripts/run/replay_session.py`, `src/kanglish_stt/demo/app.py`, `src/kanglish_stt/demo/static/tests.js`, `src/kanglish_stt/service/debug_record.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/LIVE_DEMO.md`, `docs/NOISE_FRONTEND.md`, `docs/PROJECT_OVERVIEW.md`, `docs/RUNBOOK.md`, `docs/TESTING.md`
- **Main functions / classes:**<br>`main` (def)

### `scripts/run/mytest_server.py`
Local voice test tool: record or upload audio, run STT v1 (sv1_D) and the untouched SraVaani-1.0 reference side by side, with latency, quality and reference-check tags. A test tool, not the final API.
- **Uses:** `kanglish_stt.audio`, `kanglish_stt.backtranslit`, `kanglish_stt.cleanup`, `kanglish_stt.manifest`, `kanglish_stt.models.sravaani1_nemo`, `kanglish_stt.placefix`, `kanglish_stt.scoring`, `kanglish_stt.split_guard`, `kanglish_stt.translit`, `kanglish_stt.unitfix`, `kanglish_stt.vad`, `scripts/data/audit_batch`, `scripts/tools/network_audit`, `configs/backtranslit.yaml`, `configs/place_names.yaml`, `configs/service.yaml`
- **Used by (code):** `tests/unit/test_mytest_helpers.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/PROJECT_OVERVIEW.md`, `docs/RELEASE_STT_v1.md`, `docs/RUNBOOK.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`with_conf` (def): Word confidence onto display tokens (one token per word, same order); left out if the counts differ.<br>`cleaned` (def): status/reasons = what training clean-up decides; tokens = cleaned text shown anyway (rejection only matters for<br>`back_transliterated` (def): Same shape as cleaned(): back-transliteration output, converted words marked, problem words flagged.<br>`script_mix` (def): % of letters (combining signs included) in Kannada, Latin and any other script.<br>`word_diff` (def): Word diff on the scorer's normalised words. op: same | miss (in what was said, not in the output) |<br>`score_card` (def)<br>`quality` (def)<br>`csv_rows` (def)<br>`dataset_index` (def): Every project recording (data/raw, via the audit) -> where it is used: train / dev / test / golden, or<br>`build_app` (def)<br>`main` (def)

### `scripts/run/replay_session.py`
Explain a recorded live session turn by turn, and replay it with other front-end settings.
- **Uses:** `kanglish_stt.service.frontend`, `kanglish_stt.service.pipeline`, `kanglish_stt.service.recognizers`, `configs/service.yaml`
- **Used by (code):** `scripts/run/live_demo.py`, `src/kanglish_stt/service/debug_record.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/LIVE_DEMO.md`, `docs/NOISE_FRONTEND.md`, `docs/PROJECT_OVERVIEW.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`load_wav` (def)<br>`levels` (def)<br>`level_verdict` (def)<br>`turns` (def): Group events per utterance into one row: partials seen, candidates, cancels, end of turn, final / drop.<br>`render` (def)<br>`lost` (def): Turns where words were seen or heard (partial / candidate / a dropped turn's text) but no final text came.<br>`variant` (def): '<gate>[|<ep>]': gate 'off' | 'first_turn:10' (the old gate) | 'adaptive:10'; ep 'cfg' (service.yaml, default)<br>`replay` (def)<br>`main` (def)

### `scripts/run/serve_gateway.py`
Start the call gateway (docs/GATEWAY.md): telephony WebSocket media streams, Asterisk AudioSocket and RTP in -> STT service -> brain (Dialog API) -> mock TTS out. Needs the STT service (scripts/run/serve_stt.py) on 8091.
- **Uses:** `runamarga_gateway.server`
- **Used by (code):** `configs/gateway.yaml`, `tests/unit/test_gateway_acks.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/GATEWAY.md`, `docs/PROJECT_OVERVIEW.md`, `docs/RUNBOOK.md`
- **Main functions / classes:**<br>`main` (def)

### `scripts/run/serve_stt.py`
Run the Kanglish STT service.
- **Uses:** `kanglish_stt.service.app`, `kanglish_stt.service.pipeline`, `scripts/tools/network_audit`, `configs/service.yaml`
- **Used by (code):** `configs/service.yaml`, `scripts/bench/live_latency_check.py`, `scripts/run/serve_gateway.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/GATEWAY.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/PROJECT_OVERVIEW.md`, `docs/REAL_CALL_TEST.md`, `docs/RUNBOOK.md`
- **Main functions / classes:**<br>`main` (def)

## Scripts: bench (benchmark, eval gate, regression)

### `scripts/bench/bench.py`
Benchmark: locked noisy set, full runs, dashboard (docs/BENCHMARK.md).
- **Uses:** `kanglish_stt.bench.dashboard`, `kanglish_stt.bench.runner`, `kanglish_stt.bench.store`, `kanglish_stt.bench.suite`
- **Used by (code):** `configs/bench.yaml`, `configs/eval_gate.yaml`, `configs/finetune/sv1_D.yaml`, `configs/service.yaml`, `db/migrations/0002_bench.sql`, `scripts/bench/check_text_overlap.py`, `scripts/bench/echo_options.py`, `scripts/bench/endpointer_sweep.py` (+49 more)
- **Mentioned in (docs):** `docs/ARCHITECTURE.md`, `docs/BENCHMARK.md`, `docs/BENCHMARK_LICENCES.md`, `docs/CODEBASE_GUIDE.md`, `docs/CODE_WALKTHROUGH.md`, `docs/DOCS_STYLE_GUIDE.md`, `docs/ECHO_OPTIONS.md`, `docs/FILE_GUIDE.md` (+16 more)
- **Main functions / classes:**<br>`busy_ports` (def)<br>`main` (def)

### `scripts/bench/check_text_overlap.py`
How much of a locked test set's reference TEXT also appears in the training labels.
- **Uses:** `kanglish_stt.manifest`, `kanglish_stt.scoring`, `kanglish_stt.split_guard`
- **Used by (code):** `scripts/bench/score_seen_unseen.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`grams` (def)<br>`main` (def)

### `scripts/bench/echo_options.py`
Echo study (2026-11-24): which fixes keep the agent's own playback out of the caller's turns? No service default is changed: every option is applied in front of the service's StreamSession, here.
- **Uses:** `kanglish_stt.bench`, `kanglish_stt.bench.runner`, `kanglish_stt.service.frontend`, `kanglish_stt.service.pipeline`
- **Used by (code):** `tests/unit/test_barge_gate.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/ECHO_OPTIONS.md`, `docs/FILE_GUIDE.md`, `docs/TESTING.md`
- **Main functions / classes:**<br>`db` (def)<br>`echo_ir` (def): The echo path: delay, then a decaying response (as bench.variants bargein_ir).<br>`speech_span` (def): First and last sample of the clip's speech: frames within 25 dB of its 95th-percentile level.<br>`Align` (class): Reference delayed to the echo: the round trip found by cross-correlation once the agent has spoken a second.<br>`Barge` (class): Does the caller speak over the agent? Delay-tolerant: the mic must be margin_db above the expected echo, and the<br>&nbsp;&nbsp;`Barge.echo_db`: The echo under the playback (dB); careful until the agent has played alone for 2 s.<br>`Option` (class): What stands between the line and the session.<br>&nbsp;&nbsp;`Option.close`<br>`session` (def)<br>`feed` (def)<br>`score` (def): at / end: the caller's first / last sound (samples).<br>`scene_bench` (def)<br>`scene_call` (def): The greeting, 1 s of pause, the reply; the caller 0.6 s into it. The agent stops at a speech_start.<br>`scene_clip` (def): The 200 ms clip 250 ms after the caller's last sound (over False) or in the middle of their speech (over True).<br>… +3 more

### `scripts/bench/endpointer_sweep.py`
End-of-speech silence threshold sweep (CPU only, no model).
- **Uses:** `kanglish_stt.audio`, `kanglish_stt.service.endpointer`, `kanglish_stt.service.pipeline`, `configs/service.yaml`
- **Used by (code):** `scripts/bench/turn_study.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`line_noise` (def): Padding that sounds like this clip's own quiet line: white noise at its 10th-percentile 25 ms frame level<br>`run` (def)<br>`main` (def)

### `scripts/bench/eval_gate.py`
Permanent evaluation gate: every model, the whole STT pipeline, one verdict (rules: configs/eval_gate.yaml).
- **Uses:** `kanglish_stt.audio`, `kanglish_stt.backtranslit`, `kanglish_stt.benchmarks`, `kanglish_stt.manifest`, `kanglish_stt.regression`, `kanglish_stt.scoring`, `kanglish_stt.service.pipeline`, `kanglish_stt.service.recognizers`, `kanglish_stt.slots`, `kanglish_stt.split_guard`, `kanglish_stt.unitfix`, `scripts/bench/report_by_sentence_type`, `scripts/bench/score_seen_unseen`, `scripts/data/audit_batch`, `scripts/tools/network_audit`, `configs/eval_gate.yaml`
- **Used by (code):** `configs/eval_gate.yaml`, `configs/finetune/sv1_D.yaml`, `db/migrations/0002_bench.sql`, `scripts/bench/gate_report.py`, `scripts/bench/paired_compare.py`, `scripts/bench/run_regression.py`, `scripts/train/finetune_nemo.py`, `scripts/train/train_and_gate.py` (+4 more)
- **Mentioned in (docs):** `docs/BENCHMARK_LICENCES.md`, `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/FINE_TUNING.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/PROJECT_OVERVIEW.md`, `docs/RELEASE_STT_v1.md`, `docs/STT_BACKLOG.md` (+1 more)
- **Main functions / classes:**<br>`Pipeline` (class)<br>&nbsp;&nbsp;`Pipeline.run`<br>&nbsp;&nbsp;`Pipeline.transcribe`<br>&nbsp;&nbsp;`Pipeline.raw`<br>`audio_at` (def): Audio as the pipeline receives it: 16 kHz wideband, or 8 kHz telephone (resampled down, fed at 8 kHz).<br>`section_a` (def)<br>`mer` (def): Mixed error rate (word level, both scripts, after the scorer's normalisation).<br>`clip_metrics` (def)<br>`group_metrics` (def): {group: clip_metrics} for every group with at least min_clips clips (None groups left out).<br>`section_b` (def): cached: reuse this model's saved per-clip outputs (data/work/eval/gate/<tag>/) instead of transcribing.<br>`pink` (def)<br>`hold_music` (def)<br>`babble` (def)<br>`mix` (def)<br>… +14 more

### `scripts/bench/gate_report.py`
One pass/fail report for several gate runs: experiments/gate_report_<date>.md (numbers only, no transcripts).
- **Uses:** `configs/eval_gate.yaml`
- **Used by (code):** `configs/eval_gate.yaml`, `tests/unit/test_eval_gate.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`, `docs/TESTING.md`
- **Main functions / classes:**<br>`as_pct` (def): WER in percent: a fraction (<= 1.0, e.g. 0.166) becomes 16.6; a percent stays.<br>`latest` (def)<br>`fmt` (def)<br>`table` (def)<br>`metric_rows` (def)<br>`build` (def)<br>`main` (def)

### `scripts/bench/gateway_acceptance.py`
Acceptance test of the gateway (Runamarga-LLM docs/RESPONSE_STRATEGY.md section 8): 50 locked test clips as fake calls.
- **Uses:** `runamarga_gateway`, `scripts/run/fake_call`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/TESTING.md`
- **Main functions / classes:**<br>`pick` (def)<br>`vram` (def)<br>`Call` (class)<br>&nbsp;&nbsp;`Call.open`<br>&nbsp;&nbsp;`Call.until`<br>&nbsp;&nbsp;`Call.speak`: Plays a clip; returns its start (the moment its first frame leaves).<br>&nbsp;&nbsp;`Call.close`<br>`run` (def)<br>`pct` (def)<br>`report` (def)<br>`main` (def)

### `scripts/bench/latency_bench.py`
Per-utterance model latency of a fine-tuned SraVaani-1.0 (.nemo) on test_new_speakers, one config per process.
- **Uses:** `kanglish_stt.audio`, `kanglish_stt.models.sravaani1_nemo`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`pct` (def)<br>`stats` (def)<br>`main` (def)

### `scripts/bench/live_latency_check.py`
Wall-clock latency of the running live service (demo or serve_stt), streaming clips in REAL TIME (20 ms frames).
- **Uses:** `kanglish_stt.audio`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`, `docs/TURN_LATENCY.md`
- **Main functions / classes:**<br>`stream` (def)<br>`main` (def)

### `scripts/bench/paired_compare.py`
Gate v2 paired checks between two models that both have cached gate outputs (data/work/eval/gate/<tag>/), e.g. a candidate against an earlier candidate instead of the main model. No transcription: re-scores the cached texts.
- **Uses:** `kanglish_stt.unitfix`, `scripts/bench/eval_gate`, `configs/eval_gate.yaml`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`rows` (def)<br>`main` (def)

### `scripts/bench/report_by_sentence_type.py`
Kannada-only vs English-only vs mixed sentences: did fine-tuning make pure Kannada worse?
- **Uses:** `kanglish_stt.backtranslit`, `kanglish_stt.cleanup`, `kanglish_stt.manifest`, `kanglish_stt.placefix`, `kanglish_stt.scoring`, `kanglish_stt.split_guard`, `kanglish_stt.spoken`, `scripts/bench/score_seen_unseen`
- **Used by (code):** `scripts/bench/eval_gate.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`, `docs/STT_LESSONS.md`
- **Main functions / classes:**<br>`is_kn` (def)<br>`sentence_type` (def)<br>`kn_words` (def): (Kannada reference words, how many the hypothesis has exactly, by sound-alignment).<br>`metrics` (def)<br>`paired` (def)<br>`main` (def)

### `scripts/bench/run_regression.py`
Run the real-mistakes regression list (tests/regression/real_mistakes.yaml) on one model, through the same pipeline as the gate (streaming endpointer, place names, amount-unit safety net, back-translit).
- **Uses:** `kanglish_stt.regression`, `scripts/bench/eval_gate`
- **Used by (code):** `scripts/bench/eval_gate.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/PROJECT_OVERVIEW.md`, `docs/TESTING.md`
- **Main functions / classes:**<br>`main` (def)

### `scripts/bench/score_seen_unseen.py`
Re-score saved hypotheses split by whether the reference SENTENCE also appears in the training labels.
- **Uses:** `kanglish_stt.backtranslit`, `kanglish_stt.manifest`, `kanglish_stt.scoring`, `kanglish_stt.split_guard`
- **Used by (code):** `scripts/bench/eval_gate.py`, `scripts/bench/report_by_sentence_type.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`near_duplicate` (def): Some label is the same sentence up to small edits: difflib ratio >= NEAR on the normalised text<br>`main` (def)

### `scripts/bench/turn_analyse.py`
Fast end of turn, stage 2 (CPU): text-completeness classifier, turn detector, candidate / end-of-turn policy sweep.
- **Uses:** `kanglish_stt.manifest`, `kanglish_stt.split_guard`
- **Used by (code):** `configs/service.yaml`, `src/kanglish_stt/service/pipeline.py`, `src/kanglish_stt/service/turn.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`, `docs/TURN_LATENCY.md`
- **Main functions / classes:**<br>`spec_start` (def)<br>`norm` (def)<br>`ending` (def)<br>`load` (def)<br>`text_corpus` (def)<br>`train_text_model` (def)<br>`feat` (def)<br>`checkpoints` (def)<br>`fit_detector` (def)<br>`turns_of` (def): Turns whose end was seen (a final pause); the others (no speech found, or the padding read as speech) are<br>`simulate` (def): One policy over all turns -> metrics.<br>`prob` (def)<br>`baseline` (def)<br>`main` (def)

### `scripts/bench/turn_study.py`
Fast end of turn, stage 1 (GPU): every pause inside every turn, with the text so far, real decode time and audio cues.
- **Uses:** `kanglish_stt.audio`, `kanglish_stt.service.endpointer`, `kanglish_stt.service.pipeline`, `kanglish_stt.service.recognizers`, `configs/service.yaml`
- **Used by (code):** `configs/service.yaml`, `scripts/bench/turn_analyse.py`, `src/kanglish_stt/service/turn.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`, `docs/TURN_LATENCY.md`
- **Main functions / classes:**<br>`line_noise` (def)<br>`f0_track` (def): Autocorrelation pitch per frame (Hz, 0 = unvoiced), 70-400 Hz.<br>`cues` (def)<br>`train_rows` (def)<br>`collect` (def)

### `scripts/bench/vaani_en_check.py`
Vaani English, model only (no endpointer / post-processing): WER and English words written in Kannada script.
- **Uses:** `kanglish_stt.audio`, `kanglish_stt.benchmarks`, `kanglish_stt.models.sravaani1_nemo`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/FINE_TUNING.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/PROJECT_OVERVIEW.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`measure` (def)<br>`main` (def)

## Scripts: data (data and test-set builds)

### `scripts/data/audit_batch.py`
Audit every file under data/raw/ (recursive), read-only.
- **Uses:** `kanglish_stt.audio`, `kanglish_stt.manifest`, `scripts/data/data_audit`
- **Used by (code):** `scripts/bench/eval_gate.py`, `scripts/data/build_manifest.py`, `scripts/data/heldout_hashes.py`, `scripts/data/indicvoices_kn.py`, `scripts/data/label_q4.py`, `scripts/data/make_real_speech_test.py`, `scripts/run/mytest_server.py`, `src/kanglish_stt/split_guard.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`audio_hash` (def)<br>`main` (def)

### `scripts/data/audit_q4.py`
Q4 recordings (E:\RAW VOICE RECORDINGS, read-only): overlap with everything we already have, then copy new audio.
- **Uses:** `kanglish_stt.audio`, `kanglish_stt.benchmarks`, `kanglish_stt.manifest`, `kanglish_stt.slots`, `kanglish_stt.split_guard`
- **Used by (code):** `scripts/data/heldout_hashes.py`, `scripts/data/label_q4.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`low_priority` (def)<br>`person_of` (def): Each folder is one person voicing both sides, except listed sub-folders that hold another speaker<br>`script_line` (def): The script text at (conversation, turn, side); side None = either.<br>`loan_type_of` (def): home / personal / business ... from the folder name, else from the conversation's script lines.<br>`key_of` (def): (conversation, turn, side) from a file name, e.g. '656 T4C_.wav', 'B99 T6 A.wav 2026...', '1439 T5 C.WAV'.<br>`features` (def)<br>`ref_paths` (def): [(path, where)] for every reference recording.<br>`new_paths` (def)<br>`run_features` (def)<br>`load_feats` (def)<br>`aligned_sim` (def)<br>`match` (def)<br>`copy` (def)<br>`main` (def)

### `scripts/data/build_kannada_lexicon.py`
Data-driven Kannada lexicon for back-transliteration: every Kannada-script word we have, with how often it is used as Kannada and how often the data marks it as an English word. Regenerate whenever the data changes:
- **Uses:** `kanglish_stt.backtranslit`, `kanglish_stt.cleanup`, `kanglish_stt.manifest`, `kanglish_stt.scoring`, `kanglish_stt.split_guard`
- **Used by (code):** `configs/backtranslit.yaml`, `src/kanglish_stt/backtranslit.py`, `src/kanglish_stt/slots.py`, `tests/unit/test_backtranslit_auto.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/RELEASE_STT_v1.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`kn_word` (def)<br>`sounds_like` (def): The tag is this word, or this word's stem before a Kannada case suffix (ಲೋನ್ಗೆ [loan]).<br>`main` (def)

### `scripts/data/build_labels.py`
Build automatic training labels and report their sources (train/dev only; test clips are never labels).
- **Uses:** `kanglish_stt.autolabel`, `kanglish_stt.manifest`, `kanglish_stt.split_guard`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`load_jsonl` (def)<br>`main` (def)

### `scripts/data/build_manifest.py`
Phase 3: build the NeMo-format JSONL manifest for every usable clip under data/raw/ (all batches).
- **Uses:** `kanglish_stt.manifest`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`main` (def)

### `scripts/data/build_product_vocab.py`
Generate the product vocabulary for back-transliteration from the product coverage spec (one generator; never edit the output by hand, never add a word for a single observed mistake).
- **Uses:** `configs/product_vocab.yaml`
- **Used by (code):** `configs/product_vocab.yaml`, `src/kanglish_stt/backtranslit.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/RELEASE_STT_v1.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`spec_terms` (def)<br>`main` (def)

### `scripts/data/build_sv1_D_data.py`
sv1_D training manifest (CPU). 2026-11-10.
- **Uses:** `kanglish_stt.audio`, `kanglish_stt.manifest`, `kanglish_stt.numbers`, `kanglish_stt.split_guard`, `scripts/train/finetune_nemo`
- **Used by (code):** `configs/finetune/sv1_D.yaml`, `configs/finetune/sv1_F.yaml`, `tests/unit/test_script_help_safety.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/FINE_TUNING.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`, `docs/STT_LESSONS.md`
- **Main functions / classes:**<br>`pink` (def)<br>`mix` (def)<br>`empty_clip` (def)<br>`main` (def)

### `scripts/data/build_sv1_F_data.py`
sv1_F training manifest (CPU). 2026-11-17, docs/history/plans/sv1_F.md (owner decisions 2026-11-17).
- **Uses:** `kanglish_stt.audio`, `kanglish_stt.bench`, `kanglish_stt.manifest`
- **Used by (code):** `configs/finetune/sv1_F.yaml`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`bench_iv_clips` (def): Every IndicVoices clip the benchmark's babble used: the generator is run with audio loading stubbed out<br>`iv_gender` (def)<br>`load8` (def)<br>`norm` (def)<br>`mix` (def)<br>`segment` (def)<br>`main` (def)

### `scripts/data/cleanup_drafts.py`
Run the automatic script clean-up (kanglish_stt.cleanup) over a model's drafts.
- **Uses:** `kanglish_stt.cleanup`, `kanglish_stt.manifest`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`main` (def)

### `scripts/data/convert_matched.py`
Step 4: convert matched transcript lines to STYLE_GUIDE form (kanglish_stt.transcripts.to_style).
- **Uses:** `kanglish_stt.manifest`, `kanglish_stt.transcripts`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`main` (def)

### `scripts/data/data_audit.py`
Phase 3: audit all clips in data/raw/.
- **Uses:** `kanglish_stt.audio`
- **Used by (code):** `scripts/data/audit_batch.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`rms_db` (def)<br>`analyse_clip` (def)<br>`main` (def)

### `scripts/data/heldout_hashes.py`
Audio hashes (scripts/audit_batch.audio_hash) of every recording of the held-out test speakers (test_new_speakers: spk03, spk04) -> data/work/locks/heldout_speaker_hashes.txt. The leakage guard refuses any training clip with the same audio. Reads E: only when it is connected (never writes it); the local copies in data/raw/q4_2026-11/<speaker>/ are
- **Uses:** `kanglish_stt.split_guard`, `scripts/data/audit_batch`, `scripts/data/audit_q4`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`, `docs/STT_LESSONS.md`
- **Main functions / classes:**<br>`one` (def)<br>`main` (def)

### `scripts/data/indicvoices_kn.py`
IndicVoices (AI4Bharat, CC BY 4.0), Kannada only: list, download, and turn into Kannada-only 8 kHz training data.
- **Uses:** `kanglish_stt.audio`, `kanglish_stt.backtranslit`, `scripts/data/audit_batch`, `scripts/tools/network_audit`
- **Used by (code):** `scripts/data/build_kannada_lexicon.py`, `scripts/data/build_sv1_D_data.py`, `scripts/data/build_sv1_F_data.py`, `src/kanglish_stt/backtranslit.py`, `tests/unit/test_backtranslit_natural.py`, `tests/unit/test_split_guard.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/MODELS_AND_LICENCES.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`token` (def)<br>`kannada_files` (def)<br>`reasons` (def): Why a clip is NOT a Kannada-only training clip (rule fixed 2026-11-05 before the train split was read).<br>`hash_like_audit` (def): scripts/audit_batch.audio_hash on in-memory audio: sha256(str(sr) + float32 (frames, channels) bytes).<br>`build_guard` (def): Kannada words seen 2+ times in IndicVoices TRAIN clips that carry no English tag and no Latin letters or digits<br>`prepare` (def)<br>`main` (def)

### `scripts/data/label_q4.py`
Q4 recordings -> metadata labels (--prepare, CPU) -> sv1_A verification (--verify, GPU). 2026-11-10.
- **Uses:** `kanglish_stt.audio`, `kanglish_stt.manifest`, `kanglish_stt.models.sravaani1_nemo`, `kanglish_stt.numbers`, `kanglish_stt.split_guard`, `kanglish_stt.transcripts`, `kanglish_stt.translit`, `scripts/data/audit_batch`, `scripts/data/audit_q4`
- **Used by (code):** `scripts/data/lock_test_set.py`, `scripts/data/make_test_new_speakers.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`copy_path` (def): The D: copy written by scripts/data/audit_q4.py --copy (same naming).<br>`vocab` (def)<br>`audio_job` (def)<br>`prepare` (def)<br>`verify` (def)<br>`main` (def)

### `scripts/data/lock_test_set.py`
Lock a test set: record its hashes in configs/test_locks.json (committed) so training can check for leakage.
- **Uses:** `kanglish_stt.manifest`, `kanglish_stt.split_guard`, `configs/test_locks.json`
- **Used by (code):** `configs/bench.yaml`, `scripts/bench/bench.py`, `scripts/data/make_core_test.py`, `scripts/data/make_meta_test.py`, `scripts/data/make_real_speech_test.py`, `scripts/data/make_script_test.py`, `scripts/data/make_test_new_speakers.py`
- **Mentioned in (docs):** `docs/AMOUNT_RECORDING_SHEET.md`, `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`main` (def)

### `scripts/data/make_audio_copies.py`
Phase 3: write the two 16 kHz model-input copies of every manifest clip.
- **Uses:** `kanglish_stt.audio`, `kanglish_stt.manifest`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`
- **Main functions / classes:**<br>`main` (def)

### `scripts/data/make_core_test.py`
Step 4 of the automation plan: test_v2_core, ~100 customer clips across many conversations.
- **Uses:** `kanglish_stt.manifest`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`main` (def)

### `scripts/data/make_meta_test.py`
Unbiased test set: test_v2_meta = locked test_v2 clips whose script line is found WITHOUT any model output.
- **Uses:** `kanglish_stt.manifest`, `kanglish_stt.transcripts`, `kanglish_stt.translit`
- **Used by (code):** `scripts/data/label_q4.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`build_index` (def)<br>`pick` (def)<br>`main` (def)

### `scripts/data/make_real_speech_test.py`
Build (and lock) the real-speech test set from voice-tool clips the user approved.
- **Uses:** `kanglish_stt.audio`, `kanglish_stt.split_guard`, `scripts/data/audit_batch`, `configs/test_locks.json`
- **Used by (code):** `src/kanglish_stt/split_guard.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`approved` (def)<br>`main` (def)

### `scripts/data/make_script_test.py`
Step 1 (no human transcription available): test_v2_script = locked test_v2 clips with matched script references.
- **Uses:** `kanglish_stt.manifest`, `kanglish_stt.transcripts`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`main` (def)

### `scripts/data/make_split.py`
Phase 4: split manifest_all.jsonl into train / dev / test by conversation.
- **Uses:** `kanglish_stt.manifest`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`stats` (def)<br>`hash_order` (def)<br>`main` (def)

### `scripts/data/make_test_new_speakers.py`
test_new_speakers: ~2 h from the held-out Q4 speakers spk03 (F) + spk04 (M), labelled + verified like training.
- **Uses:** `kanglish_stt.manifest`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`main` (def)

### `scripts/data/match_transcripts.py`
Match existing transcript lines (data/work/transcripts/lines.jsonl) to train/dev clips. Metadata first.
- **Uses:** `kanglish_stt.manifest`, `kanglish_stt.numbers`, `kanglish_stt.translit`
- **Used by (code):** `scripts/data/label_q4.py`, `scripts/data/make_script_test.py`, `scripts/data/recover_labels.py`, `src/kanglish_stt/autolabel.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`similarity` (def): Cross-script similarity after number normalisation (spoken `ನಲವತ್ತೈದು ಲಕ್ಷ` == script `45 lakh`).<br>`load` (def)<br>`main` (def)

### `scripts/data/parse_transcripts.py`
Extract and parse the existing transcripts (data/raw/transcripts_raw/*.pdf, read-only) into turn lines.
- **Uses:** `kanglish_stt.transcripts`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`main` (def)

### `scripts/data/recover_labels.py`
Steps 2a-2c: recover more train/dev labels from the matched role-play script.
- **Uses:** `kanglish_stt.cleanup`, `kanglish_stt.numbers`, `kanglish_stt.spoken`, `kanglish_stt.transcripts`, `kanglish_stt.translit`, `configs/spoken_forms.yaml`
- **Used by (code):** `configs/spoken_forms.yaml`, `scripts/data/build_labels.py`, `scripts/data/build_sv1_D_data.py`, `src/kanglish_stt/autolabel.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`load` (def)<br>`table_form` (def): Apply the substitution table everywhere (no per-clip check): used only to re-score fairly in 2c.<br>`main` (def)

## Scripts: train (training)

### `scripts/train/fetch_models.py`
Download SraVaani-1.0 (the base of every sv1 model) from Hugging Face into models/sravaani_1 (git-ignored); then scripts/train/rebuild_sravaani1_nemo.py rebuilds models/sravaani1_nemo from it. Only needed if that copy is lost.
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`hf_token` (def)<br>`main` (def)

### `scripts/train/finetune_nemo.py`
Fine-tune a NeMo hybrid ASR model (.nemo) on the automatic labels. One script, one config per run.
- **Uses:** `kanglish_stt.manifest`, `kanglish_stt.models.sravaani1_nemo`, `kanglish_stt.split_guard`, `scripts/tools/network_audit`, `configs/finetune/sv1_D.yaml`, `configs/finetune/sv1_F.yaml`
- **Used by (code):** `scripts/bench/vaani_en_check.py`, `scripts/data/build_sv1_D_data.py`, `scripts/data/build_sv1_F_data.py`, `scripts/train/train_and_gate.py`, `tests/unit/test_finetune_cap.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/FINE_TUNING.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`public` (def): For JSON written to experiments/ (committed): paths under the repo made relative, no machine-specific prefix.<br>`sha256` (def)<br>`training_text` (def): Model target: no punctuation (the style guide's scoring normalisation drops it anyway), single spaces.<br>`cap_copies` (def): At most `cap` clips per sentence (training text, lower-cased): the role-play script repeats some lines 100+<br>`has_text` (def)<br>`prepare` (def)<br>`tokenizer_round_trip` (def)<br>`tokenizer_check` (def)<br>`tokenizer_numbers` (def): The full report (label text, pieces) goes next to the training manifests (git-ignored data/work); the returned<br>`environment` (def)<br>`main` (def)

### `scripts/train/rebuild_sravaani1_nemo.py`
Rebuild a trainable NeMo model from the SraVaani-1.0 TorchScript export (models/sravaani_1/model-asr.fp16.ts).
- **Uses:** `scripts/tools/network_audit`
- **Used by (code):** `scripts/train/fetch_models.py`, `src/kanglish_stt/models/sravaani1_nemo.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/FINE_TUNING.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`sha256` (def)<br>`config` (def)<br>`main` (def)

### `scripts/train/train_and_gate.py`
Train, then gate: the only way a new model becomes eligible to replace the main model.
- **Uses:** `configs/finetune/sv1_D.yaml`
- **Used by (code):** `configs/finetune/sv1_D.yaml`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/FINE_TUNING.md`, `docs/LAYOUT_PROPOSAL.md`
- **Main functions / classes:**<br>`main` (def)

## Scripts: ops (database, real calls)

### `scripts/ops/backup_real_calls.py`
Weekly backup of the real-call store (configs/real_calls.yaml `root`) to a second drive. docs/REAL_CALL_TEST.md.
- **Uses:** `kanglish_stt.realcalls`, `configs/real_calls.yaml`
- **Used by (code):** `configs/real_calls.yaml`, `scripts/real_calls_task.cmd`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/REAL_CALL_TEST.md`, `docs/RUNBOOK.md`
- **Main functions / classes:**<br>`main` (def)

### `scripts/ops/db.py`
Local PostgreSQL: start / stop / status / migrate / backup. docs/DATABASE.md.
- **Uses:** `kanglish_stt`, `kanglish_stt.realcalls`, `configs/real_calls.yaml`
- **Used by (code):** `configs/database.yaml`, `configs/real_calls.yaml`, `scripts/bench/bench.py`, `scripts/bench/echo_options.py`, `scripts/bench/eval_gate.py`, `scripts/bench/gate_report.py`, `scripts/bench/turn_study.py`, `scripts/data/build_sv1_D_data.py` (+24 more)
- **Mentioned in (docs):** `docs/ARCHITECTURE.md`, `docs/BENCHMARK.md`, `docs/CODEBASE_GUIDE.md`, `docs/CODE_WALKTHROUGH.md`, `docs/DATABASE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/PROJECT_OVERVIEW.md` (+4 more)
- **Main functions / classes:**<br>`pg` (def)<br>`ctl` (def)<br>`backup` (def)<br>`main` (def)

### `scripts/ops/pg_setup.py`
One-time setup of the local PostgreSQL cluster (no admin rights, no Windows service). docs/DATABASE.md.
- **Uses:** `configs/database.yaml`
- **Used by (code):** `scripts/ops/db.py`, `src/kanglish_stt/db.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/DATABASE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`
- **Main functions / classes:**<br>`set_env` (def)<br>`main` (def)

### `scripts/ops/real_calls.py`
Real-call test: status, review queue, export for v2, deletion. CPU only. docs/REAL_CALL_TEST.md.
- **Uses:** `kanglish_stt`, `configs/real_calls.yaml`
- **Used by (code):** `configs/real_calls.yaml`, `db/migrations/0001_initial.sql`, `scripts/ops/backup_real_calls.py`, `scripts/ops/db.py`, `scripts/real_calls_task.cmd`, `src/kanglish_stt/bench/suite.py`, `src/kanglish_stt/demo/app.py`, `src/kanglish_stt/realcalls.py` (+4 more)
- **Mentioned in (docs):** `docs/BENCHMARK.md`, `docs/CODEBASE_GUIDE.md`, `docs/DATABASE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/PROJECT_OVERVIEW.md`, `docs/REAL_CALL_TEST.md`, `docs/RELEASE_STT_v1.md` (+2 more)
- **Main functions / classes:**<br>`status` (def)<br>`main` (def)

### `scripts/ops/suppression.py`
The suppression list (numbers nobody may call again): docs/DATABASE.md, src/runamarga_gateway/suppression.py.
- **Uses:** `kanglish_stt`, `runamarga_gateway`, `runamarga_gateway.server`, `configs/gateway.yaml`
- **Used by (code):** `configs/gateway.yaml`, `db/migrations/0005_suppression.sql`, `scripts/run/aec_worker.py`, `tests/integration/test_suppression_db.py`, `tests/unit/test_integration_guide.py`, `tests/unit/test_suppression.py`
- **Mentioned in (docs):** `docs/ARCHITECTURE.md`, `docs/CODEBASE_GUIDE.md`, `docs/DATABASE.md`, `docs/FILE_GUIDE.md`, `docs/GATEWAY.md`, `docs/INTEGRATION_GUIDE.md`, `docs/NOISE_FRONTEND.md`, `docs/PROJECT_OVERVIEW.md` (+2 more)
- **Main functions / classes:**<br>`main` (def)

## Scripts: tools (safety checks, helpers)

### `scripts/tools/check_private_names.py`
Pre-commit check: refuse a commit whose staged changes contain a recording speaker's real name.
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/DOCS_STYLE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`, `docs/TESTING.md`
- **Main functions / classes:**<br>`patterns` (def)<br>`staged` (def)<br>`main` (def)

### `scripts/tools/file_guide.py`
Generate docs/FILE_GUIDE.md: one entry per live file (code, scripts, configs, migrations, docs).
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_BACKLOG.md`, `docs/TESTING.md`
- **Main functions / classes:**<br>`rel` (def)<br>`module_name` (def)<br>`summary` (def)<br>`functions` (def)<br>`project_imports` (def)<br>`main` (def)

### `scripts/tools/gpu_smoke_test.py`
Phase 1 smoke test: torch sees the GPU and a small random NeMo Conformer runs on it.
- **Used by (code):** `scripts/tools/network_audit.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`
- **Main functions / classes:**<br>`main` (def)

### `scripts/tools/network_audit.py`
Run a Python script with all outbound network access blocked and recorded.
- **Used by (code):** `scripts/bench/eval_gate.py`, `scripts/data/indicvoices_kn.py`, `scripts/run/mytest_server.py`, `scripts/run/serve_stt.py`, `scripts/train/finetune_nemo.py`, `scripts/train/rebuild_sravaani1_nemo.py`, `tests/unit/test_script_help_safety.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`
- **Main functions / classes:**<br>`main` (def)

### `scripts/tools/scan_history.py`
Safety scan of the FULL git history before any push. Read-only; prints findings, never secret values.
- **Uses:** `kanglish_stt.scoring`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/TESTING.md`
- **Main functions / classes:**<br>`git` (def)<br>`main` (def)

## Scheduled-task wrapper

### `scripts/real_calls_task.cmd`
Scheduled tasks for the real-call store and database (docs/REAL_CALL_TEST.md, docs/DATABASE.md). Usage: real_calls_task.cmd purge ^| backup ^| dbbackup ^| dbstart   "STT real_calls purge"  daily 03:00   -> scripts\ops\real_calls.py purge   (calls older than retention_days)
- **Used by (code):** `scripts/ops/backup_real_calls.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/DATABASE.md`, `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/PROJECT_OVERVIEW.md`, `docs/REAL_CALL_TEST.md`

## Configs

### `configs/backtranslit.yaml`
Back-transliteration settings, tuned on train and confirmed on dev (scripts/archive/tune_backtranslit.py, scripts/archive/tune_bt_strong.py). Never on test.
- **Used by (code):** `scripts/run/mytest_server.py`, `src/kanglish_stt/backtranslit.py`, `src/kanglish_stt/demo/app.py`, `src/kanglish_stt/slots.py`, `tests/unit/test_backtranslit.py`, `tests/unit/test_backtranslit_auto.py`, `tests/unit/test_backtranslit_natural.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/RELEASE_STT_v1.md`

### `configs/bench.yaml`
Benchmark (docs/BENCHMARK.md): scripts/bench/bench.py run | build-noisy | serve. Every run stores a full snapshot of this file and of configs/service.yaml in bench_runs.config. Data: PostgreSQL bench_* tables + data/bench/ (git-ignored). Test sets: the locked sets (configs/test_locks.json). A clip in several sets is transcribed once per condition and
- **Used by (code):** `src/kanglish_stt/bench/dashboard.py`, `src/kanglish_stt/bench/runner.py`, `src/kanglish_stt/bench/suite.py`
- **Mentioned in (docs):** `docs/BENCHMARK.md`, `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/NOISE_FRONTEND.md`, `docs/PROJECT_OVERVIEW.md`

### `configs/database.yaml`
Project database: PostgreSQL 18 (native Windows, binaries and data on D:, localhost only). docs/DATABASE.md. Secrets and machine paths live only in .env (git-ignored): STT_PG_BIN, STT_PG_DATA, STT_PG_PASSWORD, STT_PG_ADMIN_PASSWORD. Schema: numbered plain-SQL migrations in db/migrations/ (portable to any PostgreSQL,
- **Used by (code):** `configs/real_calls.yaml`, `scripts/ops/pg_setup.py`, `src/kanglish_stt/db.py`, `src/kanglish_stt/realcalls.py`
- **Mentioned in (docs):** `docs/ARCHITECTURE.md`, `docs/CODEBASE_GUIDE.md`, `docs/DATABASE.md`, `docs/FILE_GUIDE.md`, `docs/PROJECT_OVERVIEW.md`

### `configs/domain_terms.yaml`
Loan-domain vocabulary: the single source for   - docs/STYLE_GUIDE.md §12 (canonical spellings)   - Phase 4 test-set coverage check (match patterns, minimum counts)
- **Used by (code):** `scripts/run/mytest_server.py`, `src/kanglish_stt/backtranslit.py`, `src/kanglish_stt/cleanup.py`, `src/kanglish_stt/scoring.py`, `src/kanglish_stt/transcripts.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/RECORDING_SHEET.md`, `docs/STYLE_GUIDE.md`

### `configs/eval_gate.yaml`
Permanent evaluation gate (scripts/bench/eval_gate.py). Every model, every time, the whole STT pipeline (streaming endpointer -> model -> place names -> back-translit). A model may replace main_model only with a PASS row in experiments/eval_history.csv (scripts/bench/eval_gate.py --promote <model>). Changing a rule = a new gate_version.
- **Used by (code):** `scripts/bench/eval_gate.py`, `scripts/bench/gate_report.py`, `scripts/bench/paired_compare.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/PROJECT_OVERVIEW.md`, `docs/RELEASE_STT_v1.md`, `docs/TESTING.md`

### `configs/gateway.yaml`
Call gateway (src/runamarga_gateway). Ports and the rest: scripts/run/serve_gateway.py flags.  refusal_silence_s: seconds without speech after a refusal or deletion confirmation has been played; then the call ends
- **Used by (code):** `scripts/ops/suppression.py`, `tests/unit/conftest.py`, `tests/unit/test_gateway.py`, `tests/unit/test_gateway_acks.py`, `tests/unit/test_gateway_compliance.py`, `tests/unit/test_gateway_turns.py`
- **Mentioned in (docs):** `docs/ARCHITECTURE.md`, `docs/CODEBASE_GUIDE.md`, `docs/DIALOG_API.md`, `docs/FILE_GUIDE.md`, `docs/GATEWAY.md`, `docs/PROJECT_OVERVIEW.md`, `docs/RUNBOOK.md`, `docs/TESTING.md`

### `configs/kannada_lexicon.yaml`
Curated Kannada lexicon guard for back-transliteration (src/kanglish_stt/backtranslit.py): these are Kannada and are NEVER turned into English, whatever the phonetic match says. 
- **Used by (code):** `configs/backtranslit.yaml`, `src/kanglish_stt/backtranslit.py`, `tests/unit/test_backtranslit.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`

### `configs/place_names.yaml`
Place names for the post-correction (kanglish_stt.placefix) and the training-data check. Canonical spelling as the references write it (Latin, Title Case). General knowledge of Bengaluru / Karnataka; never taken from test references. A Latin output word (or two words written apart) whose phonetic key matches a place is replaced by the canonical
- **Used by (code):** `scripts/run/mytest_server.py`, `src/kanglish_stt/placefix.py`, `src/kanglish_stt/slots.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`

### `configs/product_vocab.yaml`
GENERATED by scripts/data/build_product_vocab.py from the product coverage spec: do not edit by hand, never add a word for a single observed mistake (regression tests + data instead). spec: docs/LOAN_QUESTIONNAIRES.md (Domain vocabulary); not English, left out: khata, E khata, A khata, B khata, e-swathu, laksha, koti, savira, varsha, Udyam
- **Used by (code):** `scripts/data/build_product_vocab.py`, `src/kanglish_stt/backtranslit.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/RELEASE_STT_v1.md`

### `configs/real_calls.yaml`
Real-call test (docs/REAL_CALL_TEST.md). Storage only on D: under data/ (git-ignored), only for calls with consent.
- **Used by (code):** `scripts/ops/backup_real_calls.py`, `scripts/ops/db.py`, `scripts/ops/real_calls.py`, `src/kanglish_stt/realcalls.py`, `src/kanglish_stt/service/app.py`
- **Mentioned in (docs):** `docs/BENCHMARK.md`, `docs/CODEBASE_GUIDE.md`, `docs/DATABASE.md`, `docs/FILE_GUIDE.md`, `docs/PROJECT_OVERVIEW.md`, `docs/REAL_CALL_TEST.md`, `docs/RUNBOOK.md`, `docs/STT_LESSONS.md`

### `configs/service.yaml`
Kanglish STT service (scripts/run/serve_stt.py). The model is a setting: any sv1_<run> in models/finetuned/, "sravaani1" (untouched), or "fake" (no model, CPU tests). STT v1 (2026-11-13, owner decision after real-voice tests; docs/RELEASE_STT_v1.md): sv1_D in fp32 (CUDA-graph decoder
- **Used by (code):** `configs/bench.yaml`, `scripts/bench/endpointer_sweep.py`, `scripts/bench/turn_study.py`, `scripts/run/aec_worker.py`, `scripts/run/live_demo.py`, `scripts/run/mytest_server.py`, `scripts/run/replay_session.py`, `scripts/run/serve_stt.py` (+12 more)
- **Mentioned in (docs):** `docs/ARCHITECTURE.md`, `docs/BENCHMARK.md`, `docs/CODEBASE_GUIDE.md`, `docs/CODE_WALKTHROUGH.md`, `docs/DOCS_STYLE_GUIDE.md`, `docs/ECHO_OPTIONS.md`, `docs/FILE_GUIDE.md`, `docs/GATEWAY.md` (+7 more)

### `configs/spoken_forms.yaml`
Decisions on the learned formal -> spoken table (kanglish_stt.spoken, scripts/data/recover_labels.py). Rejected pairs are never learned or applied. Decided 2026-11-03: these are model spelling habits, not speech.
- **Used by (code):** `scripts/data/recover_labels.py`, `src/kanglish_stt/backtranslit.py`, `src/kanglish_stt/spoken.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`

## Configs: other

### `configs/test_locks.json`
JSON data (see the docs that name it).
- **Used by (code):** `configs/bench.yaml`, `scripts/data/lock_test_set.py`, `scripts/data/make_real_speech_test.py`, `src/kanglish_stt/labelstudio.py`, `src/kanglish_stt/split_guard.py`, `tests/unit/test_data_files.py`, `tests/unit/test_split_guard.py`
- **Mentioned in (docs):** `docs/BENCHMARK.md`, `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/FINE_TUNING.md`, `docs/PROJECT_OVERVIEW.md`

## Configs: training (live recipes)

### `configs/finetune/sv1_D.yaml`
SraVaani-1.0 fine-tune, run D (2026-11-10): the sv1_A recipe on sv1_A-verified Q4 Kanglish + script labels + IndicVoices (~25% of hours) + empty-label noise / hold-music clips (~2.5%) + noise augmentation on 30% of the Kanglish clips (scripts/data/build_sv1_D_data.py). Checkpoint chosen on the MEAN of two dev WERs (scripted dev + dev_natural_kn).
- **Used by (code):** `scripts/train/finetune_nemo.py`, `scripts/train/train_and_gate.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/FINE_TUNING.md`, `docs/RELEASE_STT_v1.md`

### `configs/finetune/sv1_F.yaml`
DRAFT, NOT STARTED (2026-11-17, docs/history/plans/sv1_F.md). SraVaani-1.0 fine-tune, run F: sv1_D's recipe unchanged; data = sv1_D's training data + background-voice copies (TV / Kannada chatter / cafe at 0-15 dB SNR, sources separate from bench_noisy_v1) + more weight on high / female voices. Pass: Vaani English <= 18%, clean WER not
- **Used by (code):** `scripts/train/finetune_nemo.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`

## Database migrations

### `db/migrations/0001_initial.sql`
0001: real-call test schema (docs/DATABASE.md). Plain PostgreSQL, no extensions: portable to the India server or self-hosted Supabase. Audio stays as files on D:; the database stores paths (relative to the real-calls root) only. Every child row is removed with its call (ON DELETE CASCADE): deleting a call deletes all of its data.
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/DATABASE.md`, `docs/FILE_GUIDE.md`

### `db/migrations/0002_bench.sql`
0002: benchmark storage (docs/BENCHMARK.md). Plain PostgreSQL, no extensions. Append-only: rows are never edited or deleted. Triggers refuse DELETE on every bench table and UPDATE on every table except bench_runs, where only status / finished_at / progress may change while a run closes. A delete needs
- **Used by (code):** `src/kanglish_stt/bench/store.py`
- **Mentioned in (docs):** `docs/BENCHMARK.md`, `docs/CODEBASE_GUIDE.md`, `docs/DATABASE.md`, `docs/FILE_GUIDE.md`

### `db/migrations/0003_bench_frontend.sql`
0003: noise front end per response (docs/NOISE_FRONTEND.md). Additive only: one new column, existing rows keep the default. The append-only triggers of 0002 are row triggers and stay in force. frontend: what the front end did for this response: denoise method, its CPU ms per 20 ms frame and algorithmic
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`

### `db/migrations/0004_dialog.sql`
0004: dialog state of the loan-qualification agent (src/runamarga_brain/state.py, docs/DIALOG_API.md). One row per call in dialog_calls; everything else cascades from it (deleting a call deletes all of its data). History tables are append-only (who said / changed / called what, in order). No audio here.
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/CODE_WALKTHROUGH.md`, `docs/FILE_GUIDE.md`

### `db/migrations/0005_suppression.sql`
0005: the suppression list (docs/DATABASE.md): numbers nobody may call again. Plain PostgreSQL, no extensions. No phone number and no word of a call is ever stored: number_hash is an HMAC-SHA256 of the normalised number with a secret key that is not in the database (src/runamarga_gateway/suppression.py). key_id tells which key (its first 8 hex
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/DATABASE.md`, `docs/FILE_GUIDE.md`

## Docs

### `docs/AMOUNT_RECORDING_SHEET.md`
**Amount Recording Sheet (amount slot)**. **Purpose:** make the amount-slot target fair. Today the 98% target rests on 26 clips in test_v2_meta (one clip = 3.8 points). This sheet adds **200 training sentences** and a **new locked amount test set of 100 sentences**, recorded by different speakers.
- **Mentioned in (docs):** `docs/FILE_GUIDE.md`, `docs/RELEASE_STT_v1.md`

### `docs/ARCHITECTURE.md`
**Architecture**. The speech side of the Runamarga loan-qualification voice agent: how a phone call's audio becomes text, how that text
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/DOCS_STYLE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/PROJECT_OVERVIEW.md`, `docs/RUNBOOK.md`, `docs/TESTING.md`

### `docs/BENCHMARK.md`
**STT benchmark and dashboard**. A local dashboard for the team: accuracy, latency, resources, audio robustness and reliability of the STT pipeline,
- **Used by (code):** `configs/bench.yaml`, `db/migrations/0002_bench.sql`, `scripts/bench/bench.py`, `scripts/ops/db.py`, `src/kanglish_stt/bench/__init__.py`, `src/kanglish_stt/bench/dashboard.py`, `src/kanglish_stt/bench/variants.py`, `src/kanglish_stt/demo/app.py` (+2 more)
- **Mentioned in (docs):** `docs/ARCHITECTURE.md`, `docs/CODEBASE_GUIDE.md`, `docs/DATABASE.md`, `docs/FILE_GUIDE.md`, `docs/GATEWAY.md`, `docs/LIVE_DEMO.md`, `docs/MODELS_AND_LICENCES.md`, `docs/PRODUCTION_ORCHESTRATION.md` (+5 more)

### `docs/BENCHMARK_LICENCES.md`
**Benchmark licences and credits**. Public Kannada benchmarks used by the evaluation gate (`scripts/bench/eval_gate.py`). **Evaluation only: never used for
- **Used by (code):** `scripts/bench/gate_report.py`
- **Mentioned in (docs):** `docs/FILE_GUIDE.md`, `docs/MODELS_AND_LICENCES.md`

### `docs/CODE_WALKTHROUGH.md`
**Code walkthrough: one audio frame, one customer turn**. Follows the code end to end, naming the file and function at each step. Settings are the live ones
- **Used by (code):** `scripts/tools/file_guide.py`
- **Mentioned in (docs):** `docs/ARCHITECTURE.md`, `docs/FILE_GUIDE.md`

### `docs/CODEBASE_GUIDE.md`
**Codebase guide**. Every folder and every source file, script and config of this repo: what it does, what goes in and out, its main parts, who calls it, which config it reads and which tests cover it. Hand-written descriptions; the cross references were taken from the code on 2026-11-28. The generated per-file index (docstrings, imports) is [FILE_GUIDE.md](FILE_GUIDE.md): regenerate it with `scripts/tools/file_guide …
- **Used by (code):** `tests/unit/test_docs.py`
- **Mentioned in (docs):** `docs/ARCHITECTURE.md`, `docs/FILE_GUIDE.md`, `docs/PROJECT_OVERVIEW.md`

### `docs/DATABASE.md`
**Project database: PostgreSQL**. Long-term choice: plain PostgreSQL with plain-SQL migrations. The same schema and files move to the India server or a self-hosted Supabase without changes.
- **Used by (code):** `configs/database.yaml`, `configs/gateway.yaml`, `db/migrations/0001_initial.sql`, `db/migrations/0005_suppression.sql`, `scripts/ops/db.py`, `scripts/ops/pg_setup.py`, `scripts/ops/suppression.py`, `scripts/real_calls_task.cmd` (+1 more)
- **Mentioned in (docs):** `docs/ARCHITECTURE.md`, `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/GATEWAY.md`, `docs/PROJECT_OVERVIEW.md`, `docs/REAL_CALL_TEST.md`

### `docs/DIALOG_API.md`
**Dialog API: gateway ↔ brain**. The contract lives with the brain, in the Runamarga-LLM repo (the folder next to this one):
- **Used by (code):** `db/migrations/0004_dialog.sql`
- **Mentioned in (docs):** `docs/ARCHITECTURE.md`, `docs/CODE_WALKTHROUGH.md`, `docs/FILE_GUIDE.md`, `docs/GATEWAY.md`, `docs/PROJECT_OVERVIEW.md`, `docs/STT_LIMITATIONS.md`

### `docs/DOCS_STYLE_GUIDE.md`
**Documentation style guide**. How we write the documentation of this repository. (The rules for **transcripts** are a different document:

### `docs/ECHO_OPTIONS.md`
**Echo: why turns merge with our own playback, and what helps (2026-11-25)**. `scripts/bench/echo_options.py` (numbers: `experiments/2026-11-25_echo_options.json`). sv1_D, `configs/service.yaml` unchanged;
- **Used by (code):** `configs/service.yaml`, `src/kanglish_stt/service/frontend.py`, `tests/unit/test_barge_gate.py`
- **Mentioned in (docs):** `docs/ARCHITECTURE.md`, `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/RUNBOOK.md`, `docs/STT_LIMITATIONS.md`, `docs/TESTING.md`

### `docs/FILE_GUIDE.md`
**File guide**. Every live file of the project: what it does, what it uses, who uses it. Part 1 explains the core files simply (hand-written); Part 2 is generated from the files themselves by `scripts/tools/file_guide.py` (re-run it after changes). End-to-end flow: [CODE_WALKTHROUGH.md](CODE_WALKTHROUGH.md). Map: [PROJECT_OVERVIEW.md](PROJECT_OVERVIEW.md).
- **Used by (code):** `scripts/tools/file_guide.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/CODE_WALKTHROUGH.md`, `docs/PROJECT_OVERVIEW.md`, `docs/TESTING.md`

### `docs/FINE_TUNING.md`
**Fine-tuning**. How sv1_D was made from SraVaani-1.0, how to reproduce it, how it compares with its base, and what we tried after it
- **Mentioned in (docs):** `docs/ARCHITECTURE.md`, `docs/CODEBASE_GUIDE.md`

### `docs/GATEWAY.md`
**Call gateway (`src/runamarga_gateway/`)**. The gateway connects a phone call to the STT service and the brain, and plays the agent's reply back. It runs on the
- **Used by (code):** `scripts/bench/gateway_acceptance.py`, `scripts/run/fake_call.py`, `scripts/run/serve_gateway.py`
- **Mentioned in (docs):** `docs/ARCHITECTURE.md`, `docs/CODEBASE_GUIDE.md`, `docs/DATABASE.md`, `docs/DIALOG_API.md`, `docs/FILE_GUIDE.md`, `docs/PROJECT_OVERVIEW.md`, `docs/RELEASE_STT_v1.md`, `docs/STT_LIMITATIONS.md`

### `docs/INTEGRATION_GUIDE.md`
**Integration guide: telephony provider, dialler, TTS**. For the teams that connect the phone line, the dialler and the voice to the Runamarga call gateway. Version 2026-11-25.
- **Used by (code):** `tests/unit/test_integration_guide.py`
- **Mentioned in (docs):** `docs/ARCHITECTURE.md`, `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`

### `docs/LAYOUT_PROPOSAL.md`
**Folder layout: applied 2026-11-19 (owner OK)**. Done as proposed, with the owner's changes: `network_audit` and `audit_batch` stayed scripts (in `tools/` and `data/`; scripts
- **Mentioned in (docs):** `docs/FILE_GUIDE.md`

### `docs/LIVE_DEMO.md`
**Runamarga Live STT (local demo UI)**. ```
- **Used by (code):** `scripts/run/live_demo.py`, `src/kanglish_stt/demo/app.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/PROJECT_OVERVIEW.md`

### `docs/LOAN_QUESTIONNAIRES.md`
**Runamarga Loan Questionnaires (agent script)**. Typed from handwritten notes (3 photos, 26 Oct 2026). Romanized Kanglish as written.
- **Used by (code):** `configs/domain_terms.yaml`, `configs/product_vocab.yaml`, `scripts/data/build_product_vocab.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/RECORDING_SHEET.md`, `docs/STYLE_GUIDE.md`

### `docs/MODELS_AND_LICENCES.md`
**Models, data, noise sources and tools: licences and credits**. Everything the project keeps, 2026-11-19. Files are git-ignored and stay on D:; nothing here is redistributed.
- **Mentioned in (docs):** `docs/FILE_GUIDE.md`, `docs/FINE_TUNING.md`, `docs/RELEASE_STT_v1.md`, `docs/STT_LIMITATIONS.md`

### `docs/NOISE_FRONTEND.md`
**Noise front end study (2026-11-16/17)**. Every layer is behind a `frontend.*` / `endpointer.*` setting (a `frontend:` section in `configs/service.yaml`;
- **Used by (code):** `configs/service.yaml`, `db/migrations/0003_bench_frontend.sql`, `scripts/run/replay_session.py`, `src/kanglish_stt/service/frontend.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/PRODUCTION_ORCHESTRATION.md`, `docs/PROJECT_OVERVIEW.md`, `docs/RELEASE_STT_v1.md`, `docs/RUNBOOK.md`, `docs/STT_API.md`

### `docs/PRODUCTION_ORCHESTRATION.md`
**Production orchestration: our gateway, Pipecat or LiveKit Agents?**. Written 2026-11-24 for the telephony product (8 kHz phone calls, Kannada / English, STT and brain on our own machine).
- **Mentioned in (docs):** `docs/ARCHITECTURE.md`, `docs/FILE_GUIDE.md`

### `docs/PROJECT_OVERVIEW.md`
**Kanglish STT: project overview (as it runs today)**. Snapshot 2026-11-17, layout and next steps updated 2026-11-19. This is the map of the whole STT project (and, in §7, the LLM brain). The current design is in [ARCHITECTURE.md](ARCHITECTURE.md), every file in [CODEBASE_GUIDE.md](CODEBASE_GUIDE.md). The detail lives in the linked docs; history is in
- **Used by (code):** `scripts/tools/file_guide.py`
- **Mentioned in (docs):** `docs/FILE_GUIDE.md`, `docs/LAYOUT_PROPOSAL.md`, `docs/STT_LIMITATIONS.md`

### `docs/REAL_CALL_TEST.md`
**Real-call test: call → STT → flags → review → v2 training data**. Prepares the first test of STT v1 (`sv1_D`, `docs/RELEASE_STT_v1.md`) on real loan calls.
- **Used by (code):** `configs/real_calls.yaml`, `scripts/ops/backup_real_calls.py`, `scripts/ops/real_calls.py`, `scripts/real_calls_task.cmd`, `src/kanglish_stt/realcalls.py`, `src/kanglish_stt/service/app.py`, `src/kanglish_stt/split_guard.py`
- **Mentioned in (docs):** `docs/ARCHITECTURE.md`, `docs/FILE_GUIDE.md`, `docs/GATEWAY.md`, `docs/PROJECT_OVERVIEW.md`, `docs/RELEASE_STT_v1.md`, `docs/STT_API.md`, `docs/STT_LESSONS.md`, `docs/STT_LIMITATIONS.md`

### `docs/RECORDING_SHEET.md`
**Recording Sheet: Kanglish Loan Calls (Batch 1)**. **Purpose:** new consented recordings to build a real test set (target ≥ 1 hour) and more training data.
- **Used by (code):** `scripts/tools/scan_history.py`
- **Mentioned in (docs):** `docs/AMOUNT_RECORDING_SHEET.md`, `docs/FILE_GUIDE.md`, `docs/RELEASE_STT_v1.md`

### `docs/RELEASE_STT_v1.md`
**STT v1: Kanglish telephone speech-to-text (frozen 2026-11-13)**. **STT v1 = `sv1_D` + the adaptive loudness gate at 10 dB + Silero end-of-speech confirmation with the 0.7 s long-pause rule + 5 s resume + AEC through the reference channel (ready, off) + the `lang` field per turn, behind the call gateway** (front end updated 2026-11-17/18, gateway 2026-11-19; release tag `stt-v1.0` on `sv1a-finetune`). Summary: [Rele …
- **Used by (code):** `configs/eval_gate.yaml`, `configs/service.yaml`
- **Mentioned in (docs):** `docs/FILE_GUIDE.md`, `docs/FINE_TUNING.md`, `docs/MODELS_AND_LICENCES.md`, `docs/NOISE_FRONTEND.md`, `docs/PROJECT_OVERVIEW.md`, `docs/REAL_CALL_TEST.md`, `docs/STT_LESSONS.md`, `docs/STT_LIMITATIONS.md` (+1 more)

### `docs/Runamarga_Final_Requirements.md`
**Runamarga Loan Qualification & Voice-Agent Requirements**. **Requirements baseline:** 14 November 2026\
- **Used by (code):** `scripts/tools/scan_history.py`
- **Mentioned in (docs):** `docs/FILE_GUIDE.md`

### `docs/RUNBOOK.md`
**Runbook**. Starting, stopping and checking everything on the project machine, and what to do when something goes wrong. PowerShell,
- **Mentioned in (docs):** `docs/ARCHITECTURE.md`, `docs/FILE_GUIDE.md`

### `docs/STT_API.md`
**STT service: integration contract**. For whoever connects to the STT service: the telephony bridge, the TTS / orchestrator, the live demo. Code:
- **Used by (code):** `configs/service.yaml`, `src/kanglish_stt/service/app.py`, `tests/unit/test_echo_api.py`
- **Mentioned in (docs):** `docs/CODE_WALKTHROUGH.md`, `docs/FILE_GUIDE.md`, `docs/NOISE_FRONTEND.md`, `docs/PROJECT_OVERVIEW.md`, `docs/RELEASE_STT_v1.md`

### `docs/STT_BACKLOG.md`
**STT backlog**. Open items agreed with the owner and not yet done. Remove an item when it ships, and note where it went.
- **Mentioned in (docs):** `docs/FILE_GUIDE.md`

### `docs/STT_LESSONS.md`
**STT fine-tuning: lessons (sv1_E, E2, E3, F)**. Written 2026-11-17, when STT training experiments were stopped. **STT v1 = sv1_D** with the loudness gate at 10 dB
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/FINE_TUNING.md`, `docs/PROJECT_OVERVIEW.md`, `docs/RELEASE_STT_v1.md`, `docs/STT_BACKLOG.md`, `docs/STT_LIMITATIONS.md`

### `docs/STT_LIMITATIONS.md`
**Known limitations, trade-offs and open items (STT + call path)**. Kept up to date with every change to the STT, the gateway or the turn logic. Each row: what is limited, how much it
- **Mentioned in (docs):** `docs/ARCHITECTURE.md`, `docs/FILE_GUIDE.md`, `docs/GATEWAY.md`

### `docs/STYLE_GUIDE.md`
**Kanglish Transcription Style Guide**. **Version 1.0 · 2026-11-02 · Status: APPROVED (pending native-speaker review of §5 examples and §12)**
- **Used by (code):** `configs/domain_terms.yaml`
- **Mentioned in (docs):** `docs/DOCS_STYLE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/RECORDING_SHEET.md`

### `docs/TESTING.md`
**Testing**. Five levels, from seconds to hours. Commands run from the repo folder in PowerShell with `.venv\Scripts\python.exe`.
- **Mentioned in (docs):** `docs/ARCHITECTURE.md`, `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/PROJECT_OVERVIEW.md`

### `docs/TRAINING_SOURCES.md`
**Training-only background sounds: sources, licences, credits**. Downloaded 2026-11-17 with the owner's approval, for sv1_F's background-voice augmentation (`docs/history/plans/sv1_F.md`).
- **Used by (code):** `scripts/data/build_sv1_F_data.py`
- **Mentioned in (docs):** `docs/FILE_GUIDE.md`, `docs/MODELS_AND_LICENCES.md`, `docs/PROJECT_OVERVIEW.md`

### `docs/TURN_LATENCY.md`
**STT ≤ 150 ms: candidates and end of turn (2026-11-13)**. **Goal:** end of speech → usable text, p90 ≤ 150 ms, with ≤ 2% wrong early cuts after cancellation. No model retraining.
- **Used by (code):** `configs/service.yaml`
- **Mentioned in (docs):** `docs/ARCHITECTURE.md`, `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/GATEWAY.md`, `docs/PROJECT_OVERVIEW.md`, `docs/STT_LIMITATIONS.md`, `docs/TESTING.md`

## Demo page (browser)

### `src/kanglish_stt/demo/static/app.js`
Runamarga Live STT: page wiring (microphone, WebSocket, rendering). Logic lives in client.js.
- **Used by (code):** `tests/unit/test_bench.py`, `tests/unit/test_live_demo.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LIVE_DEMO.md`

### `src/kanglish_stt/demo/static/client.js`
Runamarga Live STT: client logic without any DOM (tested in tests.html). Audio framing for /v1/stream and the session state built from the service events (speech_start / partial / final / end).
- **Used by (code):** `src/kanglish_stt/demo/static/app.js`, `src/kanglish_stt/demo/static/tests.js`, `tests/unit/test_live_demo.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LIVE_DEMO.md`

### `src/kanglish_stt/demo/static/tests.js`
Tests of the WebSocket client logic (client.js). Run by tests/unit/test_live_demo.py in headless Chrome, or open /static/tests.html. The page title becomes "TESTS PASS n" or "TESTS FAIL n".
- **Used by (code):** `tests/unit/test_live_demo.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LIVE_DEMO.md`

### `src/kanglish_stt/demo/static/worklet.js`
Microphone capture: hands each 128-sample block (mono, the context's sample rate) to the page.
- **Used by (code):** `src/kanglish_stt/demo/static/app.js`, `tests/unit/test_live_demo.py`
- **Mentioned in (docs):** `docs/CODEBASE_GUIDE.md`, `docs/FILE_GUIDE.md`, `docs/LIVE_DEMO.md`

## Tests

STT: `tests/unit`, `tests/integration` (STT venv: `.venv\Scripts\python.exe -m pytest`). The brain and its tests live in the Runamarga-LLM repo.

- `tests/unit/conftest.py`: Unit tests never call the local LLM server: the gateway tests that load the real brain (configs/gateway.yaml
- `tests/unit/test_audio.py`: –
- `tests/unit/test_autolabel.py`: –
- `tests/unit/test_backtranslit.py`: –
- `tests/unit/test_backtranslit_auto.py`: Back-translit with the data-driven Kannada lexicon (configs/backtranslit.yaml protection: auto).
- `tests/unit/test_backtranslit_natural.py`: Main-pipeline back-translit (natural_kannada=True): colloquial Kannada stays Kannada, English still converts.
- `tests/unit/test_barge_gate.py`: The barge-in gate of the STT front end (frontend.barge_gate, aec_when_measured; docs/ECHO_OPTIONS.md). Synthetic audio, the
- `tests/unit/test_bench.py`: Benchmark: metric maths, slot outcomes, variant determinism, dashboard local-only rules, append-only storage
- `tests/unit/test_cleanup.py`: –
- `tests/unit/test_data_files.py`: Checks on the real generated data. Skipped when data/ isn't present (e.g. a fresh clone).
- `tests/unit/test_docs.py`: The documentation stays true: links resolve, every source file is in the codebase guide, every installed package is in
- `tests/unit/test_echo_api.py`: Echo inputs and resume on the STT WebSocket API (docs/STT_API.md), CPU only, fake recogniser, synthetic audio.
- `tests/unit/test_eval_gate.py`: –
- `tests/unit/test_finetune_cap.py`: –
- `tests/unit/test_gateway.py`: Call gateway (src/runamarga_gateway): codecs, jitter buffer, wire formats, one call end to end with a scripted STT
- `tests/unit/test_gateway_acks.py`: Gateway: acknowledgement clips on ack_ok, the clip folder and its rotation, clause-by-clause playback with `spoken`, the
- `tests/unit/test_gateway_compliance.py`: Gateway: disclosure before any clip, data deletion requests, silence at delete_confirm, the Hindi handoff; with stand-in
- `tests/unit/test_gateway_turns.py`: Gateway: STT events never wait for the brain (cancel, barge-in, ignored results), the silence timeout after a refusal
- `tests/unit/test_integration_guide.py`: docs/INTEGRATION_GUIDE.md against the gateway: its examples are sent to the real code, its numbers are the code's. CPU only.
- `tests/unit/test_labelstudio_config.py`: –
- `tests/unit/test_labelstudio_rules.py`: –
- `tests/unit/test_lang.py`: Per-turn language field (kanglish_stt.lang, on final_candidate / end_of_turn / final).
- `tests/unit/test_live_demo.py`: Runamarga Live STT (kanglish_stt.demo): server, stream fields, local-only rules, save, and the client logic tests
- `tests/unit/test_manifest.py`: –
- `tests/unit/test_mytest_helpers.py`: Pure helpers of the voice test tool (scripts/run/mytest_server.py); the models are not loaded.
- `tests/unit/test_numbers.py`: –
- `tests/unit/test_placefix.py`: –
- `tests/unit/test_prep_timing.py`: Preprocessing must stay well under 50 ms per request (the voice tool once showed 7691 ms on a 33 s clip: PyAV's
- `tests/unit/test_realcalls.py`: Real-call test plumbing (kanglish_stt.realcalls): consent, storage, flags, hold-out, deletion, leakage guard.
- `tests/unit/test_scoring.py`: –
- `tests/unit/test_script_help_safety.py`: Every script must answer -h / --help without doing any work (owner rule 2026-11-19).
- `tests/unit/test_service.py`: Streaming STT service, CPU only: fake recogniser, synthetic audio (tone bursts = speech, faint noise = silence).
- `tests/unit/test_slots.py`: –
- `tests/unit/test_split_guard.py`: –
- `tests/unit/test_spoken.py`: –
- `tests/unit/test_suppression.py`: The suppression list: number hashes, fail-closed checks, the gateway's hooks. A stand-in database, made-up numbers (98765
- `tests/unit/test_transcripts.py`: –
- `tests/unit/test_turn_loss.py`: No spoken words may disappear silently (owner, 2026-11-17: partials shown, then the sentence vanished).
- `tests/unit/test_unitfix.py`: Amount-unit safety net (src/kanglish_stt/unitfix.py): each rule, and no change without a number before.
- `tests/unit/test_vad.py`: –
- `tests/integration/test_realcalls_db.py`: End-to-end real-call storage with SYNTHETIC data only (generated tones, made-up text; no real audio, no real
- `tests/integration/test_suppression_db.py`: The suppression list in the real table (the TEST database, migrated; made-up numbers, a random key per run). Skipped when

