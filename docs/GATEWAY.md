# Call gateway (`src/runamarga_gateway/`)

The gateway connects a phone call to the STT service and the brain, and plays the agent's reply back. It runs on the
same PC as the STT service, on `127.0.0.1` by default. TTS is a **mock** (a speech-like tone whose length follows the
reply text) until a real TTS is chosen.

```
phone / provider / Asterisk
   │  (a) telephony WebSocket: JSON + base64 G.711, 8 kHz         ws://127.0.0.1:8093/v1/media?dialect=twilio|exotel|plivo
   │  (b1) Asterisk AudioSocket: TCP, signed linear 16-bit 8 kHz  127.0.0.1:8094
   │  (b2) Asterisk ExternalMedia RTP: UDP, PCMU / PCMA           127.0.0.1:8095
   ▼
jitter buffer (60 ms, loss concealment) ──► one 20 ms clock per call ──► STT service ws /v1/stream?ref=1
                                                │                        (caller mic + agent playback, stereo)
                                                │◄── events: speech_start, final_candidate, candidate_cancelled,
                                                │             end_of_turn, final, turn_discarded
                                                ▼
                               brain (Dialog API, docs/DIALOG_API.md): turn (speculative) / cancel / commit
                                                ▼
                               reply text ──► mock TTS ──► encoded 20 ms frames back to the phone
```

## Run it

Start the STT service first (it holds the GPU), then the gateway. Both are local only.

```
.venv\Scripts\python.exe -X utf8 scripts\run\serve_stt.py                       # 8091, wait for /health
.venv\Scripts\python.exe -X utf8 scripts\run\serve_gateway.py --brain dialog     # 8093 / 8094 / 8095
.venv\Scripts\python.exe -X utf8 scripts\run\fake_call.py --transport ws         # a synthetic call, prints timings
```

| Option (`serve_gateway.py`) | Default | Meaning |
|---|---|---|
| `--host` | `127.0.0.1` | give a LAN address only on a trusted network: there is **no authentication** yet |
| `--port` / `--audiosocket-port` / `--rtp-port` | 8093 / 8094 / 8095 | `0` turns AudioSocket or RTP off (in `GatewayConfig`) |
| `--stt-url` | `ws://127.0.0.1:8091/v1/stream` | the STT service |
| `--brain` | `auto` | `dialog` = `runamarga_brain.dialog` from the Runamarga-LLM repo (`configs/gateway.yaml` `brain_src`, or env `RUNAMARGA_BRAIN_SRC`), `echo` = repeats the caller, `auto` = dialog if importable, else echo |
| `--jitter-frames` | 3 | jitter-buffer depth in 20 ms frames (60 ms) |

`fake_call.py` options: `--transport ws|rtp|audiosocket`, `--dialect twilio|exotel|plivo`, `--codec ulaw|alaw`,
`--clip x.wav` (default: a clip from `test_new_speakers`), `--jitter-ms 30` (each packet delayed by U(0, 30 ms), so
packets arrive out of order), `--loss 0.02`, `--barge-in` (speaks again during the reply and reports how fast the
agent stops), `--json` (full timeline). Fake calls are marked `synthetic`: never stored as real calls.

HTTP: `GET /health`, `POST /v1/calls/meta`, `GET /v1/calls/{call_id}/timeline` (per turn: candidate, final, brain
reply and first agent audio times; jitter-buffer counts; actions). The last 200 calls are kept in memory only.

## Connecting a real provider later

**Telephony WebSocket (Twilio-style media streams; Exotel and Plivo dialects).** Point the provider's "stream" /
"voicebot" URL at `wss://<public host>/v1/media?dialect=<provider>`. This needs a TLS reverse proxy in front of the
gateway (the gateway itself speaks plain `ws://`) and authentication, which do not exist yet: **do not expose the
gateway to the internet as it is.** The gateway expects:

- `start` with `mediaFormat` 8 kHz `audio/x-mulaw` or `audio/x-alaw` (anything else is refused with an `error`
  event), `streamSid`, `callSid`, and the call metadata in `customParameters` (below);
- `media` events with base64 audio; frames are ordered by `media.timestamp` (ms from the stream start), else by
  `sequenceNumber` / `chunk`, so reordering and gaps are handled;
- `stop` ends the call.

It sends back `media` (Twilio / Exotel) or `playAudio` (Plivo) with the agent's audio, `clear` / `clearAudio` on
barge-in, and a `mark` named `runamarga_hangup` when the agent ends the call (the provider-side hang-up has to be
done by the provider's call-control API: not wired yet).

**Asterisk AudioSocket.** Dialplan: `AudioSocket(<uuid>,127.0.0.1:8094)`. Before the call reaches it, POST its
metadata to `/v1/calls/meta` with `call_id` = that UUID (AudioSocket carries no metadata). Audio is signed linear
16-bit 8 kHz in both directions; the agent ending the call sends an AudioSocket hang-up frame.

**Asterisk ExternalMedia (RTP).** ARI `externalMedia` with `external_host=127.0.0.1:8095`, `format=ulaw` (or
`alaw`). POST the metadata with `rtp_ssrc` (the SSRC Asterisk will use) to `/v1/calls/meta`. Calls are told apart by
source address + SSRC; a call ends after 3 s without caller packets. The agent's audio goes back to the sender's
address as RTP with its own SSRC.

## Call metadata

| Field | Values | Effect |
|---|---|---|
| `call_id` | provider id or UUID | key for the timeline and the brain session |
| `consent` | `given` / `unknown` / `refused` | passed to the brain's `start`; the STT service stores a call only when consent is `given` and the call is not synthetic (`docs/REAL_CALL_TEST.md`) |
| `ai_disclosed` | true / false | passed to the brain and the STT service |
| `synthetic` | true / false | test call: never stored as a real call |
| `lang` | e.g. `kn-en` | hint passed to the brain; the STT reports its own `lang` per turn |
| `direction` | `outbound` / `inbound` | outbound: checked against the suppression list before anything is said |
| `number` (or `number_hash`) | the customer's number | hashed at once, for the suppression list only; not kept, not passed to the brain or the STT |
| `honorific` | `sir` / `madam` (case and spaces ignored) | from the lead data, passed to the brain's `start`; anything else counts as unknown and is not sent (never guessed) |

## Codecs and timing

- G.711 μ-law and A-law (tables in `codecs.py`), signed linear 16-bit for AudioSocket; 8 kHz, 20 ms frames
  (160 samples) everywhere. The STT service upsamples to 16 kHz internally.
- One 20 ms clock per call drives both directions, so the echo reference sent to the STT is exactly what the caller
  hears. The STT socket is opened with `ref=1` (stereo: caller, agent playback). Echo cancellation runs only when the
  service has `frontend.echo: aec` (`configs/service.yaml`, off in STT v1 until a real TTS is in use); the
  `agent_speaking` flag is always sent.
- Jitter buffer: playout starts after 3 frames; a missing frame is replaced once by the last frame at half level, then
  silence; late and duplicate frames are dropped; counts are in the timeline. Catch-up (2026-11-25): after a burst (a slow
  call start, a network stall) the extra frames go to the STT faster than real time until the delay is normal again
  (`caught_up`); before, the caller's audio stayed late for the whole call (about 1 s when the brain warmed its LLM at `start`).

## Turn flow and barge-in

- `final_candidate` (100 ms pause): `turn` to the brain at once; its **speculative** reply and the reply's speech
  (mock TTS) are prepared, never played. `candidate_cancelled` / `turn_discarded` / an empty final cancel it.
- Acknowledgement clip (2026-11-24): at the candidate the brain is asked `ack_check` beside the running `turn` (its rules
  alone, ~2 ms, never behind an LLM call). A clip plays when **all** of this holds, `ack_wait_ms` (150) after the candidate
  (a Windows timer is exact to about 16 ms):
  `ack_ok` says yes and `reply_end.ack` has not said no; the reply is not being played, nor about to be; nothing is on the
  line; the caller has not gone on; the final has not brought other words; the agent's last sound was not a clip. A brain
  that does not answer `ack_check` decides with `reply_end.ack`, as before. `candidate_cancelled` / `turn_discarded` /
  new speech stop the clip (`clear`). The timeline counts `acks`: played / stopped / not_allowed / twice / busy / ready /
  cancelled (the caller went on during the wait).
- "The reply is not ready" means **not being played**: a prepared reply still waits for the end of the turn (~350 ms after
  the candidate), and without a clip the caller hears nothing until then. `ack_skip_prepared: true` is the other reading (no
  clip when the reply is prepared; with a rules-only brain that is nearly always). A clip that is still playing when the turn
  ends delays the reply by its rest: 150 ms + a 300 ms clip against 350 ms is about 100 ms; 200 ms clips cost nothing.
- Clips (`clips.py`): recordings in the agent's voice, no TTS at call time. `configs/gateway.yaml` `ack_clips` = a folder
  with `clips.yaml` (id, lang `kn` / `en`, text, file, optional `hon`) and 8 kHz mono 16-bit WAV files of 0.2–0.4 s; at least
  6 neutral clips per language; a bad folder is refused at start. Rotation per call: the least recently played clip that
  may be said, never the same clip or word twice in a row. **Until recordings exist the clips are PLACEHOLDER tones**
  (ids `PLACEHOLDER-…`; `/health` and the timeline say `placeholder: true`; a line at start).
- No honorific in the clip unless the brain gives it: "ಸರಿ sir" / "Okay madam" only when the same answer (`ack_ok`, or
  `reply_end` of an older brain) carries `hon`, exactly `sir` or `madam`; never guessed, kept from an earlier turn or read out
  of the reply's words. A clip whose text says an honorific must declare it. The lead's `honorific` goes to the brain in
  `start`, and the brain (Runamarga-LLM `ea49ad1` and later) sends it back as `hon`; without lead data every clip is neutral.
- Early commit: when the speculative reply says `commit_early` (DIALOG_API.md), the gateway commits at the candidate
  and plays the prepared reply at once (no ack, no 450 ms wait); that turn's end_of_turn / final are ignored. If the
  caller goes on (`candidate_cancelled`), the reply stops like a barge-in and the rest of the utterance becomes a new
  turn (`u<n>.<part>`, its text without the words already committed). Timeline: `early` (committed / resumed).
- `end_of_turn` + `final` (sent back to back by the STT): `commit`; the prepared speech plays at the next 20 ms tick
  (the brain's fresh reply instead if the final text differs). Only now are actions recorded; `end_call`, `handoff`,
  `schedule_callback` and `screening_result` hang up after the reply has played. A `joined` final (turns joined
  after a short pause) is not committed again.
- The brain is warmed up at gateway start (throwaway synthetic session, speculative turns only): its cold first turn
  took ~385 ms and stalled the first call's audio clock. The timeline counts speculative replies (`speculative`:
  replies / cancelled / used / replaced).
- Barge-in: `speech_start` from the STT while the agent is playing stops playback at once, sends `clear` to the
  provider and turns `agent_speaking` off.
- STT events never wait for the brain (2026-11-24): candidates and commits go through one queue (one brain call at a
  time, in order); barge-in and cancel act at once. A candidate cancelled while queued is never sent; one cancelled
  while the brain works has its result ignored (no reply, no ack, no early commit) and the brain gets its `cancel`
  right after. A reply that becomes ready after the caller has started to speak again is not played, unless that
  speech turns out to be no words.
- Abort (on since 2026-11-24, Runamarga-LLM `66deca9`): with `configs/gateway.yaml` `brain_abort` = the brain's message type, cancelling a candidate
  whose `turn` is still running (also: a newer candidate of the same turn, a hang-up, speech while the empty turn after a
  refusal confirmation is decided) sends it at once, past the queue, with `turn_id` and `attempt` (also on `turn` then). A
  `commit` is never aborted: a barge-in while a finished turn is decided only keeps its reply from being played. Without it
  the next candidate waits for the cancelled call to end (`turn_wait_ms`). Timeline: `aborts`. Measured with the real brain
  and a fake slow chat server (CPU, 300 ms limit; the caller goes on 80 ms after the candidate; p50 of 12): next candidate at
  once 543 -> 314 ms until its reply is prepared, 100 ms later 453 -> 305 ms (waiting 235 / 141 -> 0 ms); rules only: 4-5 ms
  either way (nothing is running any more).
- Spoken (2026-11-24): a reply is played clause by clause (`speech.py`, also the interface for a streaming TTS: `speak(text)`
  returns an open `Speech` that gets its clauses as they are synthesized; a gap is not the end; a cut cancels it). After
  every committed reply the brain gets `spoken`: the whole clauses sent to the phone and `complete`; at a barge-in or a hang-up
  the part that was played, `""` for a reply that was not played. It is sent before the caller's next `turn`. A clause counts
  when its last frame has been sent: the provider's own buffer is not seen (its `mark` events are not read yet). Timeline:
  `spoken` (all / part / nothing), also per turn.
  Timeline: `speculative` also counts `ignored` and `unplayed`.
- Disclosure (2026-11-25): the caller may interrupt it. `spoken` (turn_id `start`) tells the brain which whole clauses were heard,
  before the caller's words reach it; the brain repeats a short disclosure before it collects anything. No clip in a call until a
  reply with a disclosure (segment `disclosure...`) or the `consent` notice has been played to its end, the first one or the
  repetition. No clip either before the fixed answers (`answer_ai`, `answer_approval`, `answer_duration`), the deletion
  sentences, refusals and handoffs (`NO_CLIP_BEFORE` in `call.py`), also if the brain's `ack` said yes.
- Deletion request (2026-11-25): action `data_deletion_request` (also as the answer to `end`, when the caller hung up at the
  confirmation) ends the call after the reply and counts as do-not-call; so does `end_call` with that reason. The gateway
  deletes nothing: it writes one line (call id, action, `confirmed`, `do_not_call`; no words of the call) to
  `actions_log` (`configs/gateway.yaml`, `logs/gateway_actions.jsonl`, git-ignored). Do-not-call ends are logged the same way.
  Timeline: `do_not_call`, `data_deletion`.
- Suppression list (2026-11-25, `suppression: true`, [DATABASE.md](DATABASE.md)): each such line also goes into the PostgreSQL table
  `suppression_list` (number hash, reason, time), from a thread of its own; the file is the spool: what had not reached the table
  is written at the next start, and its number is blocked meanwhile. Before a call: the dialler asks `POST /v1/outbound/check
  {"number"}` -> `{"allowed", "why"}`; the gateway asks again when the call arrives (`direction: outbound`, or any call with a
  number that is not `inbound`) and hangs up without a word (`refused` in the timeline; RTP: silence, it cannot hang up).
  **Fails closed:** no key, another key, no database, no readable number = not allowed. The number is hashed when it
  comes in and kept nowhere. A request of a call that came without a number waits for a person
  (`scripts/ops/suppression.py unresolved` / `add`).
- Hindi (2026-11-25): `reply_end.lang` (only `hi`, on the Hindi handoff sentence) goes to the TTS. A TTS names its voices in
  `langs`; without that voice nothing is said, `no_voice` is logged, the brain gets `spoken` with nothing heard, and the call is
  handed off at once (the mock has `kn` and `en`). Timeline: `no_voice` per turn.
- Silence after a refusal or deletion confirmation (2026-11-24; `delete_confirm` 2026-11-25): once a committed reply with the segment `refusal_confirm` or `delete_confirm` has
  been played, `refusal_silence_s` (`configs/gateway.yaml`, 6 s) without speech sends an empty `turn` and its `commit`; the
  brain answers with the closing and `end_call` (`do_not_call` / `data_deletion_request`). Speech before that is an ordinary turn; noise
  (`turn_discarded`, an empty final) starts the count again; an utterance that no event ends is bounded (10 s more).
  Timeline: `refusal_timeouts`.

## Fake-call timings (2026-11-19, re-run after the speculative path and the brain warm-up)

STT service (sv1_D, STT v1 settings) + gateway (`--brain dialog`) + `fake_call.py`, one call at a time, 10 calls per
transport over the same 10 `test_new_speakers` clips (2–6 s) and seeds as the first run. Milliseconds after the caller
stops speaking (the clip's last frame above 10% of its peak level, as sent by the phone). p50 / p90, all 30 completed.

| Transport | Network | STT candidate | First (speculative) reply | STT final = commit | First mock-TTS audio |
|---|---|---|---|---|---|
| (a) WebSocket, μ-law 8 kHz (Twilio dialect) | jitter U(0, 30 ms), 2% loss | 362 / 417 | 363 / 417 | 787 / 932 | **822 / 958** |
| (b2) Asterisk RTP, μ-law | jitter U(0, 30 ms), 2% loss | 343 / 401 | 345 / 402 | 887 / 926 | **903 / 947** |
| (b1) Asterisk AudioSocket, slin16 | TCP (in order, no loss), send jitter U(0, 30 ms) | 341 / 410 | 341 / 414 | 758 / 942 | **790 / 975** |
| all 30 | | 347 / 416 | 347 / 417 | 848 / 942 | **881 / 974** |

First run (before): candidate 339 / 425, 341 / 389, 337 / 387; first audio 922 / 1101, 816 / 937, 735 / 957.
Speculative replies: 37, of which 7 cancelled (19%; the caller went on after a 100 ms pause), 28 played as prepared,
2 replaced by a fresh reply (final text differed). The final and first-audio times move ±50–100 ms between runs on
the same clips (the Silero end-confirmation / 0.7 s rule decide per run); the candidate does not.

**Why the candidate is ~340 ms here and ~100 ms in the live demo** (offline replay of the same clips through the
service's endpointer, CPU; `stt_candidate_latency_ms` from the service is 100 ms on all 30 calls, as in the demo):

| Part | ms (p50) |
|---|---|
| Measurement point: the clip's soft last sound between the phone's "stopped" mark (10% of peak) and the endpointer's end of speech (Silero / energy) | ~180 |
| Candidate rule (100 ms pause; the speculative decode, started at 40 ms, is done by then) | 100 |
| Gateway path: jitter buffer pre-fill (3 × 20 ms), network jitter U(0, 30), 20 ms clock phase, WebSocket to the STT | ~60 |
| μ-law decode, 8 vs 16 kHz, 20 vs 10 ms frames, long-pause rule | 0–10 each (no change) |

Silero's end-confirmation makes the candidate **earlier** (energy only: p90 758 ms vs 338 ms). The jitter buffer
stays at 3 frames: 2 would make frames late under 30 ms jitter (concealment, worse STT). Nothing in the STT front end
was changed (frozen `stt-v1.0`). The brain's cold first turn (~385 ms; place names import `wordfreq` on first use,
~260 ms) stalled the call's audio clock; the gateway now warms the brain at start.

- Not included: real TTS time to first audio, and the provider's own network path. With a real TTS the speculative
  reply's speech is synthesized at the candidate, ~450 ms before commit, so its time to first byte is hidden.
- Drivers kept outside the repo.

## Acknowledgement: timings and trade-off (2026-11-19, before ack_check and the 150 ms wait; not measured again yet)

Same 30 fake calls (clips, seeds, transports as above), measured from the **true end of speech**: the end of the last
32 ms Silero window with p >= 0.5 on the clean clip (before G.711 and the network; no human labels). That end is
146 ms (p50) after the old 10%-of-peak mark. p50 / p90, ms:

| | All 30 | WebSocket | RTP | AudioSocket |
|---|---|---|---|---|
| STT candidate | 188 / 253 | 213 / 255 | 176 / 215 | 168 / 248 |
| First ack audio at the phone (24 calls with an ack at the turn end) | **231 / 264** | | | |
| First full-reply audio at the phone | **667 / 811** | 693 / 839 | 667 / 816 | 646 / 798 |

Acks: 30 played; 6 were cut because the caller went on after a mid-sentence 100 ms pause (clips 6 and 8 on every
transport); in those 6 calls the turn's real end then got no ack (never twice in a row). None were suppressed by the
brain (no caller questions in these clips). Speculative replies: 36, 6 cancelled.

**Trade-off.** The caller hears the agent ~230 ms after they stop instead of ~670 ms, so the line does not sound dead
while the turn end is confirmed (450 ms rule). The cost: the ack is played on a guess. A 100 ms pause is not
always the end: 6 of 30 calls (20%) heard a cut "ಹ್ಞೂ" over their own speech, and a person on a phone line may take
that as being interrupted. A wrong ack is short and stopped (no words are lost: the STT keeps the turn), but it is
audible. The ack also does not answer anything, so it must never stand in front of a direct answer (brain flag) and
must not repeat (one per agent turn).

**Later path: a smarter end of turn trained on real calls.** The ack and the full reply both wait on the same guess:
"has the caller finished?" Today that is a fixed 100 ms pause (candidate) and 450 ms / Silero / 0.7 s rules (end).
The learned turn detector (text + energy + pitch cues; removed from the service 2026-11-21) was tried on role-play data and held only on
the speakers it was tuned on (4.3–4.7% wrong cuts on new speakers, `docs/TURN_LATENCY.md`). With real consented call
recordings (`docs/REAL_CALL_TEST.md`) it can be retrained on real pauses, then: ack only when the detector is
confident (fewer cut acks), and commit sooner than 450 ms when it is very confident (full reply earlier). The
measure for both: cut acks per call and wrong early cuts, from the true end of speech as here.

## Early commit: quick check (2026-11-19)

Six calls, WebSocket μ-law, jitter U(0, 5 ms), no loss; the brain's first question is the loan type. ms from the true
end of speech (Silero on the clean clip):

| Clip | Kind | Early commit | First ack audio | First full-reply audio |
|---|---|---|---|---|
| "home loan ಬೇಕು" | short answer | yes | - (none needed) | **244** |
| "personal loan ಬೇಕು" | short answer | yes | - | **223** |
| "business loan ಬೇಕಿತ್ತು" | short answer | yes | - | **129** |
| test_new_speakers clip 0 (3.1 s) | longer, not an answer | no | 135 | 551 |
| clip 4 (3.0 s) | longer, not an answer | no | 215 | 789 |
| clip 6 (5.9 s, a mid-sentence pause) | longer, not an answer | no | - (the mid-pause ack was cut; never twice) | 491 |

A short, sure answer now gets the full reply about as fast as the ack (~130–250 ms instead of ~500–800). The risk is
the same as the ack's, but larger: if the caller was not done, the reply was already committed (the field stored).
The rule is narrow for that reason (short, exactly the asked field, no "no"; bare amounts only right after
their own question, and amounts are confirmed next turn), and speech that follows
is taken as a new turn, so a correction ("ಹೌದು ... ಆದರೆ ಆರು ಲಕ್ಷ") is still heard and applied. An early commit
whose STT final later differs from the candidate keeps the candidate's text (the final is ignored); the STT itself
is not told about the early commit (frozen stt-v1.0). Six calls only: not a measurement of the cut rate.

## Limits

The full list of limitations, trade-offs and fix paths: [STT_LIMITATIONS.md](STT_LIMITATIONS.md).

- **Mock TTS and placeholder clips (tones) only.** The first-audio time excludes real TTS synthesis time (add the chosen TTS's time to first byte).
- **No authentication, no TLS**: local or trusted LAN only.
- Provider-side hang-up and call transfer are not wired (only the `mark` / AudioSocket hang-up / RTP stop).
- 8 kHz only; wide-band (16 kHz L16, Opus) streams are refused.
- One GPU, one STT service: concurrent calls share it (bench: STT p90 129 ms on one real-time stream; more streams
  were measured in `docs/BENCHMARK.md`, not through the gateway).
- Timelines are in memory (last 200 calls); nothing is written to the database by the gateway.
- Windows: the RTP socket turns off UDP "connection reset" reports (`SIO_UDP_CONNRESET`); without that, one caller
  hanging up stopped RTP for every later call.

## Brain off the audio loop (2026-11-20), timings (2026-11-24)

Each call runs `brain.handle` on its own single-worker thread: the 20 ms clock keeps sending and reading frames while the
brain (rules, LLM jobs B / C) works; one worker keeps turn / cancel / commit / spoken in order. `ack_check` and the abort
message use a second, small pool. The STT events do not wait for the brain either (Turn flow and barge-in, above).

The timeline (`GET /v1/calls/{id}/timeline`, `CallSession.timeline()`) has, next to the counters:

| Per turn | Meaning |
|---|---|
| `candidate_at`, `end_of_turn_at`, `final_at` | the STT's events |
| `ack_ok_at`, `ack_ok`, `ack_reason`, `ack_check_ms` | the brain's answer to `ack_check` and its own time for it |
| `clip`, `clip_text`, `ack_audio_at`, `clip_stopped_at` | which clip, its first frame at the phone, when it was cut |
| `ack_skipped` | why no clip was played (the keys of `acks`) |
| `turn_wait_ms`, `turn_ms` | waiting behind an earlier brain call; the brain's own time for `turn` |
| `speculative_reply_at`, `commit_at`, `commit_ms`, `reply_at` | reply ready; `commit` sent (early: `early_commit`), the brain's time for it, its answer |
| `first_audio_at`, `spoken` | the reply's first frame at the phone; how much of it was played |

| Per call | Meaning |
|---|---|
| `brain_ms` | per message type (`start`, `turn`, `ack_check`, `commit`, `cancel`, `spoken`, ...): n, p50, p90, max of the brain's own milliseconds. Until 2026-11-24 this was only an attribute (`CallSession.brain_ms`, one list), not in the timeline |
| `acks`, `early`, `speculative`, `spoken`, `aborts`, `refusal_timeouts`, `clips` | counters; `clips.placeholder` |
