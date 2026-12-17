# Architecture

The speech side of the Runamarga loan-qualification voice agent: how a phone call's audio becomes text, how that text
reaches the dialogue component, and how the reply gets back to the caller. Structure: arc42, with C4 diagrams.
Status 2026-12-01, branch `stt-cleanup`, brain pinned at `llm-v0.10`.

Read this first; then [CODEBASE_GUIDE.md](CODEBASE_GUIDE.md) for the files and [CODE_WALKTHROUGH.md](CODE_WALKTHROUGH.md)
for one turn through the code.

## 1. Introduction and goals

Runamarga calls people who asked about a loan, asks the qualification questions in Kanglish (Kannada with English loan
words) or English, and hands the result to a human team. This repository holds the two parts that touch audio:

- **the STT service** (`src/kanglish_stt/`): streaming speech recognition for 8 kHz phone audio;
- **the call gateway** (`src/runamarga_gateway/`): connects a telephony provider or Asterisk to the STT, the dialogue
  component (the "brain", repository Runamarga-LLM) and the voice (TTS).

| Goal | Target | Where it stands (measured) |
|---|---|---|
| Understand Kanglish on the phone | amount slot 98% (after confirmation in the call) | 88.5% on `test_v2_meta`, 93.2% on held-out speakers; MER 8.5% on held-out speakers |
| Answer fast | first sound ≤ 300 ms after the caller stops; STT text p90 ≤ 150 ms | first sound p50 421 / p90 746 ms; STT candidate p90 334 ms in calls (after the jitter buffer and the network), 129 ms on one stream |
| Never call someone who said no | every outbound call checked against the suppression list | built, fails closed (2026-11-25) |
| Keep customer data on our machine | no audio, text or number leaves it | everything on `127.0.0.1`; the STT runs with outbound network blocked |
| Run on the hardware we have | one PC, RTX 3050 6 GB | STT 2.0 GB + LLM 3.4 GB = 5.9 of 6.1 GB |

Stakeholders: the owner (product and every data decision), the brain team (Runamarga-LLM), the telephony provider and the
dialler, the TTS team, legal review (consent, disclosure, licences).

## 2. Constraints

| Constraint | Consequence |
|---|---|
| One Windows PC, Ryzen 5 5600, 16 GB RAM, RTX 3050 6 GB | one model-loading process per part; one STT instance; fp32 sizes measured; no TTS on the same card |
| Customer data never leaves the machine | no cloud ASR, LLM or TTS; local PostgreSQL; services bound to `127.0.0.1` |
| Telephone audio: 8 kHz, G.711, jitter, loss | the model gets 8 kHz audio upsampled to 16 kHz; a jitter buffer; codecs tested in the benchmark |
| Kanglish has little public training data | fine-tune a public Kannada model (SraVaani-1.0) on about 2 h of our own role-play recordings |
| Locked test sets, leakage guard | test numbers are honest; no training on test or benchmark audio |
| Consent and disclosure wording not approved by legal yet | no real customer calls; tests use role-play recordings and synthetic calls |
| Downloads and deletes need the owner's approval | the environments and models are fixed unless the owner agrees |

## 3. Context and scope

### C4 level 1: system context

```mermaid
flowchart LR
    caller(["Caller<br/>(person on a phone)"])
    team(["Runamarga team<br/>(operator)"])
    subgraph sys ["Runamarga voice agent (this repo + Runamarga-LLM)"]
        va["Voice agent<br/>STT, gateway, brain"]
    end
    prov["Telephony provider<br/>or Asterisk"]
    dial["Dialler"]
    tts["TTS<br/>(not chosen yet)"]
    caller <-- "phone call" --> prov
    prov <-- "8 kHz audio, call events" --> va
    dial -- "may this number be called?" --> va
    va -- "reply text" --> tts
    tts -- "8 kHz audio" --> va
    va -- "results, hand-offs, deletion requests" --> team
```

| Neighbour | Interface | Contract |
|---|---|---|
| Telephony provider (Twilio, Exotel, Plivo style) | WebSocket media stream, JSON + base64 G.711 | [INTEGRATION_GUIDE.md §3](INTEGRATION_GUIDE.md#3-the-phone-line) |
| Asterisk | AudioSocket (TCP) or ExternalMedia (RTP) | same |
| Dialler | `POST /v1/outbound/check` before every call | [INTEGRATION_GUIDE.md §2](INTEGRATION_GUIDE.md#2-the-dialler) |
| TTS | text in, 8 kHz PCM out (network protocol still to build) | [INTEGRATION_GUIDE.md §4](INTEGRATION_GUIDE.md#4-the-voice-tts) |
| Brain (Runamarga-LLM) | Dialog API, in process | [DIALOG_API.md](DIALOG_API.md) |

Out of scope here: the dialogue logic and the LLM (Runamarga-LLM), the dialler, the provider, the CRM.

## 4. Solution strategy

| Problem | Approach | Why |
|---|---|---|
| Kanglish recognition | fine-tune the top 2 encoder layers, decoder and joint of SraVaani-1.0 on 1.9 h | the base already knows Kannada; training more of it made it forget English ([adr/0001](adr/0001-single-model-sv1_D.md), [FINE_TUNING.md](FINE_TUNING.md)) |
| A slow end of turn | send a **candidate** after 100 ms of silence and let the brain decide on it speculatively; commit at the 450 ms end of turn | the reply is ready when the turn ends; a wrong guess costs nothing because nothing is acted on before `commit` |
| Silence while the reply is prepared | a 0.2–0.4 s recorded acknowledgement clip, only where the brain's rules allow it | the line does not sound dead; never before a direct answer, a refusal or a disclosure |
| A short, sure answer | **early commit** at the candidate when the brain says so | saves the 450 ms wait for "ಐದು ಲಕ್ಷ" after the amount question |
| Echo of our own voice | the gateway sends a sample-aligned copy of the playback with every frame; a barge-in gate and optional AEC in the STT, off until tested on a real line | measured options in [ECHO_OPTIONS.md](ECHO_OPTIONS.md) ([adr/0005](adr/0005-barge-in-gate-off-by-default.md)) |
| Background speech | adaptive loudness gate (10 dB) instead of noise suppression | suppressors made the model worse ([adr/0002](adr/0002-noise-suppressors-dropped.md), [adr/0003](adr/0003-adaptive-loudness-gate.md)) |
| Do-not-call | append-only list of keyed number hashes, checked twice, failing closed | compliance without storing numbers ([adr/0006](adr/0006-suppression-list.md)) |
| A brain that changes daily | import a pinned git worktree of a release tag | a call or a test never runs half-edited code ([adr/0004](adr/0004-pinned-brain.md)) |

## 5. Building block view

### C4 level 2: containers

```mermaid
flowchart TB
    prov["Provider / Asterisk"]
    dial["Dialler"]
    subgraph host ["Project PC (127.0.0.1)"]
        gw["Call gateway<br/>Python asyncio, FastAPI<br/>:8093 WS/HTTP, :8094 TCP, :8095 UDP<br/>CPU"]
        stt["STT service<br/>FastAPI, NeMo, sv1_D<br/>:8091 WS/HTTP<br/>GPU ~2.0 GB"]
        aec["AEC worker<br/>WebRTC AEC3 (.venv-ns)<br/>stdin/stdout, CPU, optional"]
        brain["Brain (Runamarga-LLM, pinned)<br/>in the gateway process<br/>rules in ms"]
        llm["llama-server<br/>Qwen3-4B Q4_K_M<br/>:8097, GPU ~3.4 GB"]
        db[("PostgreSQL 18<br/>:5432")]
        spool["Actions spool<br/>logs/gateway_actions.jsonl"]
    end
    prov <--> gw
    dial --> gw
    gw <-- "stereo PCM16 / JSON events" --> stt
    stt <--> aec
    gw <-- "Dialog API (calls)" --> brain
    brain -. "jobs B / C, HTTP" .-> llm
    gw --> spool --> db
    stt --> db
```

| Container | Responsibility | Code | Config |
|---|---|---|---|
| STT service | audio → events (`speech_start`, `final_candidate`, `candidate_cancelled`, `end_of_turn`, `final`, `turn_discarded`) | `src/kanglish_stt/service/` | `configs/service.yaml` |
| AEC worker | echo cancellation on request | `scripts/run/aec_worker.py` | `frontend.echo`, `frontend.aec_when_measured` |
| Call gateway | transports, 20 ms clock, call logic, clips, compliance actions, timings | `src/runamarga_gateway/` | `configs/gateway.yaml` |
| Brain | dialogue decisions, extraction, policy, replies (not in this repo) | Runamarga-LLM `src/runamarga_brain/` | its own |
| llama-server | LLM fallback jobs for the brain | Runamarga-LLM | its own |
| PostgreSQL | suppression list, real-call store, benchmark, the brain's store | `db/migrations/` | `configs/database.yaml` + `.env` |

### C4 level 3: components of the STT service

```mermaid
flowchart LR
    ws["app.py<br/>WebSocket /v1/stream<br/>resume, recorder"] --> sess["pipeline.StreamSession<br/>per call"]
    sess --> fe["frontend.py<br/>EchoFront (barge-in gate, AEC)<br/>CallerProfile (loudness gate)"]
    fe --> ep["endpointer.Endpointer<br/>energy + Silero VAD"]
    ep --> turn["turn logic<br/>candidate, cancel, end of turn, 8 s cap"]
    turn --> rec["recognizers + models/sravaani1_nemo<br/>sv1_D, greedy TDT, fp32"]
    rec --> post["Postprocessor<br/>placefix, unitfix, backtranslit"]
    post --> out["lang.py, slots.py<br/>events out"]
```

### C4 level 3: components of the gateway

```mermaid
flowchart LR
    srv["server.py<br/>transports, /v1/calls/meta,<br/>/v1/outbound/check, timelines"] --> call["call.CallSession<br/>20 ms clock, queue, timers"]
    jb["jitter.py"] --> call
    call --> stt["stt.ServiceStt"]
    call --> brain["brain.make_brain<br/>(pinned Runamarga-LLM)"]
    call --> clips["clips.py<br/>ack clips, rotation"]
    call --> speech["speech.py<br/>clauses, spoken"]
    speech --> tts["mock_tts.py"]
    srv --> sup["suppression.py<br/>hash, check, writer"]
    call --> sup
```

Every file, with callers, configs and tests: [CODEBASE_GUIDE.md](CODEBASE_GUIDE.md).

### The parts in more detail

**Audio front end.** The gateway's jitter buffer orders frames, holds 3 frames (60 ms) before playout, repeats a lost frame
once at half level, and catches up after a burst (fixed 2026-11-25: a slow call start had left the caller's audio about 1 s
late for the whole call). The STT upsamples 8 kHz to 16 kHz for the model only. Its front end has the **loudness gate**
(on: a turn more than 10 dB below the caller's level, the median of their last 5 accepted turns, is dropped as
background), **resume** (on, 5 s), and two echo layers that are **off**: the barge-in gate and WebRTC AEC3.

**Endpointing.** 25 ms windows every 10 ms. A turn starts on energy 10 dB over an adaptive floor for 3 frames and keeps a
0.2 s pre-roll. Inside a turn, Silero VAD must also hear speech. A `final_candidate` goes out after 100 ms of silence (the
speculative decode starts at 40 ms); the turn ends after 450 ms of silence, after a 0.7 s speaker-relative long pause, or at
8 s, where it is cut at the quietest frame of its second half. Study: [TURN_LATENCY.md](TURN_LATENCY.md).

**Model.** sv1_D: SraVaani-1.0's FastConformer-style encoder (17 layers, d_model 1024, ×8 subsampling) with an RNN-T
prediction network and a TDT joint, BPE 5,000, no CTC head; greedy decoding with NeMo's CUDA-graph decoder; fp32. Model p90
56 ms per turn. [MODEL_CARD_sv1_D.md](../MODEL_CARD_sv1_D.md).

**Post-processing.** Place names by phonetic key, then the amount-unit safety net ("two crows" → "two crores" right after a
number only), then back-transliteration of English words the model wrote in Kannada script, guarded by a data-driven Kannada
lexicon. A single observed mistake becomes a regression case (`tests/regression/real_mistakes.yaml`), not a new word rule.

**Slots.** Amount (Kannada and Indian English number grammar, unit form, ambiguity, corrections), period, loan type,
purpose, yes / no, want, place, phone; language per turn from the scripts of the letters. The brain has its own extractor and
uses the STT's amount parser.

**Gateway call logic.** One `CallSession` per call: a 20 ms clock sends the caller frame and the frame being played (the echo
reference) to the STT together. STT events never wait for the brain: candidates and commits go through one ordered queue on a
worker thread; cancel, barge-in and `abort` act at once. A reply is played clause by clause and the brain gets `spoken` with
the whole clauses heard. Clips play on `ack_ok`, 150 ms after the candidate, only if nothing plays, never twice in a row,
never before a disclosure, refusal, deletion sentence or fixed answer. Six seconds of silence after a refusal or deletion
confirmation end the call as do-not-call. [GATEWAY.md](GATEWAY.md).

**Suppression list.** Numbers are hashed (HMAC-SHA256, key outside the database) on arrival; do-not-call and deletion
requests go to a spool file, then to the table from a background thread, retried; the dialler and the gateway both check
before a call; anything that cannot be checked is refused. [DATABASE.md](DATABASE.md).

## 6. Runtime view

### 6.1 A normal turn

```mermaid
sequenceDiagram
    participant C as Caller
    participant G as Gateway
    participant S as STT
    participant B as Brain
    C->>G: speech (20 ms frames)
    G->>S: stereo frames (caller + playback copy)
    S-->>G: speech_start
    S-->>G: final_candidate (100 ms pause)
    par beside the queue
        G->>B: ack_check
        B-->>G: ack_ok (rules, ~2 ms)
    and in the queue
        G->>B: turn (speculative, on a copy of the state)
        B-->>G: reply_delta + reply_end (ack, hon, segments)
    end
    Note over G: 150 ms after the candidate: clip if allowed and the line is free
    G->>C: acknowledgement clip
    S-->>G: end_of_turn + final (450 ms pause)
    G->>B: commit
    B-->>G: ack (+ actions)
    G->>C: reply, clause by clause
    G->>B: spoken (whole clauses heard)
```

### 6.2 Barge-in

```mermaid
sequenceDiagram
    participant C as Caller
    participant G as Gateway
    participant S as STT
    participant B as Brain
    G->>C: reply (playing)
    C->>G: speaks over it
    G->>S: frames
    S-->>G: speech_start
    G->>C: clear (playback stops in the same tick)
    G->>B: spoken (clauses heard, complete: false)
    S-->>G: final_candidate ... final
    G->>B: turn / commit (the new words)
```

### 6.3 Early commit

```mermaid
sequenceDiagram
    participant S as STT
    participant G as Gateway
    participant B as Brain
    S-->>G: final_candidate "ಐದು ಲಕ್ಷ"
    G->>B: turn
    B-->>G: reply_end commit_early: true
    G->>B: commit (no 450 ms wait)
    G->>G: play the reply
    S-->>G: end_of_turn + final (ignored for this turn)
    Note over G,S: if the caller goes on, playback stops and the rest is a new turn u1.1
```

### 6.4 Refusal confirmation and silence

```mermaid
sequenceDiagram
    participant C as Caller
    participant G as Gateway
    participant B as Brain
    G->>B: commit (an unclear "no")
    B-->>G: reply segments [refusal_confirm]
    G->>C: "should we stop calling you?"
    Note over G: playback ended, silence timer 6 s
    alt the caller answers
        C->>G: speech: an ordinary turn, timer off
    else silence
        G->>B: turn "" + commit ""
        B-->>G: closing + end_call (do_not_call)
        G->>G: spool + suppression list
        G->>C: closing, then hang up
    end
```

`delete_confirm` works the same way and ends with `data_deletion_request` and `end_call do_not_call`.

### 6.5 Abort of a running LLM job

```mermaid
sequenceDiagram
    participant S as STT
    participant G as Gateway
    participant B as Brain
    participant L as llama-server
    S-->>G: final_candidate (attempt 1)
    G->>B: turn (attempt 1)
    B->>L: job B request
    S-->>G: candidate_cancelled
    G->>B: abort u1 attempt 1 (past the queue)
    B->>L: close the request
    B-->>G: ack aborted
    S-->>G: final_candidate (attempt 2)
    G->>B: turn (attempt 2) starts at once
```

Measured with the real brain and a slow fake LLM (300 ms limit): the next reply is ready after 314 ms instead of 543 ms.

### 6.6 An outbound call to a suppressed number

```mermaid
sequenceDiagram
    participant D as Dialler
    participant G as Gateway
    participant P as Provider
    D->>G: POST /v1/outbound/check {number}
    G-->>D: allowed: false, why: suppressed:do_not_call
    Note over D: not dialled
    P->>G: start (direction outbound, number) [if dialled anyway]
    G->>G: check again (hash, table, spool)
    G->>P: mark runamarga_hangup, nothing said
```

## 7. Deployment view

| | Project PC (today) | Production (planned) |
|---|---|---|
| Hardware | Ryzen 5 5600, 16 GB RAM, RTX 3050 6 GB | one server with a 48 GB GPU (brain team's plan) |
| GPU budget | STT 2.0 GB + llama-server 3.1–3.4 GB = 5.7–5.9 of 6.1 GB; nothing else fits | STT, LLM, TTS side by side |
| OS | Windows 11, native Python 3.11 venvs | Linux expected; `docker/` holds a start |
| Network | `127.0.0.1` only, no TLS, no authentication | TLS proxy with authentication in front of the gateway |
| Processes | one STT, one gateway, one llama-server, PostgreSQL | several gateway processes behind the edge, one STT per GPU |

**Scaling.** The gateway is not the bottleneck: one process held every 20 ms tick for 100 simulated calls at 0.28 CPU
cores (CPU-only test, [PRODUCTION_ORCHESTRATION.md](PRODUCTION_ORCHESTRATION.md)). The single STT serialises model calls
behind one lock (measured up to 4 real-time streams, [BENCHMARK.md](BENCHMARK.md)), and llama-server has 2 slots. Shared GPU
load hurts: on 2026-11-28 a 10-clip check lost 6 of 10 turns while another job kept the GPU at 100%.

Start, stop and backups: [RUNBOOK.md](RUNBOOK.md).

## 8. Cross-cutting concepts

**Speculation.** Anything decided on a `final_candidate` is a draft on a copy of the call state. Only `commit` stores
values and sends actions. Cancel drops the draft; abort stops its LLM calls.

**One clock per call.** The gateway's 20 ms tick is the only clock that touches audio: it reads the caller frame and the
playback frame together, so the echo reference is aligned sample by sample.

**Privacy by construction.** Audio, transcripts and models are git-ignored; numbers are hashed on arrival; call ids that look
like phone numbers are replaced; logs hold counts and exception types, never words; a name check runs before every commit
and a history scan before every push.

**Fail closed.** No suppression key, no database, an unreadable number, or a key that does not match the table: no outbound
call. No `ack_ok`: the later reply decides. No voice for a language: nothing said, hand-off.

**Configuration.** Every threshold lives in `configs/`; the STT re-reads `configs/service.yaml` for every new stream; the
gateway reads `configs/gateway.yaml` at start and refuses invalid values.

**Measurement.** Every turn's timeline (candidate, `ack_ok`, clip, final, commit, first audio, brain milliseconds) is
available at `GET /v1/calls/{id}/timeline`; the benchmark and the gate store append-only rows; experiments keep numbers only.

**Testing.** 872 tests on 2026-11-28 (CPU only, stand-in brains and recognisers, the real brain rules-only, the real test
database); mutations of new rules during development. [TESTING.md](TESTING.md).

## 9. Architecture decisions

| ADR | Decision |
|---|---|
| [0001](adr/0001-single-model-sv1_D.md) | one STT model, sv1_D |
| [0002](adr/0002-noise-suppressors-dropped.md) | no noise suppression |
| [0003](adr/0003-adaptive-loudness-gate.md) | adaptive loudness gate at 10 dB |
| [0004](adr/0004-pinned-brain.md) | the gateway runs a pinned copy of the brain |
| [0005](adr/0005-barge-in-gate-off-by-default.md) | barge-in gate built, off by default |
| [0006](adr/0006-suppression-list.md) | suppression list in PostgreSQL, hashed numbers, fail closed |
| [0007](adr/0007-fp32-inference.md) | fp32 inference with the CUDA-graph decoder |
| [0008](adr/0008-gate-v3-compare-with-main-model.md) | gate v3: a new STT model is compared with the main model |

## 10. Quality requirements

| Quality | Scenario | Measure | Measured |
|---|---|---|---|
| Responsiveness | caller stops speaking | first sound at the phone | p50 421, p90 746 ms (50 clips, 2026-12-01; the 2026-11-25 run measured too low, [TURN_LATENCY.md](TURN_LATENCY.md#in-calls-through-the-gateway)) |
| Responsiveness | short, sure answer | reply at the phone (early commit) | 229 ms (1 case); 129–244 ms in an earlier 6-call check |
| Responsiveness | STT alone, one stream | end of speech → usable text | p90 129 ms |
| Accuracy | held-out speakers | MER / CER | 8.5% / 4.0% |
| Accuracy | noisy calls | WER, 8 noises × 4 SNRs | 35.96% (clean 9.63%) |
| Accuracy | background speech behind the caller | WER | 54.4% |
| Barge-in | caller speaks over the agent | playback stops | in the same 20 ms tick after `speech_start` |
| Compliance | do-not-call requested in a call | number blocked | at once in the process; in the table within seconds; checked before every outbound call |
| Robustness | connection drop | turn kept | 0 of 30 sentences lost with resume (bench) |
| Capacity | calls in one gateway process | 20 ms ticks kept | 100 calls, 0.28 cores (CPU only) |

## 11. Risks and technical debt

| Risk / debt | Effect | Plan |
|---|---|---|
| Real calls never tested; all numbers come from role-play recordings | real accuracy and turn timing unknown | real-call test ([REAL_CALL_TEST.md](REAL_CALL_TEST.md)) after legal approval |
| Consent, disclosure and deletion wording not approved | no real customer calls | legal review |
| Echo on a real line unknown | the agent may interrupt itself, or merge echo into turns | provider echo cancellation first; then switch on the barge-in gate from the measured echo |
| No TLS, no authentication | cannot be exposed | reverse proxy before any provider connects |
| One 6 GB GPU shared by STT and LLM | another GPU job breaks calls (seen 2026-11-28) | dedicated GPUs in production; one STT instance rule now |
| Mock TTS, placeholder clips | real first-audio time unknown; TTS adapter not built | choose the TTS; record ~200 ms clips; rerun the acceptance test |
| Amount slot below target; English "crore" / "turnover" unseen | wrong amounts must be caught by confirmation | the amount recording sheet; real calls |
| Background speech 54% WER | wrong words from TV or people nearby | real noisy data in training |
| Hand-off has no transfer signal | a person must read the timeline | transfer message with the provider |
| Brain imported in process | a brain crash is a gateway crash | brain as its own service on the dialogue WebSocket |
| Timelines only in memory (last 200 calls) | no history after a restart | store per-call timings |
| Backups on the same drive | a disk failure loses data and the key | second backup drive |

Full list: [STT_LIMITATIONS.md](STT_LIMITATIONS.md).

## 12. Glossary

| Term | Meaning here |
|---|---|
| Turn | what the caller says between two pauses long enough to end it (450 ms, 0.7 s long pause, or the 8 s cap). The STT calls it an utterance and numbers it |
| Candidate | `final_candidate`: the text of a turn after 100 ms of silence, before the turn is known to be over |
| Cancel | `candidate_cancelled`: the caller went on after a candidate; the words stay in the same turn |
| Final | the text of a finished turn |
| Commit | the gateway tells the brain that a turn is final; only now are values stored and actions sent |
| Early commit | commit at the candidate, when the brain says the answer is short and sure |
| Abort | stop the brain's work on a cancelled candidate at once, including its LLM request |
| Barge-in | the caller speaks while the agent is playing; playback stops |
| Acknowledgement clip | a 0.2–0.4 s recorded "ಹ್ಞೂ" / "ಸರಿ" / "Okay" played while the reply is prepared |
| `ack_ok` | the brain's rules-only answer whether a clip may be played now |
| Spoken | the message that tells the brain which whole clauses of a reply the caller heard |
| Playback copy, echo reference | the agent audio sent to the STT on the second channel, aligned with the caller's audio |
| Loudness gate | drops turns much quieter than the caller (background) |
| Barge-in gate | while the agent plays, counts the caller only when clearly above the measured echo (off) |
| Suppression list | numbers nobody may call again, stored as keyed hashes |
| Spool | `logs/gateway_actions.jsonl`: compliance actions written before the database |
| Pin, pinned brain | the git worktree of a brain release tag that the gateway imports |
| Locked test set | a test set whose clips are recorded by hash and never trained on |
| Leakage guard | the check every training script runs first against locked sets, benchmarks and held-out speakers |
| Gate | the evaluation gate a model must pass to replace sv1_D |
| Kanglish | Kannada speech with English words, written with each word in its own script |
| MER | match error rate: (S+D+I)/(H+S+D+I); used for our sets because references follow a script |
