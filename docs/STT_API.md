# STT service: integration contract

For whoever connects to the STT service: the telephony bridge, the TTS / orchestrator, the live demo. Code:
`src/kanglish_stt/service/app.py` (WebSocket), `pipeline.py` (events), `frontend.py` (echo, resume). Settings:
`configs/service.yaml`. The service listens on **127.0.0.1:8091 only** (put an authenticated proxy in front before
anything else reaches it).

## One WebSocket per call side

```
ws://127.0.0.1:8091/v1/stream?sample_rate=8000[&slots=1][&ref=1][&resume=<token>][&partials=0][&call_id=..&side=..&consent=yes&ai_disclosed=yes&customer_ref=..]
```

| Parameter | Meaning |
|---|---|
| `sample_rate` | 8000 (phone) or 16000. Anything else: `error`, connection closed. |
| `slots=1` | every `final` also carries `slots`, `flags`, `slots_ms` (amount, loan type, want, place, phone, ...). |
| `ref=1` | binary frames carry **two channels**: caller mic + agent playback (see *Echo inputs*). Default 0: mic only. |
| `resume=<token>` | continue the session of a connection that dropped (see *Reconnect*). |
| `partials=0` | no `partial` events on this stream, whatever `partial_interval` says. Each partial decodes the whole turn so far inside the stream's path; the call gateway uses none and always sends `partials=0` (a 6.7 s turn fell 3.2 s behind real time on a busy GPU, 2026-12-01). Default 1: as configured. |
| `call_id`, `side`, `consent`, `ai_disclosed`, `customer_ref` | real-call recording (`docs/REAL_CALL_TEST.md`): stored only with `consent=yes` and recording enabled. |

## Client → server

| Message | Content |
|---|---|
| binary | PCM16 little-endian at `sample_rate`. Mono, or with `ref=1` interleaved stereo: sample 0 = mic, sample 1 = agent playback, ... (whole pairs; an odd sample count is an `error`). Send 20 ms frames in real time. |
| text `end` | the call side is over: the open turn is flushed, then `end` is sent and the socket closes. |
| text `{"type": "agent_speaking", "on": true}` / `false` | the agent's audio has started / stopped playing to the caller. |

Any other JSON text gets `{"type": "error", "message": "unknown control message"}`; the stream continues.

## Server → client (JSON)

| Event | When | Main fields |
|---|---|---|
| `ready` | on connect | `model`, `sample_rate`, `recording`; with resume on: `resume_token`, `resumed` |
| `speech_start` | a turn starts | `utterance`, `start` (stream seconds) |
| `partial` | every `partial_interval` s of speech | `utterance`, `text`, `audio_seconds` |
| `final_candidate` | 100 ms of silence: usable text (STT p90 ≈ 100 ms) | `utterance`, `text`, `raw`, `confidence`, `low_confidence_words`, `stt_latency_ms`, **language** |
| `candidate_cancelled` | the caller went on speaking: discard the candidate | `utterance` |
| `end_of_turn` | the turn ended: 450 ms of silence, a 0.7 s long pause, the max-length cut, or stream end | `utterance`, `reason` (`silence` / `long_pause` / `max_length` / `stream_end`), `silence_ms`, `eot_latency_ms`, **language** (of the final that follows) |
| `final` | the turn's text (follows `end_of_turn`) | `utterance`, `start`, `end`, `text`, `raw`, `confidence`, `low_confidence_words`, `forced_cut`, `model_ms`, `post_ms`, `stt_latency_ms`, `eot_latency_ms`, `model`, `level_db`, `merged_pauses`, **language** (+ slots with `slots=1`) |
| `final` with `joined: true` | turns split by a short pause, joined | `utterances`, `start`, `end`, `text`, `raw`, **language** |
| `turn_discarded` | a turn was dropped (no words, or a front-end layer). **Show it, don't delete it:** clients keep the turn visible with the reason (the words were already on screen as partials). | `utterance`, `reason` (`quieter than the caller` / `not the caller's voice` / `no words` / `too short`), `text` (the words heard), `level_db`, `caller_db`, `gate_db`, `margin_db`, `start`, `end` |
| `recording` | real-call storage refused | `stored: false`, `reason` |
| `error` | bad parameter / frame / control message | `message` |
| `end` | after the client's `end` | `utterances` |

Act on `final_candidate` for speed (start the reply), cancel on `candidate_cancelled`, and commit on `final`.

### Language fields (2026-11-18)

On `final_candidate`, `end_of_turn` and `final`, from the scripts of the turn's letters (`kanglish_stt/lang.py`;
no word lists). The text is post-processed, so English words are in Latin script and Kannada in Kannada script.

| Field | Values |
|---|---|
| `lang` | `kn` · `en` · `kn-en` (the turn has a Kannada word and an English word) · `other` (most letters in another script) |
| `lang_confidence` | 0-1: share of the turn's letters that support `lang` (`kn-en`: Kannada + Latin letters); 0 when the text has no letters |
| `lang_shares` | `{"kn": .., "en": .., "other": ..}` letter shares |
| `other_script` | Unicode name of the most frequent other script (`Devanagari`, `Tamil`, `Bengali`, ...) if any letter of one appears, else `null` |

Example: `"ನಂಗೆ two lakh loan ಬೇಕು"` → `lang: "kn-en"`, `lang_confidence: 1.0`, `lang_shares: {"kn": 0.42, "en": 0.58, "other": 0.0}`,
`other_script: null`. A word counts for the script of most of its letters (`loanಗೆ` = an English word with a Kannada
suffix). sv1_D writes only Kannada and Latin, so `other` / `other_script` mostly flag a model slip or a caller
speaking another language (the agent may switch or ask).

## Echo inputs: what the TTS / orchestrator must send

Without them, the agent's own voice coming back through the caller's phone is taken as caller speech and merges into
the caller's turn (bench: 100 / 100 barge-ins merged; barge-in WER 55.7%). Two inputs, the first is the plan:

1. **Playback reference (for AEC, the plan).** Open the socket with `ref=1` and send, in every frame, the caller's mic
   samples interleaved with **exactly the samples the agent is playing to the caller at that moment**: same sample
   rate, same clock, zeros when the agent is silent. The service cancels the echo (WebRTC AEC3, 8 kHz, ~0.2 ms CPU
   per 20 ms, no added delay) before turn detection. Bench (delayed echo path): barge-in WER 45.9% → 29.7%.
   Requirements: the reference must not run ahead of the mic by more than the echo canceller's search range
   (keep the two within ~100 ms; send them from the same audio thread). 8 kHz streams only.
2. **`agent_speaking` flag (fallback, when the playback samples are not available).** Send
   `{"type": "agent_speaking", "on": true}` when the agent's audio starts playing and `false` when it stops. While on,
   speech must be clearly louder than the learned echo level to open a turn, so a real barge-in still gets through.

Both are **off** in `configs/service.yaml` (`frontend.echo: none`) until the orchestrator sends them; the inputs are
accepted and ignored until then. To switch on: `frontend.echo: aec` (reference) or `gate` (flag).
Results: `docs/NOISE_FRONTEND.md`.

## Reconnect

`frontend.resume_s: 5` (on). Every `ready` carries a `resume_token`. If the socket drops without `end`, the session,
including the turn in progress, is kept for 5 s. Reconnect with `&resume=<token>`: `ready` says `resumed: true` and
the stream continues as if it had not dropped (same utterance numbers; send the audio from where the old connection
stopped). After 5 s, or with an unknown token, a new session starts (`resumed: false`). Bench: sentences lost at a
drop 30 / 30 → 0 / 30.

## Other endpoints

- `GET /health`: model, version, device, config.
- `POST /v1/transcribe?filename=x.wav`: a whole recording → utterances (offline, same pipeline).
