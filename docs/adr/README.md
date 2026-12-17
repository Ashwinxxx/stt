# Architecture decision records

One record per decision, in [MADR](https://adr.github.io/madr/) form: context and problem, decision drivers, considered
options, the decision with its consequences, and the pros and cons of every option with our measured numbers. A decision
that changes gets a new record that says which one it supersedes; old records are not rewritten.

| # | Decision | Status | Date |
|---|---|---|---|
| [0001](0001-single-model-sv1_D.md) | One STT model, sv1_D | accepted | 2026-11-13 |
| [0002](0002-noise-suppressors-dropped.md) | No noise suppression in front of the model | accepted | 2026-11-16 |
| [0003](0003-adaptive-loudness-gate.md) | Adaptive loudness gate at 10 dB | accepted | 2026-11-17 |
| [0004](0004-pinned-brain.md) | The gateway runs a pinned copy of the brain | accepted | 2026-11-24 |
| [0005](0005-barge-in-gate-off-by-default.md) | Barge-in gate built, off by default | accepted | 2026-11-25 |
| [0006](0006-suppression-list.md) | Suppression list in PostgreSQL, hashed numbers, fail closed | accepted | 2026-11-25 |
| [0007](0007-fp32-inference.md) | fp32 inference with the CUDA-graph decoder | accepted | 2026-11-13 |
| [0008](0008-gate-v3-compare-with-main-model.md) | Gate v3: a new STT model is compared with the main model | accepted | 2026-12-01 |

## Writing a new record

Copy the newest record, number it next, and keep the headings: Context and problem statement, Decision drivers, Considered
options, Decision outcome (with Consequences), Pros and cons of the options, More information. Every option gets its
measured numbers or the reason it was not measured. Add the record to this table; `tests/unit/test_docs.py` checks that.
