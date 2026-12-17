# Code walkthrough: one audio frame, one customer turn

Follows the code end to end, naming the file and function at each step. Settings are the live ones
(`configs/service.yaml`): sv1_D, 8 kHz telephone audio, candidate turn mode, adaptive loudness gate, Silero
end-of-turn. Per-file reference: [FILE_GUIDE.md](FILE_GUIDE.md). Contracts: [STT_API.md](STT_API.md),
[DIALOG_API.md](DIALOG_API.md).

```
caller ─20 ms PCM16─▶ app.stream ─▶ StreamSession.feed ─10 ms─▶ Endpointer._step ─▶ _turn_step / _end_of_turn
                                                                                       │
             ◀── JSON events ◀── send ◀── final (text, slots, lang) ◀── _final ◀──────┘
                    │
                    └─▶ (orchestrator, Part 3) ─▶ DialogSession.handle ─▶ Manager.decide ─▶ reply / action
```

## A. One 20 ms frame (STT)

| # | What happens | File · function |
|---|---|---|
| 1 | The client (browser / gateway) sends 20 ms of PCM16: 160 samples at 8 kHz, 320 bytes (with `ref=1`: 640 bytes, mic and agent playback interleaved). | client → `src/kanglish_stt/service/app.py` · `stream()` (WebSocket `/v1/stream`) |
| 2 | Bytes → float samples in [-1, 1]; with `ref=1` split into mic and reference. Recorded if a recorder is on. | `service/pipeline.py` · `pcm16_to_float()`; `realcalls.CallRecorder.add_audio`, `service/debug_record.py` · `DebugRecorder.add_audio` |
| 3 | The frame goes to this call's session, off the event loop (`asyncio.to_thread`) so model calls never block other calls. | `app.py` · `stream()` → `StreamSession.feed(samples, ref)` |
| 4 | Echo cancellation, only when `frontend.echo` is `aec`: WebRTC AEC3 removes the agent's voice using the playback reference (`scripts/run/aec_worker.py` in `.venv-ns`). | `service/frontend.py` · `StreamAEC.process()` → `NSWorker.process("aec_stream")` |
| 5 | The frame is cut into 10 ms hops (80 samples); each hop goes to the endpointer. | `pipeline.py` · `StreamSession.feed()` (candidate mode loop) |
| 6 | The endpointer frames 25 ms windows every 10 ms and computes the level in dB. | `service/endpointer.py` · `Endpointer.feed()` |
| 7 | **Speech or not:** start by energy (10 dB over the adaptive noise floor, 3 frames in a row; the 0.2 s before the start is kept so the first word is not clipped). Inside a turn, Silero VAD must also hear speech before a pause counts (trusted only if it has been hearing this speaker, or the "turn" is background-level), and a speaker-relative long-pause rule ends a turn filled with line noise. | `endpointer.py` · `_step()`, `_silero_feed()`, `_trust_silero()` |
| 8 | The turn so far is kept (`utt`); a turn closes after 0.45 s of silence (0.7 s if only Silero hears the pause), after a 0.7 s long pause, or at 8 s. Trailing silence is trimmed, never a soft last word. | `endpointer.py` · `_close()` → `Segment` (reason silence / long_pause); `_cut()` (max_length) |
| 9 | Partials: every 0.2 s of speech the turn so far is decoded and sent. | `pipeline.py` · `_speech_and_partials()` → `partial` |
| 10 | Turn logic at a pause: after ~40 ms of silence the turn so far is decoded speculatively (and the loudness gate checked); at 100 ms it becomes `final_candidate`. If speech resumes: `candidate_cancelled` (the words stay in the same turn). | `pipeline.py` · `_turn_step()`, `_speculate()` |
| 11 | A click shorter than 0.25 s that opened a turn is closed with `turn_discarded` "too short". | `pipeline.py` · `_too_short()` |

## B. One customer turn (STT → events)

| # | What happens | File · function |
|---|---|---|
| 1 | The endpointer returns the turn's `Segment` (step A8). | `pipeline.py` · `StreamSession.feed()` → `_end_of_turn(seg, reason)` |
| 2 | If the speculative text still covers the whole turn it is reused (no second decode); a max-length cut or sound after the speculation decodes the segment again. | `pipeline.py` · `_end_of_turn()` |
| 3 | **Resample** 8 kHz → 16 kHz for the model. | `pipeline.py` · `StreamSession._to16k()` → `src/kanglish_stt/audio.py` · `to_clean16k()` |
| 4 | **Decode** with sv1_D: NeMo TDT, fp32, CUDA-graph greedy decoding (one model call at a time, serialised by the app's lock). | `service/recognizers.py` · `NemoRecognizer.transcribe()` → `models/sravaani1_nemo.py` · `SraVaani1Nemo.transcribe_detailed()` |
| 5 | **Loudness gate:** the turn's speech level vs the caller's level (median of their recent turns). Far quieter = background → `turn_discarded` with the words heard and the levels (shown greyed in the demo). | `pipeline.py` · `_check()` → `frontend.py` · `CallerProfile.check()`; `_discard()` |
| 6 | **Clean-up:** place names → amount units after a number → back-transliteration (English in Latin, real Kannada kept). Empty after clean-up → `turn_discarded` "no words". | `pipeline.py` · `Postprocessor.__call__()` → `placefix.correct()`, `unitfix.fix_units()`, `backtranslit.BackTransliterator.convert()` |
| 7 | **Level and language** of the turn: `level_db`, `lang` (kn / en / kn-en / other), `other_script`. | `pipeline.py` · `_level()`; `lang.py` · `turn_language()` |
| 8 | **Slots and review flags** (demo / real calls): amount, loan type, purpose, yes/no, want, place, phone; flags such as `ambiguous_amount`. | `pipeline.py` · `_add_slots()` → `slots.SLOTS` (`slots.amount_info`, `numbers.normalise_numbers`), `realcalls.flag_turns()` |
| 9 | The gate learns: the first accepted turn enrols the caller, later turns update the median. | `pipeline.py` · `_final()` → `CallerProfile.enrol()` / `accepted()` |
| 10 | Events out: `end_of_turn` then `final` (text, raw, confidence, latency, level, language, slots); a joined `final` when a short pause split one sentence. | `pipeline.py` · `_final()`, `_join()`; `app.py` · `stream()` → `send()` (`ws.send_json`) |
| 11 | Storage: a consented real call is stored (files or PostgreSQL); the demo saves a session only on "Save"; the bench stores append-only rows. | `realcalls.CallRecorder`; `demo/app.py` · `save_session()`; `bench/store.py` |

## C. The same turn in the brain (dialog)

The orchestrator (the gateway, Part 3) turns STT events into Dialog API messages: `final_candidate` → `turn`,
`candidate_cancelled` → `cancel`, `end_of_turn` + `final` → `commit`.

| # | What happens | File · function |
|---|---|---|
| 1 | A `turn` arrives; the decision is made on a **copy** of the call state (speculative); `cancel` drops it; `commit` applies and stores it and only then sends actions. | `runamarga_brain/dialog.py` · `DialogSession.handle()` |
| 2 | Input guard: `lang: other` / another script → the fixed sentence "Manager will connect to you shortly." + `handoff`; empty text → ask to repeat. | `manager.py` · `Manager.decide()` |
| 3 | Consent (if not given at start), then intents from cue words: do not call, not interested, human, busy / callback, rate, fee / approval / lender / office, small talk, repeat. | `manager.py` · `decide()`, `_cue()`; cues in `configs/brain/dialog.yaml` |
| 4 | A pending yes / no confirmation of a key amount is resolved ("ಇಲ್ಲ, ಆರು ಲಕ್ಷ" = a correction). | `manager.py` · `decide()` (pending_confirm) |
| 5 | **Extraction:** the turn is split into clauses; amounts read by the STT parser (`slots.amount_info`: corrections, ambiguity), fields chosen by cue words or the question just asked; unclear / negated / annual / ambiguous numbers are flagged, never filled. | `extract.py` · `Extractor.extract()`, `_clause_amounts()`, `_categoricals()`, `_numbers_other()` |
| 6 | **State:** field values, confidence, confirmed flag, ask / unclear counts, history events. | `manager.py` · `_apply()`, `_set()`, `_unclear()`; `state.py` · `CallState` |
| 7 | **Next step:** confirm a key amount once, or the next question (product order; never an answered field), or, with nothing left to ask, the policy result. | `manager.py` · `_next()` → `tools.get_next_question()`, `tools.evaluate_policy()` |
| 8 | **Policy:** FOIR / available EMI, business bands, LTV, risk flags → one of the five statuses + documents. | `policy.py` · `Policy.evaluate()`; rules in `configs/policy/policy_v1.yaml` |
| 9 | **Reply / action:** a template in the caller's language (the LLM rephrases at CP5, never adds facts); actions `handoff`, `end_call`, `schedule_callback`, `screening_result`. | `manager.py` · `_say()`, `_finish()`; `tools.py` |
| 10 | **Storage** on commit: `dialog_calls`, `dialog_fields`, `dialog_asked` and the append-only `dialog_turns`, `dialog_field_history`, `dialog_tool_calls`. | `state.py` · `PgStore.save()`; `db/migrations/0004_dialog.sql` |

## Timing (dev hardware, RTX 3050)

- STT: usable text (`final_candidate`) about 100-125 ms after the caller stops (p90, one real-time stream); the turn
  ends (`end_of_turn`) about 450-500 ms after.
- Brain (CP3, no LLM): a decision is a few milliseconds. End-to-end timings with a fake call: Part 3 (gateway).
