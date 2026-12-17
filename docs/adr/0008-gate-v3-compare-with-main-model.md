# ADR 0008: Gate v3, a new STT model is compared with the main model

- Status: accepted
- Date: 2026-12-01
- Decided by: the owner (STT_BACKLOG item 3, open since 2026-11-21)

## Context and problem statement

Gate v2 compared every candidate's pipeline with the untouched SraVaani-1.0's pipeline on the public Kannada benchmarks
(at most 2.0 WER points worse), and its PRD launch targets (amount slot 98%, latency p90 100 ms, ...) decided the verdict
too. sv1_D, the model in production, fails both: it is 6 points behind the untouched model on Kathbath and FLEURS since
the post-processing improved for models that write English in Kannada script (2026-11-21), and it is below the amount
target. A candidate that is better than sv1_D everywhere could not pass either. Against what does a new model have to win?

## Decision drivers

- The question when a model is replaced: is it better than the one we run, for our calls?
- Our locked sets (calls, noise, slots, latency) matter most; general Kannada must not get much worse.
- Measurement noise must not fail a model that is as good; a missing measurement must not let one pass.

## Considered options

1. Keep gate v2 (against the untouched model, launch targets deciding).
2. Compare raw model output with the untouched model, not the pipeline.
3. **Compare with the main model: ≥ main on our locked sets, at most 1.0 WER worse on the public benchmarks.**

## Decision outcome

Chosen: **option 3** (`configs/eval_gate.yaml` `gate_version: 3`, `replace_main`). A candidate passes if

- on our locked sets it is not worse than the main model: clean sets and slots by the paired bootstrap (fail when worse
  with 95% confidence); noisy speech (mean of the 4 conditions per metric, tolerance = the 80-clip sample's own noise);
  model latency p90 (+5 ms); hallucination rate;
- on every clean public benchmark, its pipeline WER is at most 1.0 point above the main model's, at 16 and 8 kHz;
- no real mistake (tests/regression/real_mistakes.yaml) the main model gets right fails.

The untouched SraVaani-1.0 comparison and the launch targets are still measured and reported, but never decide. A check
that was not measured fails.

### Consequences

- Good: a candidate wins by being better than what runs; sv1_D can be replaced by a model that is better for calls.
- Good: `eval_gate.py --rescore <model>` applies the current rules to saved results, without a model or GPU.
- Bad: the bar moves with the main model; general Kannada can drift by up to 1.0 WER per release. The untouched-model
  column in every report shows that drift.
- Bad: the launch targets no longer block a model; they block a launch (product decision), not a replacement.

## Pros and cons of the options

Rescored on saved results, 2026-12-01 (`--rescore`):

| Model | Gate v2 | Gate v3 | Why (v3) |
|---|---|---|---|
| sv1_D | FAIL (6 benchmarks, amount target, regression) | **PASS** | the main model; fails rm002, rm003 itself |
| sv1_F | FAIL | FAIL | IndicTTS 8 kHz +1.03 WER; new speakers: English in Latin and MER worse |
| sv1_E3 | FAIL | FAIL | noisy speech worse on all 5 metrics; new speakers worse |

1. Gate v2: no model has passed it, sv1_D included; it measures distance from a model we do not run.
2. Raw against untouched: removes the post-processing effect, but rewards nothing about our calls; not measured.
3. Gate v3: decides on what we run and our calls; see the consequences.

## More information

`configs/eval_gate.yaml` (`replace_main`), `scripts/bench/eval_gate.py` (`main_checks`, `verdict`, `rescore`),
`tests/unit/test_eval_gate.py`. Supersedes the gate v2 rule; [0001](0001-single-model-sv1_D.md) (sv1_D was chosen
without a gate pass) stands.
