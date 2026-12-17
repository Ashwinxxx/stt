# Testing

Five levels, from seconds to hours. Commands run from the repo folder in PowerShell with `.venv\Scripts\python.exe`.

| Level | What it shows | Time | GPU |
|---|---|---|---|
| Unit tests | every module's behaviour, the gateway end to end with stand-ins, the docs' examples | about 4 min | no |
| Integration tests | storage on the real PostgreSQL test database | seconds | no |
| Evaluation gate | whether a model may replace the main one | hours | yes |
| Benchmark | accuracy, robustness, latency and resources of the whole pipeline | hours | yes |
| Acceptance (fake calls) | the call path end to end with the real STT and brain | about 15 min | yes |

## 1. Unit and integration tests

```powershell
$env:CUDA_VISIBLE_DEVICES = "-1"     # keep the GPU free; every unit test runs on the CPU
.venv\Scripts\python.exe -m pytest tests\unit tests\integration
.venv\Scripts\python.exe -m pytest tests\unit\test_gateway_acks.py -k abort   # one file / one topic
```

| Rule | |
|---|---|
| No GPU, no network, no model | the STT tests use `FakeRecognizer`, the gateway tests scripted STT events and stand-in brains |
| The real brain | tests that need it import the pinned copy (`configs/gateway.yaml` `brain_src`) and run it rules-only; skipped when it is not on the machine. `tests/unit/conftest.py` keeps it from calling the LLM or writing metrics |
| Database | integration tests use the **test** database `stt_test` (migrated, synthetic data, a random key); they are skipped when PostgreSQL is not running (`scripts\ops\db.py start`) |
| Local data | a few tests need git-ignored data files (lexicon, manifests) and are skipped without them |
| Browser | `test_live_demo.py` runs the demo's JavaScript tests in headless Chrome when it is installed |
| Scripts | `test_script_help_safety.py`: every script answers `--help` without doing any work (a script that does work on import is a bug) |
| Timing tests | the gateway tests run a fast clock; a failure that does not repeat under load is a test race: fix the test to wait for the right event |

Count on 2026-11-28: **867 passed**, none skipped on the project machine. New code is checked by deliberate breaks of
the code ("mutations") during development: a test suite that does not fail on a broken rule is extended.

## 2. Evaluation gate

The only way a new model can replace sv1_D ([adr/0001](adr/0001-single-model-sv1_D.md)).

```powershell
.venv\Scripts\python.exe -X utf8 scripts\bench\eval_gate.py --model models\finetuned\<run>.nemo
.venv\Scripts\python.exe -X utf8 scripts\bench\gate_report.py
.venv\Scripts\python.exe -X utf8 scripts\bench\run_regression.py <run>              # the real-mistakes list
```

Sections: public Kannada benchmarks, our locked sets, launch targets (amounts, want / don't want, places, English in Latin),
robustness, paired checks against the main model, the regression list. Gate v3 (2026-12-01): the verdict compares the
candidate with the main model; the launch targets and the untouched model are reported only
([adr/0008](adr/0008-gate-v3-compare-with-main-model.md); `eval_gate.py --rescore <model>` re-applies the rules to saved
results without a GPU). Rules: `configs/eval_gate.yaml`. Results:
`experiments/gate_*` and [RELEASE_STT_v1.md](RELEASE_STT_v1.md#gate).

## 3. Benchmark

```powershell
.venv\Scripts\python.exe -X utf8 scripts\bench\bench.py run --model sv1_D       # refuses while the STT service runs
.venv\Scripts\python.exe -X utf8 scripts\bench\bench.py serve                    # dashboard, http://127.0.0.1:8096
```

Clean sets, the locked noisy set (8 background sounds × 4 SNRs, codecs, pitch, gain), no-speech clips, reliability (loss,
jitter, gaps, barge-in, reconnect) and real-time streams, all through the real streaming pipeline, into append-only tables.
[BENCHMARK.md](BENCHMARK.md). Studies on top: echo ([ECHO_OPTIONS.md](ECHO_OPTIONS.md), `scripts/bench/echo_options.py`),
turn end ([TURN_LATENCY.md](TURN_LATENCY.md)).

## 4. Acceptance: fake calls through the gateway

Needs the STT service, the gateway (`--brain dialog`) and, for hybrid mode, the brain's llama-server.

```powershell
.venv\Scripts\python.exe -X utf8 scripts\run\fake_call.py --transport ws --barge-in         # one call, timings
.venv\Scripts\python.exe -X utf8 scripts\bench\gateway_acceptance.py --write experiments\<date>_gateway_acceptance.json
```

50 locked test clips as calls (WebSocket μ-law, 30 ms jitter, 2% loss), honorific in turn sir / madam / none. Checked:
per-stage p50 / p90, clips played and skipped (and why), no clip with a wrong honorific or against `ack_ok`, aborts,
`spoken`, early commits, VRAM. Last result: [ARCHITECTURE.md §10](ARCHITECTURE.md#10-quality-requirements).

## 5. Before every commit and push

```powershell
.venv\Scripts\python.exe scripts\tools\check_private_names.py     # also the pre-commit hook
.venv\Scripts\python.exe scripts\tools\scan_history.py            # whole history, before every push
.venv\Scripts\python.exe -X utf8 scripts\tools\file_guide.py      # keeps docs/FILE_GUIDE.md current
```

`scan_history.py` exits 1 while known, accepted findings exist on the remote; compare its output with the last run: only a
**new** finding blocks a push.
