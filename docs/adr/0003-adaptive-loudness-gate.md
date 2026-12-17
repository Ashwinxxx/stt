# ADR 0003: Adaptive loudness gate at 10 dB

- Status: accepted
- Date: 2026-11-17
- Decided by: the owner, on the benchmark and a recorded session of their own speech

## Context and problem statement

Turns made only of background speech (TV, people nearby) reached the brain as if the caller had said them: with no gate,
73.3% of the background-speech clips produced text and there were 3.93 fake turns per minute on clips with no caller
speech. How do we drop those turns without dropping the caller?

## Decision drivers

- Owner's rule: missing a customer's words is worse than a little extra text. Clean false drops ≤ 0.3% of caller turns.
- Clean WER must not get worse.
- Works on one call's audio alone: no enrolment step, no speaker model.

## Considered options

1. No gate
2. Gate against the caller's first turn, 10 dB (also tried at 7, 13 and 16 dB)
3. **Gate against the median of the caller's last 5 accepted turns, 10 dB, 6 dB wider until 3 turns are known**
4. Option 3 plus a confidence zone (keep a quieter turn if the model is sure)
5. Voice lock: speaker verification against the first turn (TitaNet-L)

## Decision outcome

Chosen: **option 3.** A turn more than 10 dB quieter than the caller's level is dropped as background and reported as
`turn_discarded` with its words, so a client can show it. The confidence zone stays off.

### Consequences

- Good: clean false drops 0.07% (limit 0.3%), clean WER unchanged (9.57%), fake turns 3.93 → 2.33 per minute, text on
  background-speech clips 73.3% → 38.3%.
- Bad: it removes only about half of the background text. A gate that keeps a caller whose level swings 8–12 dB cannot also
  drop background at that distance.
- Bad: a caller who suddenly speaks much more softly can be dropped; that is why the dropped turn is reported, not hidden.
- The gate does not change noisy-set WER: there the background is mixed under the caller and never forms a turn of its own.

## Pros and cons of the options

Bench runs 20–24 and 29–37 ([NOISE_FRONTEND.md](../NOISE_FRONTEND.md)).

| Option | Clean false drops | Text on background-speech clips | Fake turns / min | Clean WER |
|---|---|---|---|---|
| No gate (run 29) | 0.00% | 73.3% | 3.93 | 9.57% |
| First turn, 7 dB (run 20) | 0.52% | 0.0% | 0.13 | 9.89% |
| First turn, 10 dB (run 30) | 0.15% | 18.3% | 1.13 | 9.62% |
| **Adaptive, 10 dB (run 37)** | **0.07%** | **38.3%** | **2.33** | **9.57%** |
| Adaptive + confidence zone 0.8 (run 31) | 0.07% | 56.7% | 3.20 | 9.57% |
| Voice lock 0.143 (run 24) | 0.07% | 33.3% | 1.47 | 9.58% |

- First-turn gate: the strongest on the bench, but in a recorded session whose first turn was loud (−11.7 dBFS) it dropped
  4 of the 5 real sentences that followed at −22 to −24 dBFS. The bench did not show this because its clips have even levels.
- Confidence zone: lets back most of what the gate removes; no gain over no gate on background text.
- Voice lock: passes the drop rule after a fair enrolment, but TitaNet accepts about 97% of other speakers at that threshold
  on short 8 kHz turns, so it is a slower loudness gate; TV WER +1.3 points, STT p90 +6 ms. Removed 2026-11-21.

## More information

[NOISE_FRONTEND.md](../NOISE_FRONTEND.md), [RELEASE_STT_v1.md](../RELEASE_STT_v1.md); settings under `frontend` in
`configs/service.yaml`.
