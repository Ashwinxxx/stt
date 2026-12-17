# ADR 0002: No noise suppression in front of the model

- Status: accepted
- Date: 2026-11-16 (measured); 2026-11-21 (code and models removed)
- Decided by: the owner, on the benchmark results

## Context and problem statement

Background noise is the STT's weakest condition: bench run 4 gives 9.58% WER on clean clips and 35.96% on the locked noisy
set (8 noise types at 4 SNRs). Would a noise suppressor in front of sv1_D lower that?

## Decision drivers

- Owner's keep rule: noisy WER or slots improve, clean WER not worse by more than 0.3 points, STT p90 ≤ 150 ms on one stream.
- CPU budget: the suppressor runs per 20 ms frame for every call.

## Considered options

1. **No suppression**
2. RNNoise
3. DeepFilterNet3
4. DTLN
5. WebRTC NS

## Decision outcome

Chosen: **option 1, no suppression.** Every suppressor made sv1_D worse on clean and on noisy speech. sv1_D was fine-tuned
on noisy 8 kHz telephone audio; the suppressors' artefacts hurt it more than the noise does. The code, the models and their
packages were removed from the main path (the `.venv-ns` environment now runs only the AEC worker).

### Consequences

- Good: nothing between the line and the model that can erase words; no extra CPU or delay.
- Bad: noisy WER stays at 35.96% and background speech at 54.4%. The plan is real noisy data in training, not a filter.
- Background *speech* (TV, people nearby) is handled separately by the loudness gate ([0003](0003-adaptive-loudness-gate.md)).

## Pros and cons of the options

Bench runs 4 and 9–12, sv1_D ([NOISE_FRONTEND.md](../NOISE_FRONTEND.md)).

| Option | Clean WER | Noisy WER | Noisy slots | STT p90, 1 stream | CPU per 20 ms frame |
|---|---|---|---|---|---|
| None (run 4) | 9.58% | 35.96% | 74.22% | 124 ms | – |
| RNNoise (run 9) | 55.64% | 81.59% | 22.92% | 160 ms | 1.0 ms |
| DeepFilterNet3 (run 10) | 14.10% | 49.65% | 60.55% | 139 ms | 0.8 ms |
| DTLN (run 11) | 13.53% | 44.47% | 63.74% | 150 ms | 0.6 ms |
| WebRTC NS (run 12) | 10.36% | 36.72% | 73.11% | 141 ms | 0.04 ms |

- RNNoise: erases whole sentences on 8 kHz audio; this was checked on the raw audio, it is not a wrapper bug.
- DeepFilterNet3, DTLN: smaller damage, still 4–5 points on clean speech.
- WebRTC NS: the least harmful and the only one that helped TV / chatter a little (53.51% against 54.44%); still fails the
  clean rule (+0.78 points) and raises fake turns per minute with no speech (6.40 against 3.93).

## More information

[NOISE_FRONTEND.md](../NOISE_FRONTEND.md); git tag `stt-pre-cleanup` keeps the removed code.
