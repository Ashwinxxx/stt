# Production orchestration: our gateway, Pipecat or LiveKit Agents?

Written 2026-11-24 for the telephony product (8 kHz phone calls, Kannada / English, STT and brain on our own machine).
Desk study: the frameworks' public documentation was read, **nothing was downloaded or run**. "Not found" means: not on the
pages read. Our own numbers are marked measured.

## Recommendation

| | |
|---|---|
| **Now and for the pilot** | Keep our gateway as the call logic. Do not port to a framework |
| **In front of it** | A real telephony edge: the provider's media stream through a TLS proxy with authentication, or Asterisk (both already spoken). It owns SIP, hang-up and transfer |
| **Next, in this order** | 1 real TTS and recorded clips, 2 AEC on, 3 provider hang-up and transfer, 4 authentication / TLS, 5 load test with the STT, 6 several gateway processes |
| **Look again when** | calls come as SIP trunks at a size where running Asterisk is a burden; warm transfer to people is a main feature; or more than one machine is needed for calls. Then **LiveKit (server + SIP) as transport only**, with our call logic inside its agent process |
| **Pipecat** | The closest in shape to our gateway (same providers, WebSocket), but it would give us few parts we lack and replace some we need. Useful as a reference for provider formats |

Why: the parts that make this product safe and quick are the ones a framework does not have: the rules-only `ack_check`,
early commit decided by the brain, actions only after a commit, the refusal silence, honorific rules, and "nothing private
leaves the machine". They would have to be rebuilt inside the framework, on top of its own turn logic. What we lack
(SIP, transfer, security, many machines) is at the edge and can be added there.

## Comparison

| | Our gateway | Pipecat | LiveKit Agents |
|---|---|---|---|
| **Kind** | One asyncio process; our code (about 1,900 lines) | Python pipeline framework | Media server (WebRTC rooms) + SIP service + Python / Node agent framework |
| **Licence** | ours | BSD 2-clause (second-hand source; check before use) | SDKs and plugins Apache-2.0 [L1]; the turn-detector text model has its own LiveKit Model License [L2] |
| **Phone in** | Twilio / Exotel / Plivo streams, Asterisk AudioSocket and RTP | Serializers for Twilio, Plivo, Exotel, Telnyx, Vonage, Genesys [P1] | SIP trunks (UDP / TCP / TLS, SRTP, DTMF); tested with Twilio, Telnyx, Exotel, Plivo and others; no REGISTER [L3] |
| **Hang-up, transfer** | Hang-up by `mark` / AudioSocket / RTP stop; provider hang-up and transfer **missing** | Automatic hang-up for some providers; for Exotel the pages disagree | Cold (REFER) and warm transfer [L3] |
| **Runs fully on our machine** | yes | yes, with our own STT / LLM / TTS as plugins; the development runner is "not built for production" [P2] | yes: server, SIP service and Redis [L4]. Some parts need LiveKit Cloud (below) |
| **Barge-in** | Stops at the STT's `speech_start`; noise afterwards plays the held reply; a resumed early-committed reply makes a new turn | VAD, transcript or minimum-words start strategies; output queue drained, LLM cancelled [P3, P4] | Minimum duration / words; resumes after a false interruption by default. The adaptive (backchannel) model runs on LiveKit Cloud's inference; it falls back to VAD [L5] |
| **What the caller heard** | `spoken`: whole clauses sent, per reply, stored by the brain | Only the words actually spoken are kept (word times from some TTS services) [P4, P5] | History truncated to what was heard [L6] |
| **Echo (AEC)** | AEC3 with the playback reference, from one clock; measured with direct / delayed echo: barge-in WER 55.7 / 45.9% → 31.3 / 31.9%, but the caller's turns were still merged with the echo in 100 / 100 cases ([NOISE_FRONTEND.md](NOISE_FRONTEND.md)); off until a real TTS plays | Noise filters (Krisp, ai-coustics, licence keys); AEC with a playback reference: not found | Echo cancellation "in the client only"; for telephony the Cloud models [L7]. The Python SDK has WebRTC's audio processing with a reverse stream [L8], which we would have to wire up ourselves, as now |
| **End of turn** | 100 ms candidate, 450 ms end, Silero; Kannada-tuned on our data | Smart Turn v3.2: audio, 23 languages incl. Hindi, Marathi, Bengali; **no Kannada, no Tamil**; 16 kHz input; 10–100 ms CPU; open training code [P6] | Audio turn detector: 14 languages incl. Hindi; **no Kannada**; a small version runs locally on CPU [L2] |
| **Work before the turn ends** | `turn` at the 100 ms candidate, on a copy; nothing acted on before `commit`; early commit for sure answers (reply 129–244 ms measured, six calls) | Not a concept of its own found; would be our processor | Preemptive generation: the LLM by default, TTS optional [L6] |
| **Acknowledgement** | Recorded clip, only on the brain's rules-only `ack_ok`, never before refusal / consent / handoff | Would be ours to build | Thinking sounds play while the agent "thinks" [L9]; no per-turn permission found |
| **Streaming TTS** | Interface ready (clause by clause, cut, gap); no TTS wired | Sentence or token streaming, many services; word times from some [P5] | Streaming, many services [L6] |
| **Concurrency** | One thread pair per call in one process; measured below; limit = the shared GPU STT | One process (or VM) per call; warm pool; "large per-process memory footprints" [P2] | One process per call; 10–25 calls on 4 cores / 8 GB; load threshold 0.7; the server spreads calls over machines [L10] |
| **Failure of one call** | Can reach others (one process) | Contained | Contained |
| **Languages of the call logic** | Kannada rules of ours | ours | ours |

## How many calls can one gateway process hold?

Measured 2026-11-24, CPU only: real-time 20 ms clocks, scripted STT, echo brain, mock TTS, G.711; each caller speaks
1.2 s every 4 s. **Not included:** the STT's WebSockets, the real brain, a TTS, the provider's network.

| Calls | Tick gap p50 / p99 / max (ms) | Ticks kept | CPU (cores) |
|---|---|---|---|
| 1 | 17 / 34 / 48 | 100% | 0.00 |
| 10 | 17 / 37 / 59 | 100% | 0.03 |
| 25 | 18 / 49 / 51 | 100% | 0.08 |
| 50 | 19 / 49 / 63 | 100% | 0.14 |
| 100 | 21 / 47 / 60 | 100% | 0.28 |

The call logic is not the limit: the spread comes from the Windows timer (about 16 ms) and is inside the 60 ms jitter
buffer. The limit will be the GPU: one STT service for all calls (measured up to 4 real-time streams only,
[BENCHMARK.md](BENCHMARK.md)) and the LLM beside it. A framework does not change that.

Still to do for scale, whichever way: one process per N calls (a fault reaches fewer calls), a limit that refuses calls
the STT cannot serve, the STT on its own GPU, timelines in the database, load test with STT and brain together.

## What moving would cost

| Step | To Pipecat | To LiveKit Agents |
|---|---|---|
| STT (our WebSocket events, candidate / cancel / final) | own service class; its turn strategies replaced by ours | own STT plugin; `turn_detection` manual / STT, the session's own logic mostly switched off |
| Brain (Dialog API: speculative `turn`, `commit`, actions) | own processor instead of the LLM service and its context | own LLM node; preemptive generation has no separate commit of ours |
| AEC reference | taken before the transport's output; alignment to be proven again | same, plus WebRTC's own playout delay in the room |
| Tests | 133 gateway tests rewritten against the framework's clock | the same |
| New things to run | process pool / dispatcher | media server, SIP service, Redis, public UDP ports 10000–20000 [L4] |
| Privacy check | every default service and metric switched off and proven | the same, plus no Cloud inference (adaptive interruptions, noise cancellation) |

Estimate: several weeks for either before the present behaviour is back, and all latency measurements again.

## Worth taking over, without moving

| Idea | From | For us |
|---|---|---|
| Resume after a false interruption | LiveKit | We hold a reply that has not started; one that was cut by noise is lost. Could replay from the first unheard clause (`spoken` knows it) |
| Minimum words for a barge-in | both | Today any speech stops the agent. Backchannels ("ಹಾಂ", "ಸರಿ") should not; needs care with refusals |
| Echo that still merges turns | – | No framework read here offers more than AEC with a reference. To be solved with real playback (AEC + gate, level of the reference), before calls on loudspeaker |
| Word times from the TTS | Pipecat | More exact `spoken` than whole clauses, if the chosen TTS has them |
| Provider `mark` events | Twilio-style | What was really played, not only sent |
| Own audio turn detector | Smart Turn (training code is open) | Fine-tune on our consented calls; the README allows own data. Compare with the 450 ms rule on held-out speakers first. Download needs the owner's yes |
| Drain on restart | both | Finish calls before a process stops |

## Risks of staying

| Risk | Answer |
|---|---|
| We maintain the provider formats | Three dialects, small; contract tests per provider before go-live |
| No SIP of our own | Asterisk in front (ExternalMedia RTP already works) or the provider's stream |
| One process for all calls | Several processes behind the edge; a call limit each |
| Bus factor | Module docs, 133 gateway tests, mutation-checked |

## Sources (read 2026-11-24)

Pipecat: [P1] [serializers](https://docs.pipecat.ai/api-reference/server/services/serializers/introduction),
[telephony in production](https://docs.pipecat.ai/pipecat/deployment/telephony-in-production) ·
[P2] [running bots in production](https://docs.pipecat.ai/pipecat/deployment/running-bots-in-production) ·
[P3] [speech input](https://docs.pipecat.ai/pipecat/learn/speech-input) ·
[P4] [interruptions](https://docs.pipecat.ai/pipecat/fundamentals/interruptions) ·
[P5] [text to speech](https://docs.pipecat.ai/pipecat/learn/text-to-speech) ·
[P6] [Smart Turn](https://github.com/pipecat-ai/smart-turn)

LiveKit: [L1] [legal](https://livekit.com/legal) ·
[L2] [turn detector](https://docs.livekit.io/agents/logic/turns/turn-detector) ·
[L3] [telephony](https://docs.livekit.io/telephony/) ·
[L4] [self-hosted SIP](https://docs.livekit.io/home/self-hosting/sip-server/) ·
[L5] [adaptive interruptions](https://docs.livekit.io/agents/logic/turns/adaptive-interruption-handling) ·
[L6] [turns](https://docs.livekit.io/agents/logic/turns/) ·
[L7] [noise cancellation](https://docs.livekit.io/transport/media/noise-cancellation/) ·
[L8] [audio processing module](https://docs.livekit.io/reference/python/livekit/rtc/apm.html) ·
[L9] [background audio](https://docs.livekit.io/agents/multimodality/audio/background-audio) ·
[L10] [server options](https://docs.livekit.io/agents/server/options/),
[deployment](https://docs.livekit.io/agents/ops/deployment/custom/)

Not found on the pages read: the SIP service's codecs and licence, memory per Pipecat process, Pipecat's AEC. Check these
before any later decision.
