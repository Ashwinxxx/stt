# ADR 0005: Barge-in gate built, off by default

- Status: accepted
- Date: 2026-11-25
- Decided by: the owner, on the echo study

## Context and problem statement

On a line with echo, the agent's own voice comes back on the caller channel, opens turns and merges with what the caller
says. The old benchmark reported 100 of 100 merged turns. What do we put in front of the model, and do we switch it on
before we have measured a real phone line?

## Decision drivers

- On a clean line nothing may get worse: the provider may already cancel echo.
- The caller must be able to interrupt the agent (barge-in).
- No real phone line is available yet; echo in the study is simulated.

## Considered options

1. Nothing (rely on the provider's echo cancellation)
2. WebRTC AEC3 always on (the gateway sends a playback copy as the reference)
3. The existing echo gates (with reference, or a "playing" flag only)
4. Half-duplex: ignore the caller while a reply plays
5. **A barge-in gate: while the agent plays, count the caller only when 6 dB above the learned echo**
6. **Option 5 plus AEC only on calls where echo is measured** (louder than −38 dB under the playback)

## Decision outcome

Chosen: **build options 5 and 6, leave both off** (`configs/service.yaml` `frontend.barge_gate: false`,
`frontend.aec_when_measured: false`) until a real phone line is measured. The provider's echo cancellation is the first line.

### Consequences

- Good: with the gate on, every final carries the measured echo of its line (`echo.echo_db`), which is the number the
  switch-on decision needs.
- Bad: in the first 2 s of playback the gate has learned nothing and lets through only a caller nearly as loud as the agent.
  That is the disclosure at the start of the greeting; an early "hello" over it is not heard.
- Bad: until it is on, a line with echo will merge echo into turns (dev clips at −18 dB: 21 of 30 merged, WER 40.6%).

## Pros and cons of the options

`scripts/bench/echo_options.py`, `experiments/2026-11-25_echo_options.json`. Call scene, 60 locked clips, round trip 200 ms;
merged / WER ([ECHO_OPTIONS.md](../ECHO_OPTIONS.md)).

| Option | No echo | −48 dB | −18 dB (no cancellation) |
|---|---|---|---|
| Nothing | 23 / 11.8% | 24 / 12.8% | 38 / 23.8% |
| AEC always | 0 / 23.8% | 6 / 21.5% | 14 / 16.0% |
| Echo gate, with reference | 8 / 12.3% | 8 / 12.8% | 28 / 23.0% |
| Half-duplex | 1 / 84.0% | 1 / 84.0% | 1 / 84.0% |
| **Barge-in gate** | 7 / 13.4% | 7 / 12.8% | 2 / 21.2% |
| **Barge-in gate + AEC when measured** | 7 / 13.4% | 7 / 12.8% | 2 / **16.0%** |

The 23 merges with no echo come from the locked clips' own room noise; on the 30 dev clips the floor is 0.

- Nothing: best on a clean line; poor with echo.
- AEC always: damages a clean line (dev clips 12.8% → 39.1% WER: the canceller's comfort noise counts as speech).
- Existing gates: little help at −18 dB.
- Half-duplex: the caller cannot interrupt; 84% WER because every barge-in is lost.
- Barge-in gate: removes almost all merges at no cost on a clean line; barge-in delay p90 100 ms with no echo, 690 ms at
  −18 dB.
- Gate + AEC when measured: the best at −18 dB (16.0%) and identical to the gate on a clean line; barge-in delay 218 ms at
  −18 dB.

## More information

[ECHO_OPTIONS.md](../ECHO_OPTIONS.md); code `src/kanglish_stt/service/frontend.py` (`BargeGate`, `EchoFront`); tests
`tests/unit/test_barge_gate.py`.
