# Integration guide: telephony provider, dialler, TTS

For the teams that connect the phone line, the dialler and the voice to the Runamarga call gateway. Version 2026-11-25.

| Mark | Meaning |
|---|---|
| **works** | In the gateway today; the examples are checked by a test |
| **to build** | Agreed shape, not in the gateway yet |
| **must** | A call is refused, or goes wrong, without it |

```
dialler ──1── POST /v1/outbound/check ──► gateway                    (before every call)
phone ◄──► provider / Asterisk ──2── audio + call details ──► gateway ──► speech recognition ──► dialogue
                                                              gateway ◄──3── TTS (text in, audio out)
```

## 1. Before you start

| Topic | Rule |
|---|---|
| Security | The gateway has **no authentication and no TLS** and listens on `127.0.0.1` only. **must**: a reverse proxy with TLS and authentication in front; never expose the ports directly |
| Audio | 8 kHz, mono, 20 ms frames (160 samples). μ-law, A-law, or 16-bit signed linear, little endian |
| Privacy | Send the phone number only in the two places below. It is hashed at once and not stored. Never put it in `call_id` |
| Test calls | `synthetic: true`. They are never stored as real calls |
| Tested with | Our own fake phone, all three transports. **No real provider has been connected yet**: do a test call per provider first |

| Port (default) | Protocol | What |
|---|---|---|
| 8093 | HTTP + WebSocket | media streams, call details, outbound check, health |
| 8094 | TCP | Asterisk AudioSocket |
| 8095 | UDP | Asterisk ExternalMedia (RTP) |

## 2. The dialler

### 2.1 Ask before every call — must

`POST /v1/outbound/check` (**works**). Dial only when the answer is exactly `"allowed": true`. Any other answer, an error, or no
answer within your time limit means: **do not call**.

<!-- example: check-request -->
```json
{"number": "+91 98765 43210"}
```

<!-- example: check-response -->
```json
{"allowed": true, "why": "ok"}
```

| `why` | Meaning | What to do |
|---|---|---|
| `ok` | May be called | dial |
| `suppressed:do_not_call`, `suppressed:data_deletion_request`, `suppressed:manual`, `suppressed:waiting` | The person asked not to be called, or a person added the number | never dial; take the number off the campaign |
| `number` | Missing, or not a phone number we can read | correct the lead data |
| `key`, `database`, `off` | The check cannot be made now | stop dialling; call our operator |

Numbers: `+91 98765 43210`, `09876543210`, `9876543210` and `00919876543210` are the same number. Other countries need `+` or `00`.
Ask again for every attempt: a number can be added at any time, also during a campaign.

### 2.2 Send `direction` and `number` with every call — must

The gateway checks again when the call arrives. An outbound call **without** a number, or with one that is suppressed or cannot
be checked, is hung up without a word. A call sent with neither field is not checked at all, so always send both.

### 2.3 Call details

| Field | Values | |
|---|---|---|
| `call_id` | your id for the call, 1–128 characters `A-Z a-z 0-9 _ . : -` | **must**; never a phone number |
| `direction` | `outbound` / `inbound` | **must** |
| `number` | the customer's number | **must** for outbound |
| `consent` | `given` / `unknown` / `refused` | from the lead data; `unknown`: the agent asks first |
| `ai_disclosed` | `true` / `false` | has the customer already been told that an AI speaks? |
| `honorific` | `sir` / `madam` | only when the lead data says so; leave it out when unknown, never guess |
| `lang` | e.g. `kn-en` | a first guess |
| `synthetic` | `true` for test calls | |

The call is not recorded for training unless consent is `given`.

## 3. The phone line

### 3.1 WebSocket media stream (works)

`wss://<your proxy>/v1/media?dialect=twilio` (or `exotel`, `plivo`). Text frames, JSON. First message: `start`.

<!-- example: ws-start -->
```json
{"event": "start", "start": {"streamSid": "MZ0001", "callSid": "CA0001",
  "mediaFormat": {"encoding": "audio/x-mulaw", "sampleRate": 8000, "channels": 1},
  "customParameters": {"call_id": "lead-000123-a1", "direction": "outbound", "number": "+91 98765 43210",
                       "consent": "given", "ai_disclosed": "false", "honorific": "madam", "lang": "kn-en"}}}
```

`media_format`, `sample_rate`, `stream_sid`, `call_sid`, `custom_parameters` are accepted too. `encoding`: `audio/x-mulaw`,
`audio/x-alaw`, `audio/x-l16`. Anything but 8 kHz gets an `error` and the connection closes.

Caller audio, in real time:

<!-- example: ws-media -->
```json
{"event": "media", "sequenceNumber": "2", "streamSid": "MZ0001",
 "media": {"track": "inbound", "chunk": "1", "timestamp": "20", "payload": "<base64 of the audio>"}}
```

| Rule for `media` | |
|---|---|
| Payload | **must** be whole 20 ms frames (160 bytes for μ-law / A-law, 320 for linear); the rest of a frame is dropped |
| Order | by `timestamp` (milliseconds since the stream started). Without it: by `sequenceNumber` / `chunk`, and then **exactly 20 ms per message** |
| Only the caller | send the inbound track only. Do not send our own audio back |
| Loss, jitter | up to about 60 ms of jitter is smoothed; a lost frame is concealed |

What you get back:

| `dialect` | Agent audio | Stop playing at once (the caller speaks) |
|---|---|---|
| `twilio` | `{"event":"media","streamSid":…,"media":{"payload":…}}` | `{"event":"clear","streamSid":…}` |
| `exotel` | `{"event":"media","stream_sid":…,"media":{"payload":…}}` | `{"event":"clear","stream_sid":…}` |
| `plivo` | `{"event":"playAudio","media":{"contentType":"audio/x-mulaw","sampleRate":8000,"payload":…}}` | `{"event":"clearAudio","streamId":…}` |

- Audio comes in 20 ms messages, in real time, in the encoding of `start`.
- **must**: on `clear`, drop everything you have buffered and fall silent within 100 ms. What was cut counts as not heard.
- Keep your own playback buffer short (at most 100 ms): the echo control and "what was heard" assume that what we send is played now.
- The agent ends the call: `{"event":"mark","streamSid":…,"mark":{"name":"runamarga_hangup"}}`. **must**: let the buffered audio play
  out, then hang up the phone leg through your call control.
- Send `{"event":"stop"}` (or close) when the customer hangs up.
- `dtmf` and `mark` messages from you are ignored today.

### 3.2 Asterisk AudioSocket (works)

1. `POST /v1/calls/meta` with the call details; `call_id` = the UUID you will use.
2. Dialplan: `AudioSocket(<uuid>,127.0.0.1:8094)`.

<!-- example: meta-audiosocket -->
```json
{"call_id": "3f2b9c1e-7a54-4d0e-9a51-0c6f5f7f3b10", "direction": "outbound", "number": "+91 98765 43210",
 "consent": "given", "ai_disclosed": false, "lang": "kn-en"}
```

<!-- example: meta-response -->
```json
{"ok": true, "key": "3f2b9c1e-7a54-4d0e-9a51-0c6f5f7f3b10"}
```

Frames: 1 byte kind, 2 bytes length (big endian), payload. `0x01` UUID (16 bytes, first), `0x10` audio (signed linear 16-bit
little endian, 8 kHz), `0x03` DTMF, `0x00` hang-up, `0xff` error. The agent ends the call with a `0x00` frame.

### 3.3 Asterisk ExternalMedia, RTP (works)

1. `POST /v1/calls/meta` with the call details and `rtp_ssrc` (the SSRC you will send).
2. ARI `externalMedia`, `external_host=127.0.0.1:8095`, `format=ulaw` (payload type 0) or `alaw` (8).

<!-- example: meta-rtp -->
```json
{"rtp_ssrc": 305419896, "call_id": "lead-000123-a2", "direction": "outbound", "number": "+91 98765 43210", "consent": "given"}
```

The agent's audio goes back to the sender's address. RTP cannot hang up: when the agent's audio has stopped, read the
timeline (`ended`) and hang up through ARI. A call without caller packets for 3 s is over.

### 3.4 Hand-off to a person, callback, result

**to build**: a transfer message. Today a hand-off plays its sentence and then ends like any call. Read what to do from the
timeline after the end: `GET /v1/calls/{call_id}/timeline` (kept in memory for the last 200 calls; it holds the agent's words:
treat it as personal data).

| `actions[].name` | `args` | What to do |
|---|---|---|
| `handoff` | `reason` | connect a person / call back by a person |
| `end_call` | `reason`: `not_interested`, `do_not_call`, `consent_refused` | nothing; `do_not_call` is already on the suppression list |
| `data_deletion_request` | `confirmed` | a person handles the deletion; already on the list |
| `schedule_callback` | `when` | book the callback |
| `send_document_list` | `documents` | give the list to the team |
| `screening_result` | `status`, `reasons` | CRM only, never said to the customer |

Useful fields: `refused` (why a call was not allowed), `ended`, `do_not_call`, `data_deletion`.

### 3.5 Health

`GET /health` (**works**): `ok`, `brain` (`dialog` in production; `echo` is a stand-in: do not send calls), `stt`, `calls`, `ports`,
`ack_clips.placeholder` (false in production), `suppression.key` (true in production), `suppression.waiting` (0 when the database is up).

### 3.6 Checklist for a provider

| # | Check |
|---|---|
| 1 | Test call with `synthetic: true`: greeting heard, answer understood |
| 2 | Speak over the agent: silence within 100 ms after `clear` |
| 3 | The agent ends the call: the phone leg is hung up |
| 4 | The customer hangs up: we get `stop` |
| 5 | A suppressed test number: `/v1/outbound/check` says no; the call without a word hung up |
| 6 | Agent speaks alone for 10 s, phone on loudspeaker: how loud is the echo in what you send us? (We switch our echo gate on from this) |
| 7 | 10 calls at once: no growing delay |

## 4. The voice (TTS)

### 4.1 What the gateway does with it

The dialogue gives a whole reply as text. The gateway splits it into clauses, prepares the speech **before** the caller's turn is
confirmed (about 350 ms ahead), plays it in 20 ms frames, and stops at once when the caller speaks. It reports to the dialogue
which clauses were heard. **All agent audio goes through the gateway**: it keeps the copy of what is being played for the echo
control, sample by sample on the same clock. A TTS that plays into the phone line by itself cannot be used.

### 4.2 Requirements

| Topic | Requirement | |
|---|---|---|
| Text in | streaming: the first words may come before the rest; UTF-8 | **must** |
| Language | Kannada script with English words in Latin script in one sentence ("ನಿಮ್ಮ salary ಎಷ್ಟು?"), and English. Numbers and amounts arrive as words, never digits | **must** |
| Audio out | 8 kHz, mono, signed 16-bit little endian PCM, in multiples of 20 ms (320 bytes); no header | **must** |
| First audio | at most **150 ms** after the first words of a clause (p90), under the planned number of parallel calls | **must** |
| Speed | at least 3 times faster than real time, so that it never runs dry | **must** |
| Silence | at most 40 ms before the first sound of a reply | should |
| Level | the same for all replies and clips; speech about -20 dBFS, no clipping | should |
| Cancel | stops within 50 ms, frees its slot; audio that still arrives is ignored | **must** |
| Voice | one voice for replies and clips; names its languages (`kn`, `en`; `hi` for one hand-off sentence, otherwise that call is handed off without it) | **must** |
| Privacy | runs on our machine or network; no text or audio leaves it or is kept | **must** |
| Errors | an error message per request; the gateway must be able to tell "no audio" from "silence" | **must** |

### 4.3 Network protocol (to build: the gateway's adapter will be written against this)

`ws://127.0.0.1:<port>/v1/tts`, one connection per call, requests one after the other or overlapping (by `id`).

Gateway to TTS. `text` can be repeated; `end` says that no more text comes:

<!-- example: tts-speak -->
```json
{"type": "speak", "id": "u3", "lang": "kn", "rate": 8000}
```

<!-- example: tts-text -->
```json
{"type": "text", "id": "u3", "clause": 0, "text": "ಸರಿ,"}
```

<!-- example: tts-end -->
```json
{"type": "end", "id": "u3"}
```

<!-- example: tts-cancel -->
```json
{"type": "cancel", "id": "u3"}
```

TTS to gateway. Each binary message (PCM, multiples of 320 bytes) belongs to the `audio` message before it:

<!-- example: tts-audio -->
```json
{"type": "audio", "id": "u3", "clause": 0, "bytes": 3200}
```

<!-- example: tts-clause -->
```json
{"type": "clause_end", "id": "u3", "clause": 0}
```

<!-- example: tts-done -->
```json
{"type": "done", "id": "u3"}
```

<!-- example: tts-error -->
```json
{"type": "error", "id": "u3", "message": "no voice for hi"}
```

| Rule | |
|---|---|
| Clauses | The gateway cuts the text at punctuation and numbers the clauses from 0. Audio **must** say which clause it belongs to: that is how "what was heard" is known |
| Order | within an `id`, clauses in order; the audio of a clause in order |
| Barge-in | the gateway sends `cancel` and stops playing in the same 20 ms; no answer is needed |
| Start-up | `{"type": "hello", "langs": ["kn", "en"], "rate": 8000}` right after connecting |
| Word times | optional: `{"type": "word", "id", "clause", "text", "start_ms", "end_ms"}`; would make "what was heard" exact to the word |

### 4.4 In the gateway's own process (works)

For a TTS as a Python object (tests use it): `langs`, and either `synthesize(text, lang=None)` (a whole clause at once: a list of
160-sample float32 frames at 8 kHz) or `speak(text, lang=None)` (returns an open `Speech`; `add(clause_text, frames)` as each clause is
ready, `close()` at the end, and `cancelled` says: stop). Today a clause is added whole, so the first audio of a reply waits for its
first **clause**; frame-by-frame inside a clause is **to build** with the adapter.

### 4.5 Echo control: the playback copy

Nothing to do for the TTS. The gateway sends every frame it plays to the speech recognition in the same 20 ms tick as the caller's
frame (second channel). What can spoil it: a provider that buffers our audio for long or changes its speed (section 3.1).

### 4.6 Acknowledgement clips (works; recordings needed)

Short sounds ("ಹ್ಞೂ", "ಸರಿ", "Okay") in the agent's voice, played while a reply is being prepared. Not synthesized during a call.

| Topic | Requirement |
|---|---|
| Format | WAV, 8 kHz, mono, 16-bit PCM |
| Length | 0.2–0.4 s is accepted; **record at about 0.2 s**, so that the reply is not delayed |
| Number | at least 6 without an honorific per language (Kannada, English); "ಸರಿ sir" / "ಸರಿ madam" are optional |
| Wording | only words approved by us; a clip that says sir or madam must say so in its entry |

`clips.yaml` beside the files:

<!-- example: clips -->
```yaml
clips:
  - {id: kn1, lang: kn, text: "ಹ್ಞೂ", file: kn1.wav}
  - {id: kn2, lang: kn, text: "ಸರಿ", file: kn2.wav}
  - {id: kn7, lang: kn, text: "ಸರಿ sir", hon: sir, file: kn7.wav}
```

### 4.7 Acceptance of a TTS

| # | Check |
|---|---|
| 1 | 50 of our sentences (Kannada, mixed, English): two native listeners, naturalness 1–5, average at least 4, none below 3 |
| 2 | First audio p50 / p90 at 1, 4 and 8 parallel calls, beside the speech recognition and the dialogue model: p90 ≤ 150 ms |
| 3 | 100 cancels at random moments: every one within 50 ms, no stuck slot |
| 4 | Memory on the graphics card, if it runs there: today 5.9 of 6.0 GB are in use on the test machine, so a TTS on it has no room |

## 5. Timing you can expect (measured 2026-11-25, 50 clips, mock voice, ms after the end of speech)

| Stage | p50 | p90 |
|---|---|---|
| Speech recognised (first version) | 158 | 204 |
| First sound at the phone | 343 | 752 |
| Reply at the phone, without the TTS's own time | 685 | 944 |

Provider network time comes on top, in both directions.

## 6. Open points

| Point | Owner |
|---|---|
| TLS and authentication in front of the gateway | gateway team |
| Hand-off / transfer message, hang-up through the provider's API | gateway team with the provider |
| TTS adapter for section 4.3, frame-by-frame streaming | gateway team with the TTS team |
| Test with a real Twilio, Exotel or Plivo stream (message details may differ) | provider team |
| Wording of consent, disclosure and deletion sentences | legal review: **not approved yet, no real customer calls before that** |
