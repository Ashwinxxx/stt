# Plan: a separate image for AI4Bharat IndicConformer (NeMo fork)

**Status: APPROVED (2026-11-03) as a separate venv, `.venv-indic`, because Docker isn't available on this machine (C: full).
The main `.venv` is never touched. The Docker build target below still applies on a rented GPU. Not built yet: waiting for HF access to read the model card.**

## Why
The IndicConformer Kannada model card says loading and fine-tuning need AI4Bharat's NeMo fork.
The fork is far older than our main stack, so it can't share an environment with NeMo 3.0.0.

Facts checked on 2026-11-02 (GitHub API and raw files, branch `nemo-v2`):

| | Main image | AI4Bharat fork (`nemo-v2`) |
|---|---|---|
| NeMo version | 3.0.0 (PyPI) | 1.23.0rc0 (`nemo/package_info.py`) |
| Python | 3.11.13 | setup.py lists 3.10 only |
| torch | 2.9.1 | unpinned (`torch`) |
| Lightning | `lightning` 2.4.0 | `pytorch-lightning>=2.2.1` (no upper limit) |
| huggingface_hub | 2.4.0 | `==0.23.2` |
| Licence | Apache-2.0 | Apache-2.0 (repo); model MIT |
| Last push | — | 2025-06-05, commit `8dce88cf8e94` on `nemo-v2` |

Other branches: `multi-softmax`, `multi-langid`, `multi-langid-patch`, `nemo-vt`. The model card should say which branch to use.
I'll confirm that once I can read the card (it's gated).

## Proposal

1. **A second build target in the same `docker/Dockerfile`**, `--target indic`. That keeps "one Dockerfile", and the CPU and GPU variants still work through `VARIANT`.
   ```
   docker build -f docker/Dockerfile --target main  --build-arg VARIANT=gpu -t kanglish-stt:gpu .
   docker build -f docker/Dockerfile --target indic --build-arg VARIANT=gpu -t kanglish-stt-indic:gpu .
   ```
2. **Pins for `indic`** (proposed; each one checked with a pip dry run before building, output logged in PROGRESS.md):
   - Python **3.10.x** (what the fork lists) on the same slim Debian base
   - NeMo fork installed from Git at the **full commit SHA**, never a branch name: `pip install "nemo_toolkit[asr] @ git+https://github.com/AI4Bharat/NeMo@<sha>"`
   - torch **2.3.1** (cu121 / cpu). That's the era NeMo 1.23 was tested against. The 610.88 driver runs CUDA 12.1 wheels.
   - `pytorch-lightning==2.2.5`, `numpy<2` (NeMo 1.23 predates NumPy 2), `huggingface_hub==0.23.2` (fork pin)
   - Full lock exported to `requirements/lock-indic-<variant>.txt`
3. **Same code, different environment.** The model sits behind `transcribe(audio) -> {text, words[...]}`
   (`src/kanglish_stt/models/base.py`). The IndicConformer adapter only imports what the fork provides.
   Shared code (audio, manifests, scoring, normaliser) is written to run on Python 3.10 and 3.11, and pytest runs in **both** images.
4. **Serving:** each image runs the same FastAPI app, picking the model with `STT_MODEL=indicconformer_kn|sravaani`.
   Swapping models means switching image or tag. The API, clients and scoring stay the same.
   `model_version` in every response includes the image tag and fork commit.
5. **Fine-tuning** IndicConformer (Phase 7) uses the `indic` image, locally or on a rented GPU.
6. **Same checks as the main image:** GPU smoke test, `network_audit.py` with `--network none`, and golden clips.

## Optional cheaper check first (your call)
Stock NeMo 3.0.0 still has the hybrid RNNT-CTC BPE model class. Before building `indic`, I could try a
**read-only load** of the `.nemo` file in the main image and transcribe the 5 golden clips, comparing against the fork later.
If the card's instructions are needed for a custom decoder or tokenizer, this will fail or give different output, and we use the fork.
This doesn't replace following the card. It only tells us whether we need two images long term.

## Risks
- Python 3.10, older torch and an unmaintained fork mean no security fixes for that image. Keep it offline (`--network none`) at inference.
- The fork may need `Cython`, `texterrors` or `youtokentome` built from source. The build stage includes `build-essential`.
- Lightning 2.2 with fp16 on 6 GB VRAM: OOM behaviour may differ from the main image. Phase 7 smoke-tests first.

## Decisions needed
1. Approve a build target in the same Dockerfile (recommended) or a separate `docker/Dockerfile.indic`.
2. Approve the proposed pins (Python 3.10, torch 2.3.1, Lightning 2.2.5, numpy<2), pending dry-run proof.
3. Try the read-only stock-NeMo load first: yes or no.
