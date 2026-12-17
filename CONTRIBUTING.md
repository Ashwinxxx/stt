# Contributing

This is Runamarga's private repository ([LICENSE](LICENSE)). These rules apply to everyone who works on it, people and
coding assistants alike. Conduct: [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md). Security: [SECURITY.md](SECURITY.md).

## Setup

| Environment | Python | For | Made with |
|---|---|---|---|
| `.venv` | 3.11 | everything in this repo: service, gateway, bench, training, tests | `requirements/lock-win-gpu.txt` (README: "Recreate the main environment") |
| `.venv-ns` | 3.11 | the echo canceller worker (`scripts/run/aec_worker.py`), CPU | to be rebuilt as `.venv-aec` |
| `.venv-brain`, `.venv-llmtrain` | 3.11 | the brain repo (Runamarga-LLM): runtime and LLM training | that repo |

Everything stays on D:. **No download (model, dataset, binary or Python package) without the owner's approval**, naming
each item. Then: PostgreSQL (`scripts/ops/pg_setup.py`, once; `.env` holds its secrets and is never committed), the
models in `models/` (git-ignored; [MODELS_AND_LICENCES.md](docs/MODELS_AND_LICENCES.md)).

## Code style

- Python 3.11, type hints where they help, `from __future__ import annotations` in new modules.
- A module starts with a docstring that says what it does and how it is run; the generated
  [FILE_GUIDE.md](docs/FILE_GUIDE.md) is built from it.
- Line length about 120. Names in plain English. Comments say why, not what.
- Every setting lives in `configs/`; code reads it, never hard-codes a threshold that someone will tune.
- Every script answers `--help` without doing any work, and does nothing on import.
- A script that changes files has `--write` and is a dry run without it: every change goes through
  `kanglish_stt.dryrun.Out` (`tests/unit/test_script_write_flag.py` checks it).
- No rule for a single observed mistake: the mistake becomes a regression test (`tests/regression/real_mistakes.yaml`) and
  is fixed through data or a general rule.
- No secrets, personal data or local absolute paths with a user name in code, configs or docs.

## Tests

Run them before every commit ([docs/TESTING.md](docs/TESTING.md)):

```powershell
$env:CUDA_VISIBLE_DEVICES = "-1"
.venv\Scripts\python.exe -m pytest tests\unit tests\integration
```

New behaviour comes with a test that fails without it. Changes to the model, the endpointer or the front end also need the
benchmark; a new model needs the evaluation gate (`scripts/train/train_and_gate.py`). Scripts are checked by import and
static tests, **never by running them on real data to see what they do**.

## Data rules

| Rule | Why |
|---|---|
| Nothing private in git: audio, transcripts, names of people, `.env`, tokens, model weights, data | the repo can be shared; the history cannot be cleaned easily |
| `data/raw/` and the original recordings drive are read-only | the originals |
| Locked test sets (`configs/test_locks.json`) are never trained on, edited or rebuilt; every training run calls the leakage guard first | honest numbers |
| Public benchmarks are for evaluation only | their licences, and honest numbers |
| Real customer audio only with consent given and the AI disclosed | the law and the customer |
| No deletes outside the repo, and no deletes of data or models without the owner's explicit OK | data loss happened once (2026-11-19) |
| One model-loading process on the GPU at a time | 6 GB |

## Commit and push

1. Branch from `main`; never commit on `main` directly.
2. Stage only your own files; leave others' changes alone.
3. `scripts/tools/check_private_names.py` runs as the pre-commit hook (`--install` sets it up). Never skip it.
4. Commit messages: a short summary line, then what changed and why, in plain words.
5. Regenerate `docs/FILE_GUIDE.md` when files were added or their docstrings changed (`scripts/tools/file_guide.py`).
6. Before every push: `scripts/tools/scan_history.py`. Push only if it shows **no new finding**.
7. **Every push needs the owner's approval.** Rewriting pushed history needs it too.
8. Document the change where it belongs (the topic's doc, [CHANGELOG.md](CHANGELOG.md), [STT_LIMITATIONS.md](docs/STT_LIMITATIONS.md)
   for a new limit, an ADR in `docs/adr/` for a decision).

## Where to start

[ARCHITECTURE.md](docs/ARCHITECTURE.md) → [CODEBASE_GUIDE.md](docs/CODEBASE_GUIDE.md) (and its "Where to change X") →
[CODE_WALKTHROUGH.md](docs/CODE_WALKTHROUGH.md).
