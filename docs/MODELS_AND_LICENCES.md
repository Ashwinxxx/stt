# Models, data, noise sources and tools: licences and credits

Everything the project keeps, 2026-11-19. Files are git-ignored and stay on D:; nothing here is redistributed.
**Not legal advice:** every entry marked **LEGAL REVIEW** or **UNCLEAR** must be checked before a commercial launch.
Detail for benchmarks: [BENCHMARK_LICENCES.md](BENCHMARK_LICENCES.md); training-only noises:
[TRAINING_SOURCES.md](TRAINING_SOURCES.md); benchmark noises: [BENCHMARK.md](BENCHMARK.md#background-sounds-databenchnoise_sources-downloaded-2026-11-16-with-the-owners-approval).

Use: **prod** = in the STT v1 / gateway call path; **fallback** = configured alternative; **dev** = studies, voice
tool, benchmark, training only.

## 1. Speech models

| Model | Version | Source | Licence | Commercial use | Size | sha256 | Location | Use | Purpose |
|---|---|---|---|---|---|---|---|---|---|
| **sv1_D** (our fine-tune) | 2026-11-13, step 832 | trained here from SraVaani-1.0 | MIT (base) + training data below | yes, with the credits below; IndicVoices CC BY 4.0 credit | 1.7 GB | `4813b92da6860809f51f7a4606ee37b1f983ed7c1cb92fd8efcdb26cfae5203d` | `models/finetuned/sv1_D.nemo` | **prod** | STT v1 |
| sv1_E2 (our fine-tune) — **deleted from disk 2026-11-21** (owner OK; recipe configs/finetune/sv1_E2.yaml in git tag stt-pre-cleanup) | 2026-11-13 | trained here | as sv1_D | as sv1_D | 1.7 GB | `18bfce4df1c42384de8cb4c58f5f0868c9f96575c35308f3006a88d315e8eee2` | `models/finetuned/sv1_E2.nemo` | fallback | alternative STT |
| SraVaani-1.0 (rebuilt as NeMo fp32) — the TorchScript export (`models/sravaani_1/`) was **deleted 2026-11-21** (owner OK); the NeMo copy is kept and is the gate / bench reference | HF rev `a7254684` | https://huggingface.co/ARTPARK-IISc/SraVaani-1.0 | MIT (model card) | yes, keep the MIT notice | 1.7 GB / 867 MB | `d271e858cc3f1033d3495d64d9092c41e735a1f595acd85916985714c98cfa3d` (NeMo) / `789a21b6df8b0bb2ea2cc1c120edbfd4b898d3a26e6c6673cca45d14b64a47f2` (`model-asr.fp16.ts`) | `models/sravaani1_nemo/`, `models/sravaani_1/` | dev (base of sv1_D) | base model, gate reference |
| SraVaani-0.5-live — **deleted from disk 2026-11-21** (STT cleanup, owner OK; the source above restores it) | HF rev `29a15303` | https://huggingface.co/ARTPARK-IISc/SraVaani-0.5-live | MIT (model card) | yes | 857 MB | `d99536a9f75e61ffe6e09cd936de8fd395b439adb487d20a110f2d2482fcec07` | `models/sravaani/` | dev | voice-tool comparison |
| IndicConformer Kannada (hybrid RNNT large) — **deleted from disk 2026-11-21** (STT cleanup, owner OK; the source above restores it) | HF rev `c42a17eb` | https://huggingface.co/ai4bharat/indicconformer_stt_kn_hybrid_rnnt_large | MIT (model card) | yes | 499 MB | `c3c461b6382097c72164b64e9af4b126f7932d9ff35b0cf9523fc4eb2873c852` | `models/indicconformer_kn/` | dev | bench / voice-tool comparison |
| **Silero VAD** | ONNX (release not recorded; identify by sha256) | https://github.com/snakers4/silero-vad | MIT | yes, keep the notice | 2.3 MB | `1a153a22f4509e292a94e67d6f9b85e8deb25b4988682b7e174c65279d8788e3` | `models/third_party/silero_vad/` | **prod** | end-of-speech confirmation |
| Smart Turn — **deleted from disk 2026-11-21** (STT cleanup, owner OK; the source above restores it) | v3.2 CPU ONNX | https://github.com/pipecat-ai/smart-turn | BSD-2-Clause | yes, keep the notice | 8.3 MB | `2bb026316b14a660486a75b1733cd3fbab8c2fd0314dc9af7be49f8cca967e4f` | `models/third_party/smart_turn/` | dev (off) | turn-end study |
| TitaNet large — **deleted from disk 2026-11-21** (STT cleanup, owner OK; the source above restores it) | NeMo | https://huggingface.co/nvidia/speakerverification_en_titanet_large | CC BY 4.0 (model card) | yes, with credit | 97 MB | `e838520693f269e7984f55bc8eb3c2d60ccf246bf4b896d4be9bcabe3e4b0fe3` | `models/third_party/titanet_large/` | dev (off) | voice-lock study |
| DTLN — **deleted from disk 2026-11-21** (STT cleanup, owner OK; the source above restores it) | 2 ONNX models | https://github.com/breizhn/DTLN | MIT | yes | 1.4 + 2.4 MB | `22b91cae3855e5a0620e66a917ca6c82c58db0e842c770f58d86751c5e8d4ae3`, `e20c92f9233fccf29cddf86970d0d0161a03aebccc26d6f4d5639c4d5ec2e639` | `models/third_party/dtln/` | dev (off) | denoiser study |
| DeepFilterNet3 — **deleted from disk 2026-11-21** (STT cleanup, owner OK; the source above restores it) | 0.5.6 | https://github.com/Rikorose/DeepFilterNet | MIT or Apache-2.0 | yes | 7.7 MB | `49c52edc8947ae1f9bf50d81530beaf3a2c3245aeaf34b6f31ff535cd22284d2` (zip) | `models/third_party/deepfilternet3/` | dev (off) | denoiser study |

sv1_E3 (sha256 in [RELEASE_STT_v1.md](RELEASE_STT_v1.md)) and the earlier runs are not in `models/`; their
checkpoints are under `experiments/` (git-ignored). Same licence position as sv1_D.

## 2. Language model files (used by the Runamarga-LLM repo by path; not by STT code)

| Item | Version | Source | Licence | Commercial use | Size | sha256 | Location | Use |
|---|---|---|---|---|---|---|---|---|
| Qwen3-4B-Instruct-2507 | HF safetensors, 3 shards | https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507 | Apache-2.0 (`LICENSE` in the folder) | yes, keep the licence and notices | 7.6 GB | `75311d91bb08cf0b882913da464a1e722a31fb44db35208663487efb7a3d8ed6`, `0b48adbb1f60e901153d91907ba11ce63bd4b8b584482e730f48808d055dfba1`, `7dd39ccca5e4de123c74c14af44c9bf2eb75df33b4614382af0134528e060d5d` | `models/third_party/qwen3-4b-instruct-2507/hf/` | dev |
| Qwen3-8B Q4_K_M (official GGUF) — **deleted from disk 2026-11-21** (STT cleanup, owner OK; the source above restores it) | downloaded 2026-11-20, deleted, **re-downloaded the same day** (owner OK) from huggingface.co/Qwen/Qwen3-8B-GGUF | Apache-2.0 (`LICENSE` in the folder) | yes, keep the licence | 5.03 GB | `d98cdcbd03e17ce47681435b5150e34c1417f50b5c0019dd560e4882c5745785` (verified) | `models/third_party/qwen3-8b/gguf/` | comparison only (profile `qwen3-8b-q4`, not active) |
| Sarvam-30B (MoE, official) | **not downloaded**; planned on Kaggle only (`notebooks/kaggle_sarvam30b_situations.ipynb`): `sarvamai/sarvam-30b-gguf` Q4_K_M, 6 files, 19.6 GB (full bf16 repo 128.6 GB) | https://huggingface.co/sarvamai/sarvam-30b | Apache-2.0 | yes, keep the licence; credit Sarvam AI | 0 here | - | Kaggle only | synthetic reply candidates for native review |
| llama.cpp | build `b12377` (CPU, CUDA, source) | https://github.com/ggml-org/llama.cpp | MIT | yes | 1.7 GB | folder, not hashed | `models/third_party/llama.cpp/b12377/` | dev |
| Qwen3-4B-Instruct-2507 GGUF (made here) — the Q8_0 file was **deleted 2026-11-21** (owner OK; rebuild from the HF weights with llama.cpp); Q4_K_M kept | Q4_K_M (2.4 GB) and Q8_0 (3.1 GB), llama.cpp b12377 convert (+ quantize), 2026-11-20 (the F16 intermediate deleted, owner OK) | derived from the row above | Apache-2.0 | yes, keep the licence | 5.5 GB | not hashed | `models/third_party/qwen3-4b-instruct-2507/gguf/` | dev |

**UNCLEAR:** the download of these two is not recorded in the docs (date, approval). The llama.cpp CUDA folder
includes NVIDIA CUDA runtime DLLs (cuBLAS), which fall under NVIDIA's CUDA EULA (redistributable, with conditions):
**LEGAL REVIEW** before shipping that folder to anyone.

## 3. Data

| Data | Source | Licence | Commercial use | Location | Use |
|---|---|---|---|---|---|
| Our recordings (role-play loan calls, owner's voice, amount sheets) | recorded for the project; original on E: | owned by the company | yes; speaker consent records are kept outside git — **LEGAL REVIEW** that every speaker consented to model training | `data/raw/`, `data/work/` | training (sv1_D), tests |
| IndicVoices Kannada | https://huggingface.co/datasets/ai4bharat/IndicVoices (gated, terms accepted) | CC BY 4.0 | yes, with credit | `data/external/indicvoices_kn/` | training (sv1_D 0.47 h), dev_natural_kn, babble noise |
| OpenAssistant oasst1 (train split) | https://huggingface.co/datasets/OpenAssistant/oasst1 (rev `fdf72ae0`, `data/train-00000-of-00001-b42a775f407cee45.parquet`, 39.5 MB, 84,437 messages; downloaded 2026-11-20, owner OK) | Apache-2.0 (`LICENSE` in the folder) | yes, keep the licence notice | `data/external/oasst1/` | Stage-1 LLM corpus: English prompt + top-ranked assistant reply pairs (~15%: keeps the model following instructions) |
| FLEURS kn_in test | Google | CC BY 4.0 | yes, with credit | `data/external/benchmarks/fleurs_kn/` | evaluation only |
| Kathbath Kannada | AI4Bharat | CC0 / CC BY 4.0 / CC BY-SA 4.0 (sources disagree) — **LEGAL REVIEW** | evaluation use fine under all three | `data/external/benchmarks/kathbath/` | evaluation only |
| IndicTTS Kannada (Vistaar split + 1 h subset) | IIT Madras / AI4Bharat | IITM EULA vs CC BY-SA 4.0 — **LEGAL REVIEW** | no explicit ban found; resale clause 2.2 | `data/external/benchmarks/indictts_kn/`, `vistaar/` | evaluation only |
| Vaani | ARTPARK / IISc | CC BY 4.0 | yes | `data/external/benchmarks/vaani/` | evaluation (English check) |

Details and exact wording: [BENCHMARK_LICENCES.md](BENCHMARK_LICENCES.md).

## 4. Noise sources

| Set | Licence | Location | Use |
|---|---|---|---|
| DEMAND (STRAFFIC, SPSQUARE, OOFFICE, PCAFETER, DLIVING), Zenodo 10.5281/zenodo.1227121 | CC BY 4.0 | `data/bench/noise_sources/demand/` | benchmark only |
| Wikimedia Commons fan, music, radio news (per-file list with sha1 in `sources.json`) | CC BY 4.0, CC BY 3.0, CC BY-SA 3.0, public domain | `data/bench/noise_sources/wikimedia/` | benchmark only |
| DEMAND (PRESTO, OMEETING, PSTATION) | CC BY 4.0 | `data/train_noise/demand/` | training only (sv1_F, not released) |
| Wikimedia Commons speech and music (per-file in `sources.json`) | CC0, public domain, CC BY 3.0, CC BY-SA 3.0 US / 4.0 | `data/train_noise/wikimedia/` | training only |

**UNCLEAR:** whether a model trained on CC BY-SA audio is an adaptation (ShareAlike). Only sv1_F used it; sv1_D did not.

## 5. Tools and libraries (main ones)

| Tool | Version | Licence | Commercial use | Use |
|---|---|---|---|---|
| NVIDIA NeMo | 3.0.0 | Apache-2.0 | yes | prod (model runtime) |
| AI4Bharat NeMo fork (`.venv-indic`) | fork | Apache-2.0 | yes | dev |
| PyTorch | 2.9.1+cu128 | BSD-3-Clause (CUDA libraries: NVIDIA EULA) | yes | prod |
| ONNX Runtime | 1.22.1 | MIT | yes | prod (Silero) |
| FastAPI / websockets | 0.115.12 / 17.4 | MIT / BSD-3-Clause | yes | prod (service, gateway) |
| PyAV (bundled FFmpeg) | 18.1.0 | BSD-3-Clause; FFmpeg LGPL-2.1+ | yes, LGPL conditions for FFmpeg | prod (audio decode), bench codecs |
| FFmpeg with libgsm (`STT_FFMPEG`) | external build | LGPL or GPL depending on the build — **UNCLEAR** | check the build before shipping | dev (bench GSM codec) |
| LiveKit Python SDK (WebRTC AEC3) | 1.2.1 | Apache-2.0 (WebRTC: BSD-3-Clause) | yes | prod-ready (AEC, off in v1) |
| pyrnnoise (RNNoise) | 0.4.5 | RNNoise BSD-3-Clause; wrapper licence not checked — **UNCLEAR** | dev only | dev (off) |
| DeepFilterLib / deepfilternet | 0.5.6 | MIT or Apache-2.0 | yes | dev (off) |
| PostgreSQL / psycopg | 18.7 / 3.2.13 | PostgreSQL Licence / LGPL-3.0 | yes | prod (storage) |

Full pinned list: `requirements/lock-win-gpu.txt`, `requirements/brain.txt`.

## 6. Credit text (for the product's "about" / model card)

> Speech recognition built on SraVaani-1.0 by ARTPARK and IISc Bengaluru (MIT licence). Fine-tuned with data
> including IndicVoices by AI4Bharat (CC BY 4.0). Voice-activity detection: Silero VAD (MIT, Silero Team). Echo
> cancellation: WebRTC AEC3 via the LiveKit SDK (Apache-2.0 / BSD-3-Clause). Runtime: NVIDIA NeMo (Apache-2.0),
> PyTorch (BSD-3-Clause), ONNX Runtime (MIT). Evaluated on FLEURS (Google, CC BY 4.0), Kathbath (AI4Bharat),
> IndicTTS (IIT Madras) and DEMAND (Thiemann, Ito, Vincent, CC BY 4.0).

## 7. Open licence questions

1. Kathbath and IndicTTS licences disagree between sources (evaluation only; fine unless redistributed).
2. Speaker consent for our own recordings used in training: confirm the records cover model training.
3. Qwen3 / llama.cpp download not recorded; CUDA DLLs in the llama.cpp folder under NVIDIA's EULA.
4. FFmpeg-with-libgsm build licence; pyrnnoise wrapper licence (dev only).
5. CC BY-SA training noise and ShareAlike for trained models (sv1_F only, not released).
6. ~~databricks-dolly-15k (CC BY-SA 3.0) for Stage 1~~: **dropped 2026-11-20** (owner: share-alike risk for a commercial model); the downloaded copy deleted, the Stage-1 corpus rebuilt with oasst1 (Apache-2.0) before any training.


## 8. Backup checks (sha256, verified 2026-11-21)

Compare a backup with these before relying on it (`sha256sum <file>`). Sizes in bytes.

| File | Bytes | sha256 |
|---|---|---|
| `models/finetuned/sv1_D.nemo` (STT v1) | 1,775,554,560 | `4813b92da6860809f51f7a4606ee37b1f983ed7c1cb92fd8efcdb26cfae5203d` |
| `models/sravaani1_nemo/sravaani1_fp32.nemo` (untouched SraVaani-1.0, the sv1_F base and gate reference) | 1,775,554,560 | `d271e858cc3f1033d3495d64d9092c41e735a1f595acd85916985714c98cfa3d` |
| `models/sravaani1_nemo/rebuild.json` | 306 | `fff4890277ed5612510b81af4237664a1d5222250f4c0f453fddea9b98cb36a5` |
| `models/sravaani1_nemo/tokenizer/tokenizer.model` | 325,287 | `0af4086ec53482ac0cef0375369cf4ce7bafaf8b0a7203e97d126d0599ab90a6` |
| `models/sravaani1_nemo/tokenizer/vocab.txt` | 50,006 | `50a9727d0dca2dbfbc420d4a6c7f3cba2d5cd177fc2263516741a842308128a2` |

Both .nemo hashes equal the ones recorded at release (§1, RELEASE_STT_v1.md). The sv1_D training checkpoint
(`experiments/2026-11-10_sv1_D/checkpoints/`) is kept until sv1_D.nemo is backed up (owner, 2026-11-21).
