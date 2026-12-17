# ADR 0001: One STT model, sv1_D

- Status: accepted
- Date: 2026-11-13 (model chosen); 2026-11-21 (other models removed from the working tree)
- Decided by: the owner, after real-voice tests in the voice tool

## Context and problem statement

By 2026-11-13 we had several fine-tunes of SraVaani-1.0 (sv1_A to sv1_E3, later sv1_F) and two untouched reference models
(SraVaani-0.5-live, IndicConformer) loaded side by side in the tools. The 6 GB card holds one large model next to the LLM,
and every extra model multiplied the benchmark and gate work. Which model does the service run?

## Decision drivers

- Callers mix English words into Kannada; English words must come out in Latin script, or the brain's extractors miss them.
- Amounts must be right (gate target 98% after confirmation in the call).
- Accuracy on general Kannada should not fall far below the base model.
- One model fits next to the LLM: about 2 GB.

## Considered options

1. Untouched SraVaani-1.0
2. **sv1_D**: top 2 encoder layers + decoder + joint fine-tuned on 1.9 h
3. sv1_E2: same layers, 8.2 h (more IndicVoices Kannada, pseudo-labels, more role-play)
4. sv1_E3 / sv1_F: E2 with speed copies and a lower LR / D's data with background-voice and high-voice copies

## Decision outcome

Chosen: **option 2, sv1_D**, because it forgets the least English (Vaani English 15.8% against 21.0–24.1% for the later
runs) and keeps English words in Latin script best (97.0% on new speakers). The untouched SraVaani-1.0 stays as the
reference in the gate and the benchmark. The other models and their code were removed from the working tree; git tag
`stt-pre-cleanup` keeps them.

### Consequences

- Good: one set of numbers in every document, one GPU budget (2.0 GB), one model to explain.
- Bad: sv1_D does **not** pass the evaluation gate: amounts 88.5% on `test_v2_meta` (target 98%), and it is 2–4 points
  behind the base on Kathbath and FLEURS.
- Bad: casual Kannada is weak (54.4% word accuracy on `dev_natural_kn`; E2 reaches 58.6%).
- Training is stopped until real-call data exists. The rules for the next attempt are in
  [STT_LESSONS.md](../STT_LESSONS.md).

## Pros and cons of the options

Numbers: gate v2, 8 kHz telephone copies, whole pipeline ([RELEASE_STT_v1.md](../RELEASE_STT_v1.md#gate)).

### Untouched SraVaani-1.0

- Good: best on public Kannada (Kathbath 8 kHz 27.04 / 26.62, FLEURS 8 kHz 27.69).
- Bad: never saw Kanglish; writes English loan words in Kannada script, which the slot extractors cannot read.

### sv1_D

- Good: Vaani English 15.8%, English in Latin 97.0%, MER 8.5% / CER 4.0% on new speakers, rm001 ("two crores") passes.
- Bad: amounts 88.5% / 93.2%; Kathbath 8 kHz 29.83 / 28.47, FLEURS 8 kHz 31.36 (base 27.04 / 26.62 / 27.69).

### sv1_E2

- Good: amounts 92.3% / 96.0%, `test_v2_meta` MER 9.2% (sv1_D 13.8%), natural Kannada 58.6%, Kathbath and FLEURS within the
  limits.
- Bad: Vaani English 24.1%; fails rm001 and rm004 in the regression list.

### sv1_E3 / sv1_F

- Good: E3 amounts 97.3% on new speakers; F improves its target conditions a little.
- Bad: Vaani English 21.0% / 21.5%; E3 fails 5 paired checks on new speakers and places on `test_v2_meta` (86.4%).

## More information

[MODEL_CARD_sv1_D.md](../../MODEL_CARD_sv1_D.md), [FINE_TUNING.md](../FINE_TUNING.md),
[STT_LESSONS.md](../STT_LESSONS.md). The switch to the alternative is one line: `model: sv1_E2` in `configs/service.yaml`.
