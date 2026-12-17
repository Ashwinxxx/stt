# Third-party licences

Every open-source (and other third-party) component this repository uses: models, datasets, system software, fonts and
every Python package installed in the project's environments. Status 2026-11-28. **Not legal advice:** every row marked
**⚑** (copyleft, weak copyleft, or a vendor licence) and every **LEGAL REVIEW** must be checked before the product is
shipped or sold. Our own code is proprietary: [LICENSE](LICENSE). Attributions we must give: [NOTICE](NOTICE).

How this was made: the Python packages are read from the installed package metadata of the four environments (no
download); where a package's metadata is empty or wrong, its own licence file was read (noted in the row). Models and data:
[docs/MODELS_AND_LICENCES.md](docs/MODELS_AND_LICENCES.md), [docs/BENCHMARK_LICENCES.md](docs/BENCHMARK_LICENCES.md),
[docs/TRAINING_SOURCES.md](docs/TRAINING_SOURCES.md) hold the detail and the exact wording.

"Attribution" = keep the copyright and licence notice when the component (or a product containing it) is given to anyone.
Nothing is redistributed today: everything runs on our own machine.

Papers and BibTeX for every model, method and dataset listed here: [CITATIONS.bib](CITATIONS.bib); how to cite this
repository: [CITATION.cff](CITATION.cff).

## Summary of what needs care

| Component | Licence | Why it needs care | What to do |
|---|---|---|---|
| psycopg, psycopg-binary | LGPL-3.0 | copyleft library | use unmodified as a library; keep the notice; offer its source if we ship it |
| soxr (libsoxr) | LGPL-2.1+ | copyleft library | as psycopg |
| PyAV's bundled FFmpeg | LGPL-2.1+ build | copyleft library | keep the notice; never add GPL-only FFmpeg parts |
| certifi, tqdm | MPL-2.0 (tqdm: MPL-2.0 AND MIT) | weak copyleft, per file | unmodified: keep the notice |
| text-unidecode | Artistic-1.0 OR GPL | dual licence | use it under the Artistic License |
| wordfreq's word lists | code Apache-2.0; data CC BY-SA 4.0 (its metadata) | ShareAlike data used at run time (back-transliteration) | credit the data; **LEGAL REVIEW** whether our use is an adaptation |
| NVIDIA CUDA libraries (torch wheel, nvidia-*, cuda-toolkit, llama.cpp CUDA build), NVIDIA driver | NVIDIA EULAs | vendor licence | allowed to use; redistribution only under the EULA's conditions |
| Kathbath | CC0 / CC BY 4.0 / CC BY-SA 4.0 (sources disagree) | possibly ShareAlike | evaluation only; **LEGAL REVIEW** before any redistribution |
| IndicTTS Kannada | IIT Madras EULA vs CC BY-SA 4.0 | vendor terms, resale clause | evaluation only; **LEGAL REVIEW** |
| Training-only noises (some CC BY-SA) | CC BY-SA 3.0 / 4.0 | ShareAlike | used only for sv1_F, which is **not** released; sv1_D did not use them |
| Our own recordings | owned by the company | speaker consent | **LEGAL REVIEW**: every speaker consented to model training |

**No component with a non-commercial (NC) or no-derivatives (ND) licence is used.** No GPL-only package is installed.

## 1. Models

| Name | Version | What we use it for | Licence | Source | Attribution | Commercial use |
|---|---|---|---|---|---|---|
| SraVaani-1.0 (ARTPARK / IISc) | HF revision `a7254684`, rebuilt as NeMo fp32 | base model of sv1_D; gate and benchmark reference | MIT | https://huggingface.co/ARTPARK-IISc/SraVaani-1.0 | yes | yes |
| sv1_D (ours) | 2026-11-13, sha256 `4813b92d…` | **the STT model** | proprietary (ours), built from SraVaani-1.0 (MIT) and the data in §2 | – | credits of §1–2 | yes, with the credits |
| Silero VAD | ONNX, sha256 `1a153a22…` | end-of-speech confirmation | MIT | https://github.com/snakers4/silero-vad | yes | yes |
| Qwen3-4B-Instruct-2507 | Q4_K_M GGUF made here | the brain's LLM (Runamarga-LLM; served by llama-server) | Apache-2.0 | https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507 | yes (licence + notices) | yes |

Studied and removed (2026-11-21): SraVaani-0.5-live (MIT), IndicConformer Kannada (MIT), Smart Turn v3.2 (BSD-2-Clause),
TitaNet large (CC BY 4.0), DTLN (MIT), DeepFilterNet3 (MIT or Apache-2.0), RNNoise (BSD-3-Clause).

## 2. Datasets and audio sources

| Name | What we use it for | Licence | Source | Attribution | Commercial use |
|---|---|---|---|---|---|
| Our recordings (role-play loan calls, amount sheets) | training and testing | owned by the company | – | – | yes; **LEGAL REVIEW** of speaker consent |
| IndicVoices Kannada (AI4Bharat) | training (sv1_D: 0.47 h), natural-Kannada dev set, babble noise | CC BY 4.0 | https://huggingface.co/datasets/ai4bharat/IndicVoices | yes | yes |
| FLEURS kn_in test (Google) | evaluation only | CC BY 4.0 | https://huggingface.co/datasets/google/fleurs | yes | yes |
| Kathbath Kannada (AI4Bharat, IndicSUPERB) | evaluation only | CC0 / CC BY 4.0 / CC BY-SA 4.0 **⚑** | https://github.com/AI4Bharat/IndicSUPERB | yes | evaluation fine; **LEGAL REVIEW** |
| IndicTTS Kannada (IIT Madras; Vistaar split) | evaluation only | IITM EULA vs CC BY-SA 4.0 **⚑** | https://www.iitm.ac.in/donlab/tts/ , https://github.com/AI4Bharat/vistaar | yes | **LEGAL REVIEW** |
| Vaani (ARTPARK / IISc) | evaluation (English check) | CC BY 4.0 | https://huggingface.co/datasets/ARTPARK-IISc/Vaani-transcription-part | yes | yes |
| OpenAssistant oasst1 | the brain's Stage-1 LLM corpus (Runamarga-LLM) | Apache-2.0 | https://huggingface.co/datasets/OpenAssistant/oasst1 | yes | yes |
| DEMAND noise (benchmark and training scenes) | benchmark noise; training noise for sv1_F (not released) | CC BY 4.0 | https://doi.org/10.5281/zenodo.1227121 | yes | yes |
| Wikimedia Commons sounds (per-file list with sha1 kept locally) | benchmark and training noise | CC0, public domain, CC BY 3.0, CC BY-SA 3.0 / 4.0 **⚑** | https://commons.wikimedia.org | yes, per file | yes; ShareAlike files only in sv1_F (not released) |

RESPIN-S1.0 was not downloaded. Per-file credits of the noises: [docs/TRAINING_SOURCES.md](docs/TRAINING_SOURCES.md) and
[docs/BENCHMARK.md](docs/BENCHMARK.md).

## 3. System software, runtimes and native libraries

| Name | Version | What we use it for | Licence | Source | Attribution | Commercial use |
|---|---|---|---|---|---|---|
| Python | 3.11.18 | runtime | PSF-2.0 | https://www.python.org | yes | yes |
| PostgreSQL | 18.7 | project database | PostgreSQL License (permissive) | https://www.postgresql.org | yes | yes |
| NVIDIA driver | 610.88 | GPU | NVIDIA driver licence **⚑** | https://www.nvidia.com | – | yes (use) |
| NVIDIA CUDA 12.8 libraries (in torch, nvidia-* wheels) | 12.8 / 12.9 | GPU compute | NVIDIA CUDA EULA **⚑** | https://docs.nvidia.com/cuda/eula/ | per EULA | yes; redistribution per EULA |
| llama.cpp (llama-server) | b12377 (CPU and CUDA builds) | the brain's LLM server | MIT (CUDA build bundles NVIDIA libraries **⚑**) | https://github.com/ggml-org/llama.cpp | yes | yes |
| FFmpeg (inside PyAV) | 8.1.2 | audio decoding | LGPL-2.1+ **⚑** | https://ffmpeg.org | yes | yes, LGPL conditions |
| WebRTC audio processing (inside the LiveKit SDK) | in livekit 1.2.1 | echo canceller (AEC3) | BSD-3-Clause | https://webrtc.googlesource.com/src | yes | yes |
| libsoxr (inside soxr) | in soxr 1.1.0 | resampling | LGPL-2.1+ **⚑** | https://sourceforge.net/projects/soxr/ | yes | yes, LGPL conditions |
| libpq (inside psycopg-binary) | in psycopg-binary 3.2.13 | PostgreSQL client | PostgreSQL License | https://www.postgresql.org | yes | yes |
| ONNX Runtime | 1.22.1 | Silero VAD | MIT | https://github.com/microsoft/onnxruntime | yes | yes |

## 4. Fonts and browser assets

| Name | What we use it for | Licence | Source | Attribution | Commercial use |
|---|---|---|---|---|---|
| Inter (variable) | demo and dashboard pages | SIL Open Font License 1.1 (licence file next to the font) | https://github.com/rsms/inter | yes (keep the OFL file) | yes |
| Noto Sans Kannada (variable) | demo and dashboard pages | SIL Open Font License 1.1 (licence file next to the font) | https://github.com/notofonts/kannada | yes (keep the OFL file) | yes |

The pages use no third-party JavaScript or CSS libraries and load nothing from the internet.

## 5. Python packages (198)

Environments: `.venv` (main: service, gateway, bench, training), `.venv-ns` (echo-canceller worker), `.venv-brain` (the
brain's runtime), `.venv-llmtrain` (the brain's LLM training). "Use" names direct dependencies; "dependency" = installed
because another package needs it. Telemetry packages pulled in by NeMo (nv-one-logger, opentelemetry, wandb) are installed
but not configured, and the STT service runs with outbound network blocked (`scripts/tools/network_audit.py`).

| Package | Version | Environments | Use | Licence | Source | Attribution | Commercial use |
|---|---|---|---|---|---|---|---|
| absl-py | 2.5.1 | .venv | dependency | Apache-2.0 | https://github.com/abseil/abseil-py | yes (keep notice) | yes |
| accelerate | 1.16.0 | .venv-llmtrain | LLM training (brain repo) | Apache-2.0 | https://github.com/huggingface/accelerate | yes (keep notice) | yes |
| aiofiles | 25.1.0 | .venv-ns | dependency | Apache-2.0 | https://github.com/Tinche/aiofiles | yes (keep notice) | yes |
| aiohappyeyeballs | 2.7.1 | .venv | dependency | PSF-2.0 | https://github.com/aio-libs/aiohappyeyeballs | yes (keep notice) | yes |
| aiohttp | 3.14.5 | .venv | dependency | Apache-2.0 AND MIT | https://github.com/aio-libs/aiohttp | yes (keep notice) | yes |
| aiosignal | 1.4.0 | .venv | dependency | Apache-2.0 | https://github.com/aio-libs/aiosignal | yes (keep notice) | yes |
| aistore | 2.1.0 | .venv | dependency | MIT | https://aistore.nvidia.com | yes (keep notice) | yes |
| annotated-doc | 0.0.5 | .venv, .venv-llmtrain | dependency | MIT | https://github.com/fastapi/annotated-doc | yes (keep notice) | yes |
| annotated-types | 0.8.0 | .venv, .venv-llmtrain | dependency | MIT | https://github.com/annotated-types/annotated-types | yes (keep notice) | yes |
| antlr4-python3-runtime | 4.9.3 | .venv | dependency | BSD | https://www.antlr.org | yes (keep notice) | yes |
| anyio | 4.16.0 | .venv, .venv-llmtrain | dependency | MIT | https://github.com/agronholm/anyio | yes (keep notice) | yes |
| appdirs | 1.4.4 | .venv-ns | dependency | MIT | https://github.com/ActiveState/appdirs | yes (keep notice) | yes |
| attrs | 26.1.0 | .venv | dependency | MIT | https://www.attrs.org/ | yes (keep notice) | yes |
| audiolab | 0.5.2 | .venv-ns | dependency | Apache-2.0 | https://github.com/pengzhendong/audiolab | yes (keep notice) | yes |
| audioread | 3.1.0 | .venv | dependency | MIT | https://github.com/beetbox/audioread | yes (keep notice) | yes |
| av | 18.1.0 | .venv, .venv-ns | audio decoding (bundled FFmpeg), codec variants | BSD-3-Clause **⚑** | https://github.com/PyAV-Org/PyAV | yes (keep notice) | yes; bundles FFmpeg (LGPL-2.1+ build): keep its notice; no GPL parts may be added |
| bitsandbytes | 0.50.2 | .venv-llmtrain | 4-bit training (brain repo) | MIT | https://github.com/bitsandbytes-foundation/bitsandbytes | yes (keep notice) | yes |
| braceexpand | 0.1.7 | .venv | dependency | MIT | https://github.com/trendels/braceexpand | yes (keep notice) | yes |
| certifi | 2026.10.23 | .venv, .venv-ns | dependency | MPL-2.0 **⚑** | https://github.com/certifi/python-certifi | yes (keep notice) | yes; MPL-2.0 (weak copyleft, file level): unmodified, keep the notice |
| cffi | 2.1.1 | .venv, .venv-ns | dependency | MIT-0 | https://github.com/python-cffi/cffi | yes (keep notice) | yes |
| charset-normalizer | 3.5.2 | .venv, .venv-ns | dependency | MIT | https://github.com/jawah/charset_normalizer/blob/master/CHANGELOG.md | yes (keep notice) | yes |
| click | 8.5.0 | .venv, .venv-ns, .venv-llmtrain | dependency | BSD-3-Clause | https://github.com/pallets/click/ | yes (keep notice) | yes |
| cloudpickle | 3.1.2 | .venv | dependency | BSD | https://github.com/cloudpipe/cloudpickle | yes (keep notice) | yes |
| colorama | 0.4.6 | .venv, .venv-ns, .venv-brain, .venv-llmtrain | dependency | BSD | https://github.com/tartley/colorama | yes (keep notice) | yes |
| coloredlogs | 15.0.1 | .venv | dependency | MIT | https://coloredlogs.readthedocs.io | yes (keep notice) | yes |
| contourpy | 1.3.3 | .venv-ns | dependency | BSD | https://github.com/contourpy/contourpy | yes (keep notice) | yes |
| cuda-bindings | 12.9.10 | .venv | dependency | Apache-2.0 | https://github.com/NVIDIA/cuda-python | yes (keep notice) | yes |
| cuda-core | 1.2.2 | .venv | dependency | Apache-2.0 | https://nvidia.github.io/cuda-python/ | yes (keep notice) | yes |
| cuda-pathfinder | 1.8.5 | .venv | dependency | Apache-2.0 | https://github.com/NVIDIA/cuda-python | yes (keep notice) | yes |
| cuda-toolkit | 12.8.2.0 | .venv | CUDA 12.8 parts for numba-cuda | NVIDIA CUDA Toolkit EULA (meta-package, no licence in its metadata) **⚑** | https://developer.nvidia.com/cuda-toolkit | yes (keep notice) | yes, under the EULA's conditions; NVIDIA EULA |
| cwevals | 0.0.1b1 | .venv | dependency | Apache-2.0 | https://github.com/wandb/core | yes (keep notice) | yes |
| cycler | 0.12.1 | .venv-ns | dependency | BSD | https://matplotlib.org/cycler/ | yes (keep notice) | yes |
| cytoolz | 1.2.0 | .venv | dependency | BSD-3-Clause | https://github.com/pytoolz/cytoolz | yes (keep notice) | yes |
| datasets | 5.1.0 | .venv, .venv-llmtrain | datasets (NeMo, brain training) | Apache-2.0 | https://github.com/huggingface/datasets | yes (keep notice) | yes |
| decorator | 5.3.1 | .venv | dependency | BSD-2-Clause | https://pypi.org/project/decorator/ | yes (keep notice) | yes |
| DeepFilterLib | 0.5.6 | .venv-ns | dependency | MIT OR Apache-2.0 (its LICENSE-MIT / LICENSE-APACHE files) | https://pypi.org/project/DeepFilterLib/ | yes (keep notice) | yes |
| DeepFilterNet | 0.5.6 | .venv-ns | studied noise suppressor (removed from the pipeline; still installed in .venv-ns) | MIT | https://github.com/Rikorose/DeepFilterNet | yes (keep notice) | yes |
| dill | 0.4.1 | .venv, .venv-llmtrain | dependency | BSD | https://github.com/uqfoundation/dill | yes (keep notice) | yes |
| distro | 1.9.0 | .venv | dependency | Apache-2.0 | https://github.com/python-distro/distro | yes (keep notice) | yes |
| einops | 0.8.2 | .venv | dependency | MIT | https://github.com/arogozhnikov/einops | yes (keep notice) | yes |
| fastapi | 0.115.12 | .venv | STT service, gateway, demo, dashboard | MIT | https://github.com/fastapi/fastapi | yes (keep notice) | yes |
| filelock | 4.2.4 | .venv, .venv-ns, .venv-llmtrain | dependency | MIT | https://github.com/tox-dev/py-filelock | yes (keep notice) | yes |
| flatbuffers | 25.12.19 | .venv, .venv-ns | dependency | Apache-2.0 | https://google.github.io/flatbuffers/ | yes (keep notice) | yes |
| fonttools | 4.68.0 | .venv-ns | dependency | MIT | https://github.com/fonttools/fonttools | yes (keep notice) | yes |
| frozenlist | 1.8.0 | .venv | dependency | Apache-2.0 | https://github.com/aio-libs/frozenlist | yes (keep notice) | yes |
| fsspec | 2025.12.0 | .venv, .venv-ns, .venv-llmtrain | dependency | BSD-3-Clause | https://github.com/fsspec/filesystem_spec | yes (keep notice) | yes |
| ftfy | 6.3.1 | .venv, .venv-brain | text clean-up (brain) | Apache-2.0 | https://ftfy.readthedocs.io/en/latest/ | yes (keep notice) | yes |
| googleapis-common-protos | 1.76.0 | .venv | dependency | Apache-2.0 | https://github.com/googleapis/google-cloud-python/tree/main/packages/googleapis-common-protos | yes (keep notice) | yes |
| grpcio | 1.85.1 | .venv | dependency | Apache-2.0 | https://grpc.io | yes (keep notice) | yes |
| h11 | 0.16.0 | .venv, .venv-llmtrain | dependency | MIT | https://github.com/python-hyper/h11 | yes (keep notice) | yes |
| hf-xet | 1.8.0 | .venv, .venv-llmtrain | dependency | Apache-2.0 | https://github.com/huggingface/xet-core | yes (keep notice) | yes |
| httpcore | 1.0.9 | .venv | dependency | BSD-3-Clause | https://www.encode.io/httpcore/ | yes (keep notice) | yes |
| httpcore2 | 2.16.0 | .venv, .venv-llmtrain | dependency | BSD-3-Clause | https://github.com/pydantic/httpx2 | yes (keep notice) | yes |
| httptools | 0.9.0 | .venv | dependency | MIT | https://github.com/MagicStack/httptools | yes (keep notice) | yes |
| httpx | 0.28.1 | .venv | HTTP client (tests, fake calls) | BSD | https://github.com/encode/httpx | yes (keep notice) | yes |
| httpx2 | 2.16.0 | .venv, .venv-llmtrain | dependency | BSD-3-Clause | https://github.com/pydantic/httpx2 | yes (keep notice) | yes |
| huggingface_hub | 2.4.0 | .venv, .venv-llmtrain | model download (only with approval) | Apache-2.0 | https://github.com/huggingface/huggingface_hub | yes (keep notice) | yes |
| humanfriendly | 10.0 | .venv | dependency | MIT | https://humanfriendly.readthedocs.io | yes (keep notice) | yes |
| humanize | 4.16.0 | .venv, .venv-ns | dependency | MIT | https://github.com/python-humanize/humanize | yes (keep notice) | yes |
| hydra-core | 1.3.2 | .venv | NeMo configs | MIT | https://github.com/facebookresearch/hydra | yes (keep notice) | yes |
| idna | 3.20 | .venv, .venv-ns, .venv-llmtrain | dependency | BSD-3-Clause | https://github.com/kjd/idna | yes (keep notice) | yes |
| indic_numtowords | 1.1.0 | .venv | NeMo text normalisation dependency | MIT | https://github.com/AI4Bharat/indic-numtowords | yes (keep notice) | yes |
| iniconfig | 2.3.1 | .venv, .venv-brain | dependency | MIT | https://github.com/pytest-dev/iniconfig | yes (keep notice) | yes |
| intervaltree | 3.2.1 | .venv | dependency | Apache-2.0 | https://github.com/chaimleib/intervaltree | yes (keep notice) | yes |
| Jinja2 | 3.1.6 | .venv, .venv-ns, .venv-llmtrain | dependency | BSD | https://github.com/pallets/jinja/ | yes (keep notice) | yes |
| joblib | 1.6.0 | .venv | dependency | BSD-3-Clause | https://joblib.readthedocs.io | yes (keep notice) | yes |
| kaldialign | 0.12.0 | .venv | alignment (NeMo) | Apache-2.0 | https://github.com/pzelasko/kaldialign | yes (keep notice) | yes |
| kiwisolver | 1.5.1 | .venv-ns | dependency | BSD | https://github.com/nucleic/kiwi | yes (keep notice) | yes |
| langcodes | 3.5.1 | .venv, .venv-brain | language codes (wordfreq) | MIT | https://github.com/georgkrause/langcodes | yes (keep notice) | yes |
| lazy-loader | 0.6 | .venv | dependency | BSD-3-Clause | https://scientific-python.org/specs/spec-0001/ | yes (keep notice) | yes |
| lhotse | 1.33.0 | .venv | NeMo data loading | Apache-2.0 | https://pypi.org/project/lhotse/ | yes (keep notice) | yes |
| librosa | 0.11.0 | .venv | audio features (bench, studies) | ISC | https://librosa.org | yes (keep notice) | yes |
| lightning | 2.4.0 | .venv | training loop (NeMo) | Apache-2.0 | https://github.com/Lightning-AI/lightning | yes (keep notice) | yes |
| lightning-utilities | 0.15.3 | .venv | dependency | Apache-2.0 | https://github.com/Lightning-AI/utilities | yes (keep notice) | yes |
| livekit | 1.2.1 | .venv-ns | WebRTC AEC3 (echo canceller worker) | Apache-2.0 | https://github.com/livekit/python-sdks/ | yes (keep notice) | yes |
| llvmlite | 0.50.0 | .venv | dependency | BSD-2-Clause (its LICENSE file; bundled LLVM: Apache-2.0 with LLVM exception) | https://llvmlite.readthedocs.io | yes (keep notice) | yes |
| locate | 1.1.1 | .venv, .venv-brain | dependency | MIT (its LICENSE file; its package classifier is wrong) | https://github.com/AutoActuary/locate | yes (keep notice) | yes |
| loguru | 0.8.0 | .venv-ns | dependency | MIT | https://github.com/Delgan/loguru | yes (keep notice) | yes |
| lxml | 6.1.3 | .venv | dependency | BSD-3-Clause | https://lxml.de/ | yes (keep notice) | yes |
| Markdown | 3.11.2 | .venv | dependency | BSD-3-Clause | https://Python-Markdown.github.io/ | yes (keep notice) | yes |
| markdown-it-py | 4.2.0 | .venv, .venv-llmtrain | dependency | MIT | https://github.com/executablebooks/markdown-it-py | yes (keep notice) | yes |
| MarkupSafe | 3.0.3 | .venv, .venv-ns, .venv-llmtrain | dependency | BSD-3-Clause | https://github.com/pallets/markupsafe/ | yes (keep notice) | yes |
| matplotlib | 3.11.2 | .venv-ns | plots (.venv-ns) | PSF-2.0 | https://matplotlib.org | yes (keep notice) | yes |
| mdurl | 0.1.2 | .venv, .venv-llmtrain | dependency | MIT | https://github.com/executablebooks/mdurl | yes (keep notice) | yes |
| ml_dtypes | 0.6.0 | .venv | dependency | Apache-2.0 | https://github.com/jax-ml/ml_dtypes | yes (keep notice) | yes |
| more-itertools | 11.2.1 | .venv | dependency | MIT | https://github.com/more-itertools/more-itertools | yes (keep notice) | yes |
| mpmath | 1.3.0 | .venv, .venv-ns, .venv-llmtrain | dependency | BSD | https://mpmath.org/ | yes (keep notice) | yes |
| msgpack | 1.2.4 | .venv, .venv-brain | dependency | Apache-2.0 | https://msgpack.org/ | yes (keep notice) | yes |
| msgspec | 0.22.0 | .venv | dependency | BSD-3-Clause | https://msgspec.dev | yes (keep notice) | yes |
| multidict | 7.2.1 | .venv | dependency | Apache-2.0 | https://github.com/aio-libs/multidict | yes (keep notice) | yes |
| multiprocess | 0.70.19 | .venv, .venv-llmtrain | dependency | BSD | https://github.com/uqfoundation/multiprocess | yes (keep notice) | yes |
| narwhals | 2.28.0 | .venv | dependency | MIT | https://github.com/narwhals-dev/narwhals | yes (keep notice) | yes |
| nemo-toolkit | 3.0.0 | .venv | model runtime and training (sv1_D) | Apache-2.0 | https://github.com/NVIDIA-NeMo/NeMo | yes (keep notice) | yes |
| networkx | 3.6.1 | .venv, .venv-ns, .venv-llmtrain | dependency | BSD-3-Clause | https://networkx.org/ | yes (keep notice) | yes |
| numba | 0.68.1 | .venv | dependency | BSD | https://numba.pydata.org | yes (keep notice) | yes |
| numba-cuda | 0.30.4 | .venv | RNN-T / TDT loss kernels (training) | BSD-2-Clause | https://nvidia.github.io/numba-cuda/ | yes (keep notice) | yes |
| numpy | 2.4.6 | .venv, .venv-ns, .venv-llmtrain | arrays | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | https://numpy.org | yes (keep notice) | yes |
| nv-one-logger-core | 2.3.1 | .venv | NeMo telemetry dependency (no exporter configured; network blocked) | Apache-2.0 | https://pypi.org/project/nv-one-logger-core/ | yes (keep notice) | yes |
| nv-one-logger-pytorch-lightning-integration | 2.3.1 | .venv | dependency | Apache-2.0 | https://pypi.org/project/nv-one-logger-pytorch-lightning-integration/ | yes (keep notice) | yes |
| nv-one-logger-training-telemetry | 2.3.1 | .venv | dependency | Apache-2.0 | https://pypi.org/project/nv-one-logger-training-telemetry/ | yes (keep notice) | yes |
| nvidia-cuda-cccl-cu12 | 12.8.90 | .venv | dependency | NVIDIA CUDA Toolkit EULA **⚑** | https://developer.nvidia.com/cuda-zone | yes (keep notice) | yes, under the EULA's conditions; NVIDIA EULA |
| nvidia-cuda-nvcc-cu12 | 12.8.93 | .venv | dependency | NVIDIA CUDA Toolkit EULA **⚑** | https://developer.nvidia.com/cuda-zone | yes (keep notice) | yes, under the EULA's conditions; NVIDIA EULA |
| nvidia-cuda-nvrtc-cu12 | 12.8.93 | .venv | dependency | NVIDIA CUDA Toolkit EULA **⚑** | https://developer.nvidia.com/cuda-zone | yes (keep notice) | yes, under the EULA's conditions; NVIDIA EULA |
| nvidia-cuda-runtime-cu12 | 12.8.90 | .venv | dependency | NVIDIA CUDA Toolkit EULA **⚑** | https://developer.nvidia.com/cuda-zone | yes (keep notice) | yes, under the EULA's conditions; NVIDIA EULA |
| nvidia-nvjitlink-cu12 | 12.9.86 | .venv | dependency | NVIDIA CUDA Toolkit EULA **⚑** | https://developer.nvidia.com/cuda-zone | yes (keep notice) | yes, under the EULA's conditions; NVIDIA EULA |
| omegaconf | 2.3.0 | .venv | NeMo configs | BSD | https://github.com/omry/omegaconf | yes (keep notice) | yes |
| onnx | 1.23.2 | .venv | dependency | Apache-2.0 | https://onnx.ai/ | yes (keep notice) | yes |
| onnxruntime | 1.22.1 | .venv, .venv-ns | Silero VAD on the CPU | MIT | https://onnxruntime.ai | yes (keep notice) | yes |
| opentelemetry-api | 1.45.2 | .venv | dependency | Apache-2.0 | https://github.com/open-telemetry/opentelemetry-python/tree/main/opentelemetry-api | yes (keep notice) | yes |
| opentelemetry-exporter-http-transport | 0.66b2 | .venv | dependency | Apache-2.0 | https://github.com/open-telemetry/opentelemetry-python/tree/main/exporter/opentelemetry-exporter-http-transport | yes (keep notice) | yes |
| opentelemetry-exporter-otlp-common | 0.66b2 | .venv | dependency | Apache-2.0 | https://github.com/open-telemetry/opentelemetry-python/tree/main/exporter/opentelemetry-exporter-otlp-common | yes (keep notice) | yes |
| opentelemetry-exporter-otlp-proto-common | 1.45.2 | .venv | dependency | Apache-2.0 | https://github.com/open-telemetry/opentelemetry-python/tree/main/exporter/opentelemetry-exporter-otlp-proto-common | yes (keep notice) | yes |
| opentelemetry-exporter-otlp-proto-http | 1.45.2 | .venv | dependency | Apache-2.0 | https://github.com/open-telemetry/opentelemetry-python/tree/main/exporter/opentelemetry-exporter-otlp-proto-http | yes (keep notice) | yes |
| opentelemetry-proto | 1.45.2 | .venv | dependency | Apache-2.0 | https://github.com/open-telemetry/opentelemetry-python/tree/main/opentelemetry-proto | yes (keep notice) | yes |
| opentelemetry-sdk | 1.45.2 | .venv | NeMo telemetry dependency (not configured) | Apache-2.0 | https://github.com/open-telemetry/opentelemetry-python/tree/main/opentelemetry-sdk | yes (keep notice) | yes |
| opentelemetry-semantic-conventions | 0.66b2 | .venv | dependency | Apache-2.0 | https://github.com/open-telemetry/opentelemetry-python/tree/main/opentelemetry-semantic-conventions | yes (keep notice) | yes |
| overrides | 7.7.0 | .venv | dependency | Apache License, Version 2.0 | https://github.com/mkorpela/overrides | yes (keep notice) | yes |
| packaging | 24.2 | .venv, .venv-ns, .venv-brain, .venv-llmtrain | dependency | Apache-2.0 / BSD | https://github.com/pypa/packaging | yes (keep notice) | yes |
| pandas | 3.1.0 | .venv, .venv-llmtrain | tables (studies, datasets) | BSD-3-Clause | https://pandas.pydata.org | yes (keep notice) | yes |
| peft | 0.22.0 | .venv-llmtrain | LoRA / DoRA training (brain repo) | Apache-2.0 | https://github.com/huggingface/peft | yes (keep notice) | yes |
| pillow | 13.0.0 | .venv, .venv-ns | dependency | MIT-CMU | https://python-pillow.org | yes (keep notice) | yes |
| platformdirs | 4.14.3 | .venv | dependency | MIT | https://github.com/tox-dev/platformdirs | yes (keep notice) | yes |
| pluggy | 1.7.0 | .venv, .venv-brain | dependency | MIT | https://github.com/pytest-dev/pluggy | yes (keep notice) | yes |
| pooch | 1.9.0 | .venv | dependency | BSD-3-Clause | https://github.com/fatiando/pooch | yes (keep notice) | yes |
| portalocker | 4.4.2 | .venv | dependency | BSD-3-Clause | https://github.com/wolph/portalocker/ | yes (keep notice) | yes |
| propcache | 0.5.4 | .venv | dependency | Apache-2.0 | https://github.com/aio-libs/propcache | yes (keep notice) | yes |
| protobuf | 7.36.2 | .venv, .venv-ns | dependency | 3-Clause BSD License | https://developers.google.com/protocol-buffers/ | yes (keep notice) | yes |
| psutil | 7.2.2 | .venv-llmtrain | dependency | BSD-3-Clause | https://github.com/giampaolo/psutil | yes (keep notice) | yes |
| psycopg | 3.2.13 | .venv, .venv-brain | PostgreSQL driver | LGPL-3.0-only **⚑** | https://psycopg.org/psycopg3/ | yes (keep notice) | yes; LGPL: used unmodified as a library (dynamic linking); keep the notice; ship source on request if redistributed |
| psycopg-binary | 3.2.13 | .venv, .venv-brain | PostgreSQL driver (binary) | LGPL-3.0-only **⚑** | https://psycopg.org/psycopg3/ | yes (keep notice) | yes; LGPL, bundles libpq (PostgreSQL licence): as psycopg |
| pyarrow | 26.0.0 | .venv, .venv-llmtrain | dependency | Apache-2.0 | https://arrow.apache.org/ | yes (keep notice) | yes |
| pycparser | 3.12 | .venv, .venv-ns | dependency | BSD-3-Clause | https://github.com/eliben/pycparser | yes (keep notice) | yes |
| pydantic | 2.14.2 | .venv, .venv-llmtrain | dependency | MIT | https://github.com/pydantic/pydantic | yes (keep notice) | yes |
| pydantic_core | 2.50.2 | .venv, .venv-llmtrain | dependency | MIT | https://github.com/pydantic/pydantic | yes (keep notice) | yes |
| Pygments | 2.21.0 | .venv, .venv-brain, .venv-llmtrain | dependency | BSD-2-Clause | https://pygments.org | yes (keep notice) | yes |
| pyparsing | 3.3.3 | .venv-ns | dependency | MIT | https://github.com/pyparsing/pyparsing/ | yes (keep notice) | yes |
| pypdf | 6.21.4 | .venv | reading the transcript PDFs | BSD-3-Clause | https://github.com/py-pdf/pypdf | yes (keep notice) | yes |
| pyreadline3 | 3.5.6 | .venv | dependency | BSD | https://github.com/pyreadline3/pyreadline3 | yes (keep notice) | yes |
| pyrnnoise | 0.4.5 | .venv-ns | studied noise suppressor (removed; still installed in .venv-ns) | Apache-2.0 (its LICENSE file; RNNoise itself BSD-3-Clause) | https://github.com/pengzhendong/pyrnnoise | yes (keep notice) | yes |
| pytest | 8.3.5 | .venv, .venv-brain | tests | MIT | https://docs.pytest.org/en/latest/ | yes (keep notice) | yes |
| python-dateutil | 4.0.0 | .venv, .venv-ns, .venv-llmtrain | dependency | BSD-3-Clause | https://github.com/dateutil/dateutil | yes (keep notice) | yes |
| python-dotenv | 1.2.4 | .venv, .venv-brain | secrets from .env | BSD-3-Clause | https://github.com/theskumar/python-dotenv | yes (keep notice) | yes |
| pytorch-lightning | 2.6.6 | .venv | training loop (NeMo) | Apache-2.0 | https://github.com/Lightning-AI/lightning | yes (keep notice) | yes |
| PyYAML | 6.0.3 | .venv, .venv-brain, .venv-llmtrain | configs | MIT | https://pyyaml.org/ | yes (keep notice) | yes |
| regex | 2026.9.29 | .venv, .venv-brain, .venv-llmtrain | regular expressions | Apache-2.0 AND CNRI-Python | https://github.com/mrabarnett/mrab-regex | yes (keep notice) | yes |
| requests | 2.34.2 | .venv, .venv-ns | dependency | Apache-2.0 | https://github.com/psf/requests | yes (keep notice) | yes |
| rich | 15.0.0 | .venv, .venv-llmtrain | dependency | MIT | https://github.com/Textualize/rich | yes (keep notice) | yes |
| sacrebleu | 2.6.0 | .venv | NeMo metric dependency | Apache-2.0 | https://github.com/mjpost/sacrebleu | yes (keep notice) | yes |
| safetensors | 0.8.0 | .venv, .venv-llmtrain | model weights | Apache-2.0 | https://github.com/huggingface/safetensors | yes (keep notice) | yes |
| scikit-learn | 1.9.1 | .venv | turn-end study models | BSD-3-Clause | https://scikit-learn.org | yes (keep notice) | yes |
| scipy | 1.17.1 | .venv, .venv-ns | signal processing | BSD | https://scipy.org/ | yes (keep notice) | yes |
| sentencepiece | 0.2.2 | .venv, .venv-llmtrain | BPE tokenizer | Apache-2.0 | https://github.com/google/sentencepiece | yes (keep notice) | yes |
| setuptools | 84.2.1 | .venv | dependency | MIT | https://github.com/pypa/setuptools | yes (keep notice) | yes |
| shellingham | 1.5.4 | .venv, .venv-llmtrain | dependency | ISC | https://github.com/sarugaku/shellingham | yes (keep notice) | yes |
| smart_open | 9.0.1 | .venv, .venv-ns | dependency | MIT | https://github.com/piskvorky/smart_open | yes (keep notice) | yes |
| sniffio | 1.3.1 | .venv | dependency | MIT / Apache-2.0 | https://github.com/python-trio/sniffio | yes (keep notice) | yes |
| sortedcontainers | 2.4.0 | .venv | dependency | Apache-2.0 | https://www.grantjenks.com/docs/sortedcontainers/ | yes (keep notice) | yes |
| soundfile | 0.13.1 | .venv, .venv-ns | WAV / FLAC reading | BSD | https://github.com/bastibe/python-soundfile | yes (keep notice) | yes |
| soxr | 1.1.0 | .venv, .venv-ns | resampling | LGPL-2.1-or-later **⚑** | https://github.com/dofuuz/python-soxr | yes (keep notice) | yes; LGPL-2.1+: used unmodified as a library; keep the notice |
| starlette | 0.46.2 | .venv | web framework under FastAPI | BSD-3-Clause | https://github.com/encode/starlette | yes (keep notice) | yes |
| StrEnum | 0.4.15 | .venv | dependency | MIT | https://github.com/irgeek/StrEnum | yes (keep notice) | yes |
| sympy | 1.14.0 | .venv, .venv-ns, .venv-llmtrain | dependency | BSD | https://sympy.org | yes (keep notice) | yes |
| tabulate | 0.10.0 | .venv | dependency | MIT | https://github.com/astanin/python-tabulate | yes (keep notice) | yes |
| tenacity | 9.2.1 | .venv | dependency | Apache-2.0 | https://github.com/jd/tenacity | yes (keep notice) | yes |
| tensorboard | 2.21.0 | .venv | training logs | Apache-2.0 | https://github.com/tensorflow/tensorboard | yes (keep notice) | yes |
| tensorboard-data-server | 0.7.2 | .venv | dependency | Apache-2.0 | https://github.com/tensorflow/tensorboard/tree/master/tensorboard/data/server | yes (keep notice) | yes |
| text-unidecode | 1.3 | .venv | dependency | Artistic-1.0 OR GPL-1.0-or-later (dual; we use it under the Artistic License) **⚑** | https://github.com/kmike/text-unidecode/ | yes (keep notice) | yes; dual Artistic / GPL: use it under the Artistic License |
| text2num | 3.1.0 | .venv | NeMo dependency | MIT | https://github.com/allo-media/text2num | yes (keep notice) | yes |
| threadpoolctl | 3.7.0 | .venv | dependency | BSD-3-Clause | https://github.com/joblib/threadpoolctl | yes (keep notice) | yes |
| tokenizers | 0.23.3 | .venv, .venv-llmtrain | dependency | Apache-2.0 | https://github.com/huggingface/tokenizers | yes (keep notice) | yes |
| toml | 0.10.2 | .venv | dependency | MIT | https://github.com/uiri/toml | yes (keep notice) | yes |
| toolz | 1.2.0 | .venv | dependency | BSD-3-Clause | https://github.com/pytoolz/toolz | yes (keep notice) | yes |
| torch | 2.9.1+cu128 | .venv, .venv-ns, .venv-llmtrain | tensor runtime, GPU | BSD-3-Clause (wheel bundles NVIDIA CUDA libraries: NVIDIA EULA) **⚑** | https://pytorch.org | yes (keep notice) | yes, under the EULA's conditions; bundled NVIDIA libraries under the NVIDIA EULA: redistribution only under its conditions |
| torchaudio | 2.1.2+cpu | .venv-ns | audio for the echo-canceller environment | BSD | https://github.com/pytorch/audio | yes (keep notice) | yes |
| torchmetrics | 1.9.0 | .venv | dependency | Apache-2.0 | https://github.com/Lightning-AI/torchmetrics | yes (keep notice) | yes |
| tqdm | 4.70.1 | .venv, .venv-ns, .venv-llmtrain | progress bars | MPL-2.0 AND MIT **⚑** | https://tqdm.github.io | yes (keep notice) | yes; MPL-2.0 AND MIT: unmodified, keep the notice |
| transformers | 5.22.1 | .venv, .venv-llmtrain | LLM training (brain repo) / NeMo dependency | Apache 2.0 License | https://github.com/huggingface/transformers | yes (keep notice) | yes |
| trl | 1.18.2 | .venv-llmtrain | LLM training (brain repo) | Apache-2.0 | https://github.com/huggingface/trl | yes (keep notice) | yes |
| truststore | 0.10.5 | .venv, .venv-llmtrain | dependency | MIT | https://github.com/sethmlarson/truststore | yes (keep notice) | yes |
| typer | 0.27.3 | .venv, .venv-llmtrain | dependency | MIT | https://github.com/fastapi/typer | yes (keep notice) | yes |
| types-protobuf | 7.35.1.20260906 | .venv-ns | dependency | Apache-2.0 | https://github.com/python/typeshed | yes (keep notice) | yes |
| typing_extensions | 4.16.0 | .venv, .venv-ns, .venv-brain, .venv-llmtrain | dependency | PSF-2.0 | https://github.com/python/typing_extensions | yes (keep notice) | yes |
| typing-inspection | 0.4.4 | .venv, .venv-llmtrain | dependency | MIT | https://github.com/pydantic/typing-inspection | yes (keep notice) | yes |
| tzdata | 2026.6 | .venv, .venv-ns, .venv-brain, .venv-llmtrain | dependency | Apache-2.0 | https://github.com/python/tzdata | yes (keep notice) | yes |
| urllib3 | 2.8.0 | .venv, .venv-ns | dependency | MIT | https://github.com/urllib3/urllib3/blob/main/CHANGES.rst | yes (keep notice) | yes |
| uvicorn | 0.34.2 | .venv | web server | BSD-3-Clause | https://www.uvicorn.org/ | yes (keep notice) | yes |
| wandb | 0.31.0 | .venv | NeMo dependency (not used; no account, network blocked) | MIT | https://github.com/wandb/wandb | yes (keep notice) | yes |
| watchfiles | 1.3.0 | .venv | dependency | MIT | https://github.com/samuelcolvin/watchfiles | yes (keep notice) | yes |
| wcwidth | 0.9.4 | .venv, .venv-brain | dependency | MIT | https://github.com/jquast/wcwidth | yes (keep notice) | yes |
| webdataset | 1.0.2 | .venv | dependency | BSD-3-Clause | https://github.com/webdataset/webdataset | yes (keep notice) | yes |
| websockets | 17.4 | .venv | WebSocket client / server | BSD-3-Clause | https://github.com/python-websockets/websockets | yes (keep notice) | yes |
| Werkzeug | 3.1.9 | .venv | dependency | BSD-3-Clause | https://github.com/pallets/werkzeug/ | yes (keep notice) | yes |
| whisper_normalizer | 1.0.0 | .venv | dependency | MIT | https://kurianbenoy.github.io/whisper_normalizer/ | yes (keep notice) | yes |
| win32_setctime | 1.2.1 | .venv-ns | dependency | MIT | https://github.com/Delgan/win32-setctime | yes (keep notice) | yes |
| wordfreq | 3.1.1 | .venv, .venv-brain | English word frequencies (back-transliteration) | Apache-2.0 | https://github.com/rspeer/wordfreq/ | yes (keep notice) | yes |
| wrapt | 2.5.2 | .venv, .venv-ns | dependency | BSD-2-Clause | https://github.com/GrahamDumpleton/wrapt | yes (keep notice) | yes |
| xxhash | 4.0.2 | .venv, .venv-llmtrain | dependency | BSD-2-Clause | https://github.com/ifduyue/python-xxhash | yes (keep notice) | yes |
| yarl | 1.25.1 | .venv | dependency | Apache-2.0 | https://github.com/aio-libs/yarl | yes (keep notice) | yes |
