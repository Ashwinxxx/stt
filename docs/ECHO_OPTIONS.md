# Echo: why turns merge with our own playback, and what helps (2026-11-25)

`scripts/bench/echo_options.py` (numbers: `experiments/2026-11-25_echo_options.json`). sv1_D, `configs/service.yaml` unchanged;
every option was applied in front of the service. **No default was changed.** Settings were chosen on dev clips (30) and
reported on the locked bench clips (100 in the bench scene, 60 in the others). Echo is simulated; no real phone line yet.

## Recommendation for the pilot

| | |
|---|---|
| **1** | Rely on the provider's / phone's echo cancellation, and **measure** it on the first real calls: echo under the playback (the gate below measures it) |
| **2** | A new **barge-in gate** in the STT front end (`barge6w1000`): while the agent plays, the caller counts only when 6 dB above the expected echo (learned after 2 s of playback, tolerant to a delay of up to 1 s). On a clean line it costs nothing |
| **3** | WebRTC AEC **only on a call where echo is measured** (louder than -38 dB under the playback): `auto`. Never always on |
| **4** | Not: delay alignment (no gain), half-duplex for replies (callers cannot interrupt), the two gates that exist now |
| **5** | Clips: with 2 on, no extra half-duplex is needed |

Built into the service 2026-11-25, **off by default** (`configs/service.yaml` `frontend.barge_gate`, `frontend.aec_when_measured`;
`service/frontend.py` `BargeGate`, `EchoFront`): the same answers as the study's gate, frame by frame (test), and the same numbers in
the call and clip scenes (`svc` / `svcauto`, 12 dev clips, fake recogniser). With it on, finals carry `echo` {echo_db, aec}: the
measured echo of that line. Next: a real phone line.

## Why the old bench says "100 of 100 merged"

| Finding | Evidence (bench clips) |
|---|---|
| The rule counts a turn that is open when the caller's clip begins, whatever opened it | – |
| With AEC it is 100 / 100 **also without any echo**: the canceller's comfort noise on the bench's digital silence counts as speech | `noecho`: AEC 100 merged, WER 57.6%; without AEC 0 merged, 10.8% |
| A fresh session, 0.6 s before the caller: no canceller or gate has learned anything, and the agent talks on over the caller (in a call it stops) | `bench` scene below |
| The locked clips bring their own room noise, which opens turns early even without echo | `call`, no echo: 23 of 60 "merged" with everything off: subtract this floor. Dev clips: 0 of 30 |

## A call (bench clips, n = 60): greeting, pause, reply; the caller barges in; the agent stops at `speech_start`

Round trip 200 ms. "Self-stops": the agent stopped for something else than the caller. WER of all turns against what was said.

| Option | no echo: self-stops / merged / WER | -48 dB (provider removes 30 dB) | -30 dB | -18 dB (no cancellation) |
|---|---|---|---|---|
| off (today) | 35 / 23 / **11.8%** | 37 / 24 / 12.8% | 60 / 35 / 16.5% | 60 / 38 / 23.8% |
| AEC | 1 / 0 / **23.8%** | 8 / 6 / 21.5% | 28 / 16 / 13.1% | 29 / 14 / 16.0% |
| AEC, delay known exactly | 3 / 1 / 29.1% | 10 / 8 / 25.7% | 23 / 15 / 15.2% | 30 / 14 / 14.1% |
| today's gate, with reference | 14 / 8 / 12.3% | 14 / 8 / 12.8% | 59 / 19 / 14.7% | 60 / 28 / 23.0% |
| today's gate, flag only | 0 / 0 / 14.9% | 0 / 0 / 14.9% | 2 / 0 / 12.6% | 51 / 17 / 26.4% |
| half-duplex for replies | 1 / 1 / 84.0% | 1 / 1 / 84.0% | 1 / 1 / 84.0% | 1 / 1 / 84.0% |
| **new gate** | 9 / 7 / 13.4% | 9 / 7 / 12.8% | 5 / 4 / 13.9% | 3 / 2 / 21.2% (2 callers missed) |
| **new gate + AEC when echo is measured** | 9 / 7 / 13.4% | 9 / 7 / 12.8% | 6 / 4 / 17.5% | 3 / 2 / **16.0%** |

Barge-in delay of the new gate: p50 80–130 ms, p90 100 ms (no echo) to 690 ms (-18 dB); with `auto` 218 ms at -18 dB. Off: 40 ms.

Dev clips (n = 30, quiet rooms), merged / WER:

| Option | no echo | -48 dB | -30 dB | -18 dB | -8 dB (loudspeaker) |
|---|---|---|---|---|---|
| off | 0 / 12.8% | 1 / 12.0% | 18 / 26.3% | 21 / 40.6% | 21 / 49.6% |
| AEC | 0 / **39.1%** | 0 / 18.1% | 1 / 13.5% | 8 / 19.6% | 12 / 22.6% |
| new gate | 0 / 12.0% | 0 / 11.3% | 0 / 14.3% | 0 / 17.3% | 0 / 61.7% (12 of 30 missed) |
| new gate + AEC when measured | 0 / 12.0% | 0 / 11.3% | 0 / 12.0% | 2 / 15.0% | 0 / 20.3% (1 missed) |

Delay alignment on dev: exact from the start = no difference (-18 dB / 200 ms: 7 against 8 merged; WER 19.6% both); estimated in the call = worse
(19 merged), because shifting the reference makes AEC3 start again. AEC3 finds delays up to 500 ms by itself.

## The old bench scene (n = 100): cold, 0.6 s, the agent talks on. Merged / callers missed / WER

| Option | direct echo | 40 ms + room | no echo |
|---|---|---|---|
| off | 100 / 0 / 53.5% | 100 / 0 / 43.7% | 0 / 0 / 10.8% |
| AEC | 100 / 0 / 30.8% | 100 / 1 / 32.7% | 100 / 18 / 57.6% |
| AEC, delay known exactly | 100 / 0 / 30.8% | 100 / 2 / 30.3% | not run |
| today's gate, with reference | 82 / 0 / 34.4% | 98 / 0 / 37.1% | 0 / 0 / 11.1% |
| today's gate, flag only | 66 / 0 / 53.3% | 61 / 0 / 42.1% | 0 / 0 / 9.8% |
| half-duplex | 14 / 56 / 85.6% | 13 / 57 / 85.6% | not run |
| new gate | 16 / 7 / 51.4% | 16 / 9 / 49.5% | 0 / 11 / 45.6% |
| new gate + AEC when measured | 16 / 9 / 52.1% | 16 / 9 / 49.7% | 0 / 12 / 44.9% |

**The price of the new gate is visible here:** in the first 2 s of playback of a call it knows nothing, so it lets only a caller
through who is nearly as loud as the agent. That is the disclosure at the start of the greeting; an early "hello" over it is
not heard. From then on it costs nothing on a clean line.

## The acknowledgement clip (200 ms, 250 ms after the caller's last sound; n = 60)

| Option | -18 dB: the clip's echo opens a turn | WER | -48 dB |
|---|---|---|---|
| off | **52 of 60** | 20.9% | 0 / 11.3% |
| AEC | 3 | 12.3% | 2 / 12.3% |
| half-duplex during the clip and 300 ms after | 0 | 11.3% | 0 / 11.3% |
| new gate | 1 | 11.5% | 0 / 11.3% |
| new gate + AEC when measured | 0 | 12.3% | 0 / 11.3% |

If the caller speaks on during the clip, half-duplex loses their words (WER 41.9% against 11.5–14.4% for the new gate). So:
half-duplex only if the new gate is not built; and then only for the clip itself.

## Limits

Simulated echo paths (one decaying 60 ms response, fixed delay), G.711 not applied, agent voice = recorded role-play
agents, not a TTS; non-linear loudspeaker echo not modelled. 30–100 clips per cell: differences of a few cases are noise.
Provider cancellation is modelled as weaker echo only. The locked clips have two speakers.
