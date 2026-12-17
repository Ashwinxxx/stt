# ADR 0007: fp32 inference with the CUDA-graph decoder

- Status: accepted
- Date: 2026-11-13
- Decided by: the STT team, on latency measurements

## Context and problem statement

Half precision usually halves memory and speeds up inference. Phone turns have many different lengths, and every turn must
be decoded within the STT budget (p90 ≤ 150 ms from end of speech to usable text). Which precision does the service run?

## Decision drivers

- Latency of the first turn of every new length, not only steady-state speed.
- GPU memory: the STT shares a 6 GB card with the LLM.
- Accuracy must stay the same.

## Considered options

1. fp16
2. **fp32 with NeMo's CUDA-graph greedy TDT decoder**

## Decision outcome

Chosen: **option 2.** `configs/service.yaml` `dtype: float32`; the CUDA-graph TDT decoder is forced on at load (the
training-time workaround that switches it off is undone for inference).

### Consequences

- Good: model latency p90 56 ms per turn (gate, 2 warm streams); STT p90 129 ms end to end on one real-time stream.
- Bad: about 2.0 GB of GPU memory instead of about half that. With llama-server (3.1–3.4 GB) the card is at 5.7–5.9 of
  6.1 GB, so nothing else fits.
- Training still uses fp16-mixed ([FINE_TUNING.md](../FINE_TUNING.md)).

## Pros and cons of the options

### fp16

- Good: same accuracy as fp32 in the base-model comparison of the early project (see `docs/history/PROGRESS.md`); about
  half the memory.
- Bad: on the RTX 3050 each new input length cost about 650 ms (kernel selection), so every turn of an unseen length would
  miss the budget.

### fp32 + CUDA-graph decoder

- Good: stable latency on every length.
- Bad: memory.

bf16 was not measured.

## More information

[RELEASE_STT_v1.md](../RELEASE_STT_v1.md#settings).
