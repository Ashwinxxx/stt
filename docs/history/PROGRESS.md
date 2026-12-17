# Progress log

Each phase records: date, what was done, exact commands, real output (trimmed), passed / failed / open,
and a VERIFY section you can run yourself. A phase is done only once you have reproduced its VERIFY.

---

## Phase 1: Repo, Dockerfile, WSL2, GPU check

**Status: ✅ DONE (native Windows, no Docker). GPU and network audit passed.**

### 2026-11-02: host inspection

Command:
```powershell
nvidia-smi
```
Output (trimmed):
```
NVIDIA-SMI 610.88    KMD Version: 610.88    CUDA UMD Version: 13.3
0  NVIDIA GeForce RTX 3050   WDDM | 00000000:23:00.0 On | 1449MiB / 6144MiB | 0% Default
```
PASS: GPU visible on Windows. Note: about 1.4 GB VRAM is used by desktop apps (Chrome, VS Code, Edge), so expect about 4.5 GB free.

Command:
```powershell
wsl --status; wsl -l -v
```
Output:
```
The Windows Subsystem for Linux is not installed. You can install by running 'wsl.exe --install'.
```
FAIL: WSL2 not installed.

Command:
```powershell
docker version
```
Output:
```
docker : The term 'docker' is not recognized as the name of a cmdlet, function, script file, or operable program.
```
FAIL: Docker Desktop not installed.

Command:
```powershell
Test-Path <repo>\data\raw
```
Output: `data/raw missing`. OPEN: no audio yet.

Host Python: only 3.15 (py launcher). Not used. All work runs in the container (Python 3.11.13).

### 2026-11-02: version pinning

PyPI checks (`Invoke-RestMethod https://pypi.org/pypi/<pkg>/json`):
```
nemo_toolkit 3.0.0  uploaded 2026-08-07  requires torch>=2.6.0, lightning>2.2.1,<=2.4.0
torch 2.9.1         uploaded 2025-11-12
librosa 1.0.0       requires_python>=3.12  -> pinned librosa 0.11.0 instead (Python 3.11)
```
Chosen: Python 3.11.13, torch 2.9.1 (cu128 / cpu wheels), nemo_toolkit[asr] 3.0.0.
Reason for cu128: driver 610.88 supports CUDA 13.3, so CUDA 12.8 runtime wheels work. RTX 3050 = sm_86 (Ampere), supported.

### 2026-11-02: model card access

Command:
```powershell
Invoke-RestMethod https://huggingface.co/api/models/<repo>
```
Output (trimmed):
```
ai4bharat/indicconformer_stt_kn_hybrid_rnnt_large  gated=auto license=mit  files: indicconformer_stt_kn_hybrid_rnnt_large.nemo
ARTPARK-IISc/SraVaani-0.5-live  gated=auto license=mit  files: model-asr-streaming.fp16.ts, modeling_sravaani_streaming.py, tokenizer.model, preproc.pt, ...
README: (401) Unauthorized   (both)
```
OPEN:
- Both models are gated. Need an HF token with access accepted. Model cards not yet read.
- SraVaani ships as TorchScript fp16 + custom HF code, not `.nemo`. NeMo fine-tuning may not be possible. Confirm in Phase 6.
- IndicConformer may need AI4Bharat's NeMo fork. Confirm in Phase 6 before any dependency change.
- NeMo 3.0 includes `nv_one_logger_*` telemetry packages. Check for outbound calls before real audio is used.

### 2026-11-02: files written

- `docker/Dockerfile`: one file, `--build-arg VARIANT=gpu|cpu`
- `requirements/base.txt`, `requirements/constraints.txt` (constraints stop torch being replaced)
- `scripts/gpu_smoke_test.py`: random 4-layer NeMo ConformerEncoder, fp16, batch 2 × 10 s, prints latency and peak VRAM
- `docker/wslconfig.example`, copied to `%USERPROFILE%\.wslconfig` (memory=10GB, processors=6, swap=8GB)
- `.gitignore`, `.dockerignore` (audio, models, tokens, logs excluded)
- `git init -b main` (nothing committed yet)

### 2026-11-02: version resolution proof (dry run from host)

Host pip 26.2.2 (Python 3.15) resolving for the container target: `--python-version 3.11 --platform manylinux_2_28_x86_64 --only-binary=:all:`.

Command (torch):
```powershell
py -3.15 -m pip install --dry-run --ignore-installed --target <scratch>\t --python-version 3.11 --implementation cp `
  --platform manylinux_2_28_x86_64 --platform manylinux2014_x86_64 --platform manylinux_2_17_x86_64 --only-binary=:all: `
  --index-url https://download.pytorch.org/whl/cu128 torch==2.9.1
```
Output (last line):
```
Would install Jinja2-3.1.6 MarkupSafe-3.0.3 filelock-4.2.4 fsspec-2026.9.0 mpmath-1.3.0 networkx-3.6.1 setuptools-78.1.0 sympy-1.14.0 torch-2.9.1+cu128 typing_extensions-4.16.0
```
PASS: `torch-2.9.1+cu128` exists for cp311 Linux x86_64.
LIMITATION: pip evaluates environment markers against the Windows host, so Linux-only deps (`nvidia-*-cu12`, `triton`) aren't in this list. This shows the packages **exist and resolve**, not that they **install cleanly**. That proof is the Docker build (still to do, below).

Command (full stack, first try):
```powershell
py -3.15 -m pip install <same flags> --platform linux_x86_64 -c requirements/constraints.txt -r requirements/base.txt --extra-index-url https://download.pytorch.org/whl/cu128
```
Output:
```
ERROR: Cannot install nemo_toolkit because these package versions have conflicting dependencies.
The conflict is caused by:
    hydra-core 1.3.2 depends on antlr4-python3-runtime==4.9.*
    hydra-core 1.3.1 depends on antlr4-python3-runtime==4.9.*
Additionally, some packages in these conflicts have no matching distributions available for your environment:
    antlr4-python3-runtime
ERROR: ResolutionImpossible
```
Cause: `antlr4-python3-runtime` 4.9.3 is published only as a source package (no wheel), and the dry run allows wheels only. This doesn't affect the real Docker build, which can build it from source.
Fix (one): build that pure-Python package into a wheel locally and add `--find-links`:
```powershell
py -3.15 -m pip wheel antlr4-python3-runtime==4.9.3 --no-deps -w <scratch>\wheels
# -> antlr4_python3_runtime-4.9.3-py3-none-any.whl
py -3.15 -m pip install <same flags> --find-links <scratch>\wheels -c requirements/constraints.txt -r requirements/base.txt --extra-index-url https://download.pytorch.org/whl/cu128
```
Output (selected from "Would install"):
```
nemo-toolkit-3.0.0  torch-2.9.1+cu128  lightning-2.4.0  hydra-core-1.3.2  omegaconf-2.3.0  lhotse-1.33.0
librosa-0.11.0  soundfile-0.13.1  fastapi-0.115.12  uvicorn-0.34.2  numpy-2.4.6
huggingface_hub-2.4.0  transformers-5.22.1  wandb-0.31.0
nv-one-logger-core-2.3.1  nv-one-logger-training-telemetry-2.3.1  nv-one-logger-pytorch-lightning-integration-2.3.1
```
PASS (resolution): all pins resolve together for Python 3.11 Linux. CUDA 12.8 here is the runtime bundled in the torch wheel. Inside the container, `torch.version.cuda` is expected to print `12.8`.

### 2026-11-02: network / telemetry check (added at your request)

Written: `scripts/network_audit.py`. It runs any script with outbound AF_INET/AF_INET6 connects and non-local DNS blocked **and recorded**. It exits 1 if there was any attempt, even one a library caught and ignored.
The check has two layers: (a) the container runs with `--network none`, so nothing can leave; (b) the audit wrapper with networking on, to catch quiet attempts that `--network none` would hide.
The image already sets `WANDB_MODE=disabled`, `WANDB_DISABLED=true` and `HF_HUB_DISABLE_TELEMETRY=1`. Inference containers will also set `HF_HUB_OFFLINE=1`.
Still open: check the `nv_one_logger` defaults in the installed package source. Is it on by default, and what endpoint does it use? This has to pass **before any real audio is used**, and again with each real model in Phase 6.

### 2026-11-03: switched to native Windows (Option A)

C: drive has 0 bytes free. WSL2 install failed (`0x70 ERROR_DISK_FULL`), Python MSI installer failed the same way.
Docker Desktop also requires C: space. Decision: skip Docker, run directly on Windows with a venv on D:.
The Dockerfile is kept for cloud/production use.

Setup:
- `uv 0.13.7` downloaded as a single binary to `D:\Python311\uv.exe`
- `uv python install 3.11` → CPython 3.11.18 installed to `D:\Python311\managed\`
- `uv venv .venv --python 3.11` → venv at `<repo>\.venv`
- `uv pip install torch==2.9.1 --index-url https://download.pytorch.org/whl/cu128` → torch 2.9.1+cu128
- `uv pip install "nemo_toolkit[asr]==3.0.0" --constraint requirements/constraints.txt`
- `uv pip install soundfile==0.13.1 librosa==0.11.0 fastapi==0.115.12 "uvicorn[standard]==0.34.2" pytest==8.3.5`
- Lock file saved: `requirements/lock-win-gpu.txt` (154 packages)

CUDA toolkit 13.2 was already installed at `C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.2`.

### 2026-11-03: GPU smoke test PASSED

Command:
```powershell
.venv\Scripts\python.exe scripts\gpu_smoke_test.py
```
Output:
```
python 3.11.18  torch 2.9.1+cu128  cuda build 12.8
device: NVIDIA GeForce RTX 3050  capability (8, 6)
nemo 3.0.0
encoder out (2, 176, 250) dtype torch.float32  lengths [250, 250]
forward 10.6 ms  peak VRAM 74 MiB
PASS
```
Note: OneLogger prints "Setting error_handling_strategy to DISABLE_QUIETLY_AND_REPORT_METRIC_ERROR" and "No exporters were provided. This means that no telemetry data will be collected." — confirms telemetry is off by default.

### 2026-11-03: network audit PASSED

Command:
```powershell
$env:HF_HUB_OFFLINE="1"; $env:WANDB_MODE="disabled"; $env:WANDB_DISABLED="true"; $env:HF_HUB_DISABLE_TELEMETRY="1"
.venv\Scripts\python.exe scripts\network_audit.py scripts\gpu_smoke_test.py
```
Output:
```
network_audit: target exit code 0
network_audit: outbound attempts 0
network_audit: PASS
```
Zero outbound network attempts during NeMo + torch GPU inference.
OneLogger (nv_one_logger) confirmed disabled: "No exporters were provided" means it detected no telemetry sink and stayed quiet.

### VERIFY
```powershell
.venv\Scripts\python.exe scripts\gpu_smoke_test.py
# expect: PASS, NVIDIA GeForce RTX 3050, nemo 3.0.0, torch 2.9.1+cu128

$env:HF_HUB_OFFLINE="1"; .venv\Scripts\python.exe scripts\network_audit.py scripts\gpu_smoke_test.py
# expect: network_audit: outbound attempts 0 / PASS
```

### Open
- Docker/WSL deferred until C: has space or work moves to a cloud GPU.
- IndicConformer fork plan ([plans/indic_fork_image.md](plans/indic_fork_image.md)) still pending approval — will need a separate venv on Windows too.

---

## Phase 3: Data audit

**Status: ✅ DONE.**

### 2026-11-03: audio discovered and copied

Audio was at `<repo>\THE SH 01-20261102T084424Z-1-001\THE SH 01\` (307 WAV files, 89.4 MB).
Copied all to `data/raw/` (read-only source). Golden clips copied to `tests/golden/clips/g01-g05.wav`.
Originals left untouched.

### 2026-11-03: audit results

Command: `.venv\Scripts\python.exe scripts\data_audit.py`

**Summary:**
```
Clips: 307 readable, 0 errors
Total duration: 976.2s = 16.3 min = 0.27 hr
Duration range: 0.95s – 6.72s, mean 3.18s
Sample rates: [48000]  (all 48 kHz, all mono)
Channels: [1]
Flagged clips: 0 (no clipping, no excessive silence, no stereo)
```

**Duration distribution:**
| Range | Count |
|---|---|
| 0–2s | 49 |
| 2–3s | 84 |
| 3–4s | 107 |
| 4–5s | 47 |
| 5–7s | 20 |

**Speakers and structure:**
- 52 unique speaker numbers (range 1–178, not contiguous)
- Sides: A = 153 clips, C = 154 clips (likely Agent vs Customer, need to confirm)
- Most speakers have 6–8 clips, 5 speakers have only 1 clip
- 21 clips have variant filenames: trailing `_`, `(1)`, `(1)(1)` — likely re-recordings or duplicates. Included in manifest, flagged.
- Naming: `<speaker> T<turn> <side>.wav` (e.g. `1 T1 A.wav`, `10 T3C.wav`)

**Issues:**
1. **Only 16.3 minutes total.** The brief asks for "at least 1 hour" for the test set. We have 16.3 min total, so the test set will be much smaller. More recordings are needed.
2. **All clips are 48 kHz.** Plan says train/evaluate at 8 kHz (telephone quality). Downsample to 8 kHz then upsample to 16 kHz for the model. Also keep a 16 kHz copy. No work lost; all conversions from 48 kHz.
3. **21 variant filenames** (with `(1)` suffix). Are these duplicates or re-recordings of the same speaker? Need to decide: keep both, or drop the variant?
4. **A vs C = Agent vs Customer?** Need confirmation for the train/test split (speakers in test must not appear in train; agent presence affects scoring).
5. **No reference transcripts yet.** `text` field is empty. Phase 5 will generate drafts and export to Label Studio.

### 2026-11-03: NeMo manifest built

Command: `.venv\Scripts\python.exe scripts\build_manifest.py`
Output: `data/work/manifest_all.jsonl` — 307 entries.
Format: `{"audio_filepath", "duration", "text", "speaker", "side", "turn", "notes"}`

### 2026-11-03: corrections, duplicates, audio copies, tests

**Correction:** the earlier "52 speakers" was wrong. The filename number is a **conversation ID**; A = agent, C = customer (confirmed by owner).
So it's 52 conversations. Customers are one person per conversation; agents may repeat across conversations (number of agent voices still unknown).
The manifest now has `conversation`, `turn`, `side`, and `speaker = "<conversation>_<side>"`, plus a stable ASCII `id` (`c018_t2_A_v1`).

**Duplicates** (`scripts/find_duplicates.py`, SHA-256 of decoded samples):
```
Clips hashed: 307  unique audio: 307
Duplicate groups: 0  clips excluded: 0
Variant-named clips: 21  -> exact duplicates: 0, different takes: 21
```
No exact duplicates, so nothing excluded (and `data/raw/` is never modified anyway; exclusion would be by manifest only).
All 21 variant takes are kept and grouped under their conversation, so they can't cross splits.
Limitation: exact-hash only. A re-exported copy of the same take wouldn't match, but it would stay in the same split, so no leakage.

**Audio copies** (`scripts/make_audio_copies.py`, polyphase resampling via `scipy.signal.resample_poly`):
```
Clips: 307  written: 307
clean16k : 307 files, 29.8 MB   (48 kHz -> 16 kHz)
tel8k16k : 307 files, 29.8 MB   (48 kHz -> 8 kHz -> 16 kHz)
```
Shared code: `src/kanglish_stt/audio.py`, `src/kanglish_stt/manifest.py`.

**Divide-by-zero warning fixed** in `data_audit.py` (floor RMS before `log10`). Rerun with `-W error::RuntimeWarning`: no warning, same results (307 clips, 0 flagged).

**pytest** (`tests/unit/`, synthetic tones, so no real audio is needed; real-data checks skip when `data/` is absent):
```
34 passed in 1.54s
```
Covers: mono loading and int16 scaling, resample lengths, telephone conversion (1 kHz kept within 5%, 6 kHz cut below 1%),
WAV writing and clipping, filename parsing (incl. all variant forms), manifest validation, UTF-8 Kannada round trip,
real manifest validity, unique ids, source and derived files exist and are 16 kHz mono with matching duration, pilot split guards.

### VERIFY
```powershell
.venv\Scripts\python.exe -m pytest
# expect: 34 passed

.venv\Scripts\python.exe scripts\find_duplicates.py
# expect: unique audio: 307, Duplicate groups: 0, different takes: 21

.venv\Scripts\python.exe scripts\build_manifest.py
# expect: 307 entries, Conversations: 52, Side A 8.7 min, Side C 7.6 min, 0 unparsed, 0 invalid
```

---

## Phase 4: Train / dev / test split (PILOT)

**Status: PILOT SPLIT BUILT. STOP: waiting for your approval. Not used by anything yet.**

### 2026-11-03

Command: `.venv\Scripts\python.exe scripts\make_split.py` (defaults: `--test-min 4.5 --dev-min 2.0 --force-test 1`)

Rules: whole conversations only. Conversation 1 forced into test (golden clips must never be trained on).
Remaining test conversations picked by highest customer share; dev by conversation number; the rest is train.

Output:
```
PILOT SPLIT (by conversation; not the final locked test set)
split  convs clips    min  min A  min C C share
train     31   188   9.22   5.17   4.05    0.44
dev        6    44   2.27   1.30   0.96    0.42
test      15    75   4.79   2.23   2.56    0.53
test conversations: 1, 5, 121, 123, 143, 144, 145, 146, 148, 149, 150, 152, 158, 178, 209
dev conversations: 2, 3, 4, 6, 7, 8
Overlap train/test conversations: 0 (asserted)
test.sha256: 0e7deb482d299d5e...
```
Files: `data/work/manifests/pilot/{train,dev,test}_{clean,tel}.jsonl`, `split.json`, `test.sha256`.

Notes:
- **Customer weighting is limited** because conversations stay whole (test C share 0.53). Headline = **customer clips only (2.56 min)**; agent test clips (2.23 min) reported separately.
- **Agent voices may overlap** between train and test if the same agents recorded many conversations. Agent-side test scores would then be optimistic. Unknown until you say how many people recorded the A side.
- **Domain-term coverage can't be checked yet** (no transcripts). It will be measured once Phase 5 references exist.
- 2.56 minutes of customer audio is a **pilot**: enough to compare models roughly and catch pipeline bugs, not to claim accuracy.

### VERIFY
```powershell
.venv\Scripts\python.exe scripts\make_split.py
# expect: the table above, identical numbers, test.sha256 starting 0e7deb482d299d5e
```

---

## Phase 3b: Audit of new audio (batch 2)

**Status: DONE (audit, m4a decoding, manifest, copies, 51 tests pass). Split v2 proposed below; STOP for approval.**

### 2026-11-03: what changed in data/raw/

`data/raw/` now has 3 subfolders and 4,532 files. The original 307 clips moved into `Q1/`.
Command (read-only, recursive): `.venv\Scripts\python.exe -W error::RuntimeWarning scripts\audit_batch.py`
Log: `logs/<timestamp>_audit_batch2.log`. Full table: `data/work/audit_batch2/files.csv`.

```
Reference (original 307-clip source): 307 unique audio hashes
[Q1] 307 files  ext={'.wav': 307}
  decodable: 307   unique audio: 307 (16.3 min)   identical to an original 307-clip: 307
  sample rates: {48000: 307}  channels: {1: 307}  flags: {}
[Q2] 251 files  ext={'.m4a': 250, '.pdf': 1}
  decodable: 0   not decodable: {'LibsndfileError': 250, 'not_audio': 1}
[Q3] 3974 files  ext={'.wav': 3896, '.m4a': 75, '.wav_': 3}
  decodable: 3899   not decodable: {'LibsndfileError': 75}
  duration (decodable, all files): 212.8 min
  unique audio: 3663  (197.9 min)   identical to an original 307-clip: 0
  sample rates: {48000: 3899}  channels: {1: 3899}  flags: {}
  names matching old pattern: 1409 / 3974
Exact-duplicate groups (same decoded audio): 232, extra copies: 236, groups spanning folders: 0
data/raw before: 4532 files 1354113959 bytes; after: 4532 files 1354113959 bytes
```

Findings:
- **Q1 = the original 307 clips**, byte-identical audio (all 307 hashes match the source folder). Only the path changed.
- **New decodable audio: 3,663 unique clips, 197.9 min (3.30 h)**, all 48 kHz mono, 0 clipped / silent / too short / too long.
- **Total unique decodable: 3,970 clips, 214.2 min = 3.57 h.**
- **325 `.m4a` files (Q2: 250, Q3: 75) can't be decoded yet.** libsndfile has no AAC; no ffmpeg/PyAV installed. Duration unknown.
- **236 exact-duplicate copies** (all inside Q3): every one of the 205 `- Copy` files is an exact duplicate; 33 of 75 `(n)` files are.
- 1 non-audio file in Q2: a PDF with a person's name (a personal document, not call data). Name not logged. Never read, never copied.

### 2026-11-03: naming differs from the old clips (STOP)

Name shapes found (`N` = number): Q1 has 18 shapes (all the old pattern). Q2 has 2. Q3 has 46, e.g.
`331 T1 A.WAV`, `C201 T1 A .WAV`, `C 586 T2 C.WAV`, `C 733 T1A_.wav`, `C701 T1A 20260908-154353.m4a`,
`C21 T1 C - Copy.WAV`, `.trashed-1790233282-C27 T2 A.WAV`, `C484 T2 A.WAV (1).wav`, `436 T2c.WAV`, `C232 T6 Can .WAV`,
`Copy of C38 T2 C.WAV`, `Track-4242 20260908-115332.m4a`, `.trashed-1790154549-1.wav`.

ID facts that block the mapping:
- Q3 `C<n>` ids (331 ids, 1–745) **collide with Q1 ids** for 1–28 and 209. Three are pilot-test conversations (1, 5, 209). The audio differs (0 hash matches).
- Q3 plain ids (240 ids, 331–685) and Q3 `C<n>` ids share 10 numbers (476–485).
- Q2 `C1131–C1153`: no overlap with Q1 or Q3.
- 139 (conversation, turn, side) keys have more than one *different* recording.

Questions sent to you; nothing is copied, manifested or split until answered.

### 2026-11-03: pytest after the move

```
FAILED tests/unit/test_data_files.py::test_source_audio_exists - AssertionError
  Left contains 307 more items, first extra item: 'data/raw/1 T1 A.wav'
1 failed, 33 passed in 25.30s
```
Cause: the old manifest points to `data/raw/<name>`, but the files are now in `data/raw/Q1/`. The test caught the move as designed.
Fix (planned, together with batch 2 so the split hash changes once): `build_manifest.py` reads `data/raw/**`, and Q1 paths are rebuilt.

### 2026-11-03: your decisions
1. PyAV approved. 2+3. Same number = same conversation (Q1 "5", Q3 "C5", "C 5", "5" → conversation 5). Safe choice: can only prevent leakage.
4. Keep all non-duplicate takes. 5. `.trashed-*` excluded; "Copy of C38" kept only if not a hash duplicate; `Track-4242` excluded for now;
`C232 T6 Can` = C; `436 T2c` = C; `.WAV_` included if readable; exclusions listed with reasons. 6. Timestamp ignored for grouping, kept as `recorded_at`.
7. Q1/Q2/Q3 meaning and speaker identities **not given** → defaults applied: A side = same small agent group everywhere ("seen speakers",
not in the headline); speaker-independent scoring = C side only. Assumed one customer per conversation (not verified).
PDF: you removed it from `data/raw/`.

### 2026-11-03: PyAV installed (dependency change, approved)
```
before: torch 2.9.1+cu128 cuda 12.8 available True | numpy 2.4.6
uv pip install --dry-run av   ->  Would install 1 package: + av==18.1.0
uv pip install av==18.1.0     ->  Installed 1 package: + av==18.1.0
freeze diff (before vs after): => av==18.1.0          (no other package changed)
after:  torch 2.9.1+cu128 cuda 12.8 available True | numpy 2.4.6 | av 18.1.0 ffmpeg (62, 28, 102)
```
Pinned in `requirements/base.txt` and `requirements/lock-win-gpu.txt`. `kanglish_stt.audio.read_audio` uses PyAV only for `.m4a`.
Spot check (5 random m4a): AAC, stereo, 48 kHz; decoded length = container duration to the millisecond.

### 2026-11-03: PDF check
```
pdf still in data/raw: 0
pdf files in data/work or logs: 0
files in data/work, logs, repo mentioning the name: data\work\audit_batch2\files.csv   <- my own audit row
git commits whose diffs mention it: 0      git tracked .pdf: 0
```
Fixed: `audit_batch.py` now never records names of non-audio files. Re-ran the audit, which overwrote that CSV → `name still in files.csv: False`.
The name also appeared once in this session's console output (before the fix); not in any file in the repo, logs or data/work.

### 2026-11-03: audit re-run with m4a (`scripts\audit_batch.py`)
```
[Q1] 307 files   decodable 307   unique 307 (16.3 min)  identical to original: 307   48000 Hz, 1 ch
[Q2] 250 files   decodable 250   unique 250 (18.4 min)   48000 Hz, 2 ch   flags: stereo 250, very_quiet 1
[Q3] 3974 files  decodable 3974  unique 3738 (202.6 min) 48000 Hz, 1 ch 3899 / 2 ch 75   flags: stereo 75
Exact-duplicate groups: 232, extra copies: 236, groups spanning folders: 0
data/raw before: 4531 files 1353935619 bytes; after: 4531 files 1353935619 bytes
```
**m4a stereo is not dual-mono**: L/R correlation median 0.81 (min 0.69), max |L−R| median 0.48; 1 of 325 identical.
Each file is one side, so most likely one voice on two phone mics. Mixed to mono by averaging (same as `ffmpeg -ac 1`). **Open:** compare against left-channel-only once we have WER.

### 2026-11-03: manifest rebuilt (`scripts\build_manifest.py`)
```
Audio files in audit: 4531  kept: 4288  excluded: 243
  excluded exact_duplicate: 231
  excluded trashed: 11
  excluded no_conversation_number: 1
Conversations: 610
Total: 236.8 min = 3.95 h   Side A (agent): 136.0 min   Side C (customer): 100.9 min
  Q1: 307 clips, 16.3 min, 52 conversations
  Q2: 250 clips, 18.4 min, 23 conversations
  Q3: 3731 clips, 202.2 min, 564 conversations
Clips with notes: {'variant_take': 133, 'stereo_mixed_to_mono': 324, 'side_confirmed_by_user': 1}
Names needing review: 0 []
Invalid entries: 0 []
```
Reconciles with the audit: 236 extra copies = 231 duplicates + 5 inside trashed pairs; 4,295 unique − 6 trashed − 1 Track = 4,288.
All 4 "Copy of C38 …" files are hash duplicates of `C38 T2 C` / `C38 T3 A` → excluded. Exclusions with reasons: `data/work/exclusions.csv`.
Q1 ids unchanged: `old ids: 307  same id -> same Q1 file in new manifest: 307`.
New manifest fields: `batch` (Q1/Q2/Q3), `recorded_at` (from the name timestamp), `source_file` is now `<batch>/<name>`;
`speaker` = `agent_pool` for A, `<conv>_C` for C. `find_duplicates.py` removed (superseded by `audit_batch.py`).

### 2026-11-03: 16 kHz copies (`scripts\make_audio_copies.py`)
```
Clips: 4288  written: 3981  skipped (exist): 307
elapsed: 556s
clean16k : 4288 files, 433.9 MB
tel8k16k : 4288 files, 433.9 MB
D: free GB: 191.7
```

### 2026-11-03: pytest
```
51 passed in 35.13s
```
New tests: 13 batch-2 filename styles, 3 extra reject cases (`Track-…`, `.trashed-…`), pilot test conversations and clips stay in v2 test.
The earlier `test_source_audio_exists` failure is fixed by the rebuilt paths.

### VERIFY
```powershell
.venv\Scripts\python.exe scripts\audit_batch.py
# expect: Q1 307 identical to original; Q2 250 decodable; Q3 3974 decodable, unique 3738; 232 dup groups / 236 extra copies;
#         data/raw byte total unchanged
.venv\Scripts\python.exe scripts\build_manifest.py
# expect: kept 4288, excluded 243 (231 duplicate, 11 trashed, 1 no conversation number), 610 conversations, 3.95 h
.venv\Scripts\python.exe -m pytest
# expect: 51 passed
```

---

## Phase 4 (v2): split proposal, ~45 min test

**Status: APPROVED and LOCKED (2026-11-03) as `test_v2`.** The pilot split files are kept unchanged in `data/work/manifests/pilot/`.

Command: `.venv\Scripts\python.exe scripts\make_split.py` (defaults: `--test-min 45 --dev-min 20 --force-test 1 --keep-from data/work/manifests/pilot/split.json`)
Rules: whole conversations; the 15 pilot test conversations stay in test and the 6 pilot dev conversations stay in dev;
more test conversations by highest customer share; dev in a fixed hash order (spreads across batches); the rest is train.

```
PROPOSED v2 split - pending approval, not locked
split  convs clips     min   min A   min C C share  by batch (min)
train    433  3123  171.62  105.86   65.76    0.38  {'Q1': 8.17, 'Q2': 13.17, 'Q3': 150.29}
dev       49   362   20.10   12.37    7.73    0.38  {'Q1': 2.73, 'Q2': 1.29, 'Q3': 16.07}
test     128   803   45.12   17.75   27.38    0.61  {'Q1': 5.37, 'Q2': 3.95, 'Q3': 35.81}
kept from data/work/manifests/pilot/split.json: test 15, dev 6 conversations
Overlap between splits: 0 conversations (asserted); every conversation assigned (asserted)
test.sha256: d5dc0d75dc179351...
```
Checks:
```
pilot test clips: 75  still in v2 test: 75
new clips added to pilot-test conversations (same number, other batch): 19, 1.48 min, conversations ['1', '5', '209']
test: conversations C-only 10, A-only 0, both 118
```
Notes:
- **Headline = customer clips only: 27.4 min** (C side, speaker-independent if one customer per conversation holds). Agent clips (17.8 min) are reported as **seen speakers**.
- Test takes 27% of all customer audio (27.4 of 100.9 min); train keeps 65.8 min of customer audio.
- **Not verified:** that a customer never appears in two conversations. If the same people role-played several customers, customer scores are optimistic too. A speaker list would fix this.
- Domain-term coverage still can't be checked (no transcripts yet).
- Still not the final locked test set: the brief targets ≥ 1 h, and these are role-play/staff recordings, not live calls.

### VERIFY
```powershell
.venv\Scripts\python.exe scripts\make_split.py
# expect: the table above, identical numbers, test.sha256 starting d5dc0d75dc179351
```

### 2026-11-03: approved, test set locked, leakage guard

Your decisions: split approved as proposed. Speakers: the choice was left blank → treated as **(c) unknown**.
So **every score is labelled "seen speakers, likely optimistic"** until new-speaker recordings exist ([RECORDING_SHEET.md](../RECORDING_SHEET.md)).
The first batch of new-speaker recordings becomes a second locked test set, **`test_new_speakers`** (locked with `--speakers`, so the guard also blocks those speakers from training).
Stereo m4a: mono average accepted for now; single-channel vs average to be rechecked once transcripts exist.

Lock: `configs/test_locks.json` (committed) holds the manifest hash, conversation list, minutes, and the digest of the per-clip audio hashes.
The per-clip list is `data/work/locks/test_v2_audio_hashes.txt` (git-ignored, verified against the digest).
Guard: `kanglish_stt.split_guard.check_no_leakage()`. `scripts/train.py` runs it first on train **and** dev; Phase 7 code goes after it.
It refuses (exit 3) if the test manifests changed, the hash list was edited, no lock exists, or any train/dev entry shares a
conversation, id, source file, speaker, or **decoded audio** (catches the same clip under another name) with a locked test set.

```
> scripts\lock_test_set.py --name test_v2 --split-dir data/work/manifests/v2
LOCKED test_v2 (seen speakers, likely optimistic): 803 clips, 803 unique audio, 45.12 min (A 17.75, C 27.38), 128 conversations
manifest_sha256:     d5dc0d75dc179351389e73ed5acf2d15ea05d8d3c42f953f074dcc8b6ab0ff85
audio_hashes_sha256: 6a46ab6cf5549fb37f5c0a8dbf35d70d4a4d33993df109ba30332465596d1da7
--- second attempt (must refuse):
REFUSED: test_v2 is already locked (2026-11-03). Locks are never overwritten.
--- guard on real train+dev:
Leakage guard PASSED: 3485 train/dev entries vs {'test_v2': {'test_clips': 803, 'checked': 'manifest, audio list, conversation, id, source_file, audio content'}}
--- guard when test manifest is fed as training data (must refuse):
TEST LEAKAGE GUARD FAILED:
  test_v2: 803 train/dev entries share conversation with the test set, e.g. [...]
  test_v2: 803 train/dev entries share id ... source_file ... audio with the test set
REFUSING TO TRAIN.   (exit 3)
> pytest
59 passed
```
New tests (`tests/unit/test_split_guard.py`): clean pass, test conversation in train, same audio under a different name, edited test manifest,
tampered hash list, missing lock, locked speaker in train; plus the real train/dev passing the guard.

### VERIFY
```powershell
.venv\Scripts\python.exe scripts\train.py --train data/work/manifests/v2/train_tel.jsonl --dev data/work/manifests/v2/dev_tel.jsonl --check-only
# expect: Leakage guard PASSED: 3485 train/dev entries
.venv\Scripts\python.exe scripts\train.py --train data/work/manifests/v2/test_tel.jsonl --dev data/work/manifests/v2/dev_tel.jsonl
# expect: TEST LEAKAGE GUARD FAILED ... REFUSING TO TRAIN. (exit 3)
```

---

## Phase 5: Label Studio (local) and draft transcripts

**Status: Label Studio RUNNING locally, projects created. Model drafts WAIT for HF_TOKEN. Your check needed: audio plays in the browser.**

### 2026-11-03: install (separate venv, main .venv untouched)
Label Studio needs Django and ~150 other packages that would clash with the NeMo stack, so it gets its own venv `.venv-ls` (same approach as `.venv-indic`).
```
uv venv .venv-ls --python 3.11            -> Using CPython 3.11.18
uv pip install --dry-run label-studio     -> Resolved 159 packages; + django==5.2.18, label-studio==1.23.2, label-studio-sdk==2.1.2, numpy==2.2.6 (no torch)
uv pip install label-studio==1.23.2       -> installed into .venv-ls
main .venv diff lines: 0                  (freeze before vs after)
```
Lock: `requirements/lock-labelstudio.txt` (159 packages).

### 2026-11-03: privacy review of Label Studio's code (before any audio was loaded)
Read from the installed source, then switched off in `scripts/labelstudio_start.py`:

| What | Where | Default | Our setting |
|---|---|---|---|
| Bind address | `server.py` | `0.0.0.0` (LAN-visible) | `--internal-host 127.0.0.1` |
| Usage analytics → `tele.labelstud.io` + Google tag | `contextlog.py`, `user_base.html` | on | `COLLECT_ANALYTICS=false` |
| Version check → `pypi.org` | `utils/common.py` | on | `LATEST_VERSION_CHECK=false` |
| **Sentry error reports (server + browser)** | `settings/label_studio.py` | **hard-coded HumanSignal DSNs** | `SENTRY_DSN=""`, `FRONTEND_SENTRY_DSN=""` |
| LaunchDarkly feature flags | `feature_flags/base.py` | offline | offline |
| "Tips" fetch → `raw.githubusercontent.com` | `core/views.py` | always, no switch | blocked by socket guard (returns 404, harmless) |
| Sample images/video in UI (S3, sanity.io) | frontend bundle | loaded when browsing templates | CSP **enforced** (`LS_CSP_REPORT_ONLY=false`) |
| Sign-up page | | open | `DISABLE_SIGNUP_WITHOUT_LINK=true` |

The whole server process also runs under `scripts/network_audit.py`'s socket guard: every non-local connect/DNS lookup is blocked and logged as `network_audit: BLOCKED ...`.

**The guard caught one real leak path.** First run, before the Sentry fix: my path-escape probe caused an HTTP 500 and Label Studio tried to report it to Sentry:
```
network_audit: BLOCKED getaddrinfo o227124.ingest.sentry.io     (x4, all blocked at DNS: nothing was sent)
```
I'd first read only `settings/base.py` (Sentry default `None`), but `settings/label_studio.py` overrides it with a built-in DSN. Fixed with empty DSNs; re-tested below with the same probe → 0 attempts.

### 2026-11-03: setup and checks
- Data: `data/labelstudio/` (SQLite DB, Label Studio's own SECRET_KEY in `data/labelstudio/.env`; all git-ignored).
- Audio served read-only from `data/work/audio/clean16k/` (never `data/raw/`).
- Login and API token: `LABEL_STUDIO_USERNAME` / `LABEL_STUDIO_PASSWORD` / `LABEL_STUDIO_USER_TOKEN` added to `.env` (random, never printed).
- Labelling config: `configs/labelstudio/transcription.xml` (verbatim `text` required, `hindi_words` for `lang: hi`, STYLE_GUIDE §10 flags, comment).

```
> scripts\labelstudio_setup.py
test_v2 (LOCKED): project 1, imported 803 tasks
dev_v2: project 2, imported 362 tasks
train_v2: project 3, imported 3123 tasks
> scripts\labelstudio_setup.py        (re-run)
test_v2 (LOCKED): project 1, already has 803 tasks (not re-imported)   ... same for dev/train
> Get-NetTCPConnection -LocalPort 8080 -State Listen  ->  LocalAddress 127.0.0.1
> scripts\labelstudio_check.py
PASS  not reachable from LAN address
PASS  login works (session)
PASS  /projects/: no external tags  HTTP 200 []
PASS  /projects/: no Sentry
PASS  /projects/: CSP enforced
PASS  /projects/1/data: no external tags  HTTP 200 []
PASS  /projects/1/data: no Sentry
PASS  /projects/1/data: CSP enforced
PASS  task audio served as 16 kHz copy  c001_t1_A: HTTP 200
PASS  data/raw not reachable through local-files  HTTP 500
10/10 checks passed.
--- network_audit lines in server log:
(none)
> pytest
62 passed
> network_audit.py gpu_smoke_test.py  (Phase 1 re-check after adding live logging to the guard)
network_audit: outbound attempts 0 / PASS
```

**Not yet verified:** audio playback in a real browser with the CSP enforced (I can only test over HTTP).
If the player stays silent, restart with `scripts\labelstudio_start.py --csp-report-only` and tell me. Analytics and Sentry stay off either way.

### 2026-11-03: your decision: no drafts in test_v2
Correcting drafts biases references toward the drafting model and would make Phase 6 unfair. So:
- **test_v2: humans transcribe from scratch** (empty text box). dev_v2 / train_v2: model drafts allowed.
- Every task records how it started: `data.start` = `scratch` | `draft`, `data.draft_model` = `<model>@<version>` (also shown in the task header).
- Order after HF_TOKEN: (1) build `.venv-indic`, both models inference-only; (2) drafts into train_v2, then dev_v2; (3) Phase 6 only after test_v2 is fully human-transcribed.

Enforced in code (`src/kanglish_stt/labelstudio.py`):
- `scripts/labelstudio_load_drafts.py` refuses the test project, **and** any clip id in a locked test set whatever project it is in. Already-annotated tasks are skipped so their `start` stays true.
- test_v2 has `show_collab_predictions = false` (annotators never see model output there).
- `scripts/run_baseline.py` (Phase 6 entry) runs a gate first: every test clip annotated, 0 predictions in the project, every task `start=scratch`. Exit 3 otherwise.
- `scripts/labelstudio_progress.py`: clips done / total and hours labelled per project.

Tasks re-imported with the new fields (`--refresh-fields`; allowed only because all projects had 0 annotations):
```
> scripts\labelstudio_setup.py --refresh-fields
test_v2 (LOCKED): project 1, imported 803 tasks (start=scratch)
  show predictions to annotators: False
dev_v2: project 2, imported 362 tasks (start=scratch)
  show predictions to annotators: True
train_v2: project 3, imported 3123 tasks (start=scratch)
  show predictions to annotators: True
> scripts\labelstudio_progress.py
project                clips done      %       hours done  cust. h  skipped  scratch/draft
test_v2 (LOCKED)        0 / 803      0.0%   0.00 / 0.75   h    0.00        0      0/0
dev_v2                  0 / 362      0.0%   0.00 / 0.33   h    0.00        0      0/0
train_v2                0 / 3123     0.0%   0.00 / 2.86   h    0.00        0      0/0
ALL                     0 / 4288     0.0%   0.00 / 3.95   h
Phase 6 gate (test_v2 fully human-transcribed): NOT READY
  - 803 of 803 test clips not transcribed yet (0 skipped)
> scripts\run_baseline.py --check-only
REFUSING TO RUN THE BASELINE.   (exit 3)
> labelstudio_load_drafts.py --project "test_v2 (LOCKED)" ...
REFUSED: test_v2 (LOCKED): humans transcribe from scratch; model drafts are never loaded here   (exit 3)
> labelstudio_load_drafts.py --project train_v2 --drafts <file with test clip c001_t1_A>
REFUSED: 1 clips belong to a locked test set, e.g. ['c001_t1_A']; no drafts for them   (exit 3)
predictions after both attempts: train_v2 0, dev_v2 0, test_v2 (LOCKED) 0
> pytest
68 passed
> scripts\labelstudio_check.py
10/10 checks passed
```
Server log after you opened the login page: 6× `network_audit: BLOCKED getaddrinfo raw.githubusercontent.com` (the "tips" fetch, blocked by design). No Sentry attempts.

### 2026-11-03: your confirmations
Audio plays in the browser; header shows "start: scratch". HF_TOKEN in `.env`; access accepted for both models.
Go-ahead: build `.venv-indic`, run both models (inference only), drafts into train_v2 then dev_v2, **10 sample drafts per model shown before loading**.

### 2026-11-03: model cards (read for the first time) and downloads
`scripts\fetch_models.py` (HF_TOKEN read from `.env`, never printed; exact revisions recorded in `models/<name>/REVISION`):
```
indicconformer_kn: ai4bharat/indicconformer_stt_kn_hybrid_rnnt_large  revision c42a17ebe0c461cb230664c2e46c42f381973a5b  license mit
   indicconformer_stt_kn_hybrid_rnnt_large.nemo   523.2 MB
sravaani: ARTPARK-IISc/SraVaani-0.5-live  revision 29a15303a55673367134eee9e1d18cb1a2dcaabf  license mit
   model-asr-streaming.fp16.ts 898.1 MB, modeling_sravaani_streaming.py, configuration_sravaani_streaming.py, preproc.pt, tokenizer.model
```
- IndicConformer card: needs AI4Bharat NeMo fork (`nemo-v2`), `model.cur_decoder = "rnnt"|"ctc"`, `transcribe(..., language_id='kn')`. 16 kHz mono.
- SraVaani card: 63 languages incl. Kannada and English, multi-script 5000-piece BPE (code-switch), CTC head of a ~430M TDT-CTC FastConformer, streaming,
  TorchScript fp16. Card WER for Kannada 30.8 (1040 ms lookahead). **No NeMo needed** (torch + transformers + sentencepiece), so it runs in the main `.venv`
  with no new packages. Fine-tuning goes through a separate repo/checkpoint (access on request), not this export.
- **IndicConformer weights: 403, twice.** Card and file list download, the `.nemo` doesn't:
  ```
  huggingface_hub.errors.GatedRepoError: 403 Client Error.
  Access to model ai4bharat/indicconformer_stt_kn_hybrid_ctc_rnnt_large is restricted and you are not in the authorized list.
  ```
  Cause: the repo now resolves to a renamed repo (`..._hybrid_ctc_rnnt_large`) whose gate your account hasn't passed (or the request is pending).
  Fix (yours): request access at https://huggingface.co/ai4bharat/indicconformer_stt_kn_hybrid_ctc_rnnt_large. Failed twice the same way → stopped, not retried further.

### 2026-11-03: SraVaani remote code reviewed before running
`trust_remote_code` runs `modeling_sravaani_streaming.py` / `configuration_sravaani_streaming.py`. Read in full:
only network path is `_resolve_artifacts_dir()` downloading assets **when given a repo id**; we always pass the local folder, with `HF_HUB_OFFLINE=1`.
No other I/O, no `eval`/`exec`/subprocess; `torch.load` only reads `preproc.pt` (mel filterbank). `config.json`: `decoder_type: "ctc"`, default lookahead [70, 13] (1040 ms, most accurate).
`HF_HOME` → `models/.hf_home` (trust_remote_code copies the code into the HF cache; C: is full).

### 2026-11-03: `.venv-indic` built (approved plan; main `.venv` untouched)
```
uv venv .venv-indic --python 3.10                 -> CPython 3.10.22
uv pip install torch==2.3.1 (cu121 index)         -> torch 2.3.1+cu121 cuda 12.1 available True NVIDIA GeForce RTX 3050
git ls-remote AI4Bharat/NeMo refs/heads/nemo-v2   -> 8dce88cf8e94963e2033c3137f7b9993b51db88a  (installed by full SHA)
dry run: nemo_toolkit[asr] @ git+...@8dce88cf...  -> Resolved 175 packages; + huggingface-hub==0.23.2, numpy==1.26.4, pytorch-lightning==2.2.5,
                                                     texterrors==1.1.9, transformers==4.46.3; uninstall 1: fsspec (downgrade). torch unchanged.
install                                           -> Installed 164 packages
main .venv diff lines: 0
```
Deviations from the plan, both only in `.venv-indic`:
- `[asr]` extra instead of `reinstall.sh` (`.[all]`): same code at the same commit, without TTS/NLP extras.
- `triton` excluded on Windows (`requirements/overrides-indic.txt`): no Windows wheels; not needed for ASR inference. Kept on Linux.

Error on first import, fixed:
```
ModuleNotFoundError: No module named 'pkg_resources'   (lightning_fabric/__init__.py)
```
Cause: resolver picked setuptools 84.2.1; `pkg_resources` was removed in setuptools 81, lightning 2.2.5 still imports it.
Fix: `setuptools<81` added to `requirements/constraints-indic.txt` → setuptools 80.10.2. Retest under the socket guard:
```
nemo 1.23.0rc0 | torch 2.3.1+cu121 cuda True | numpy 1.26.4 | lightning 2.2.5 | hf_hub 0.23.2
transcribe params: [..., 'language_id', 'logprobs']     has cur_decoder: True
network_audit: outbound attempts 0 / PASS
```
Lock: `requirements/lock-indic-win-gpu.txt` (175 packages). Adapter ready: `src/kanglish_stt/models/indicconformer.py` (loads the local `.nemo`; untested until the weights download).

### 2026-11-03: SraVaani inference (main `.venv`, offline, socket guard on)
`scripts\draft_transcripts.py` runs under `network_audit` in-process, refuses locked test clips, writes `data/work/drafts/<model>/<split>.jsonl`.
Text is shown only for the 10 samples and golden clips, with 4+ digit runs masked. Sample/golden output with transcript text is in
`logs/*_sravaani_samples.log`, `logs/*_sravaani_golden.log` (git-ignored: one sample contains a name and town).

Golden clips (regression check only; never written to a draft file or Label Studio): runs, `network_audit: outbound attempts 0`.
Wrong-script output is common: Tamil script on English words (g02 "good morning"), Devanagari fragments (g05), English loanwords in Kannada script
(`ಲೋನ್`, `ಸರ್`), and words split across scripts. Expected from a 63-language shared tokenizer; drafts still need full correction.

10 samples (5 C, 5 A, fixed seed 20261103, from train_v2; IndicConformer will get the same 10):
```
10 clips drafted, 0.7 min audio in 15s (3x real time, incl. GPU warm-up)   network_audit: outbound attempts 0
```
Same pattern as golden: Kannada content mostly right (numbers as words: "ಇಪ್ಪತ್ತು ಲಕ್ಷ"), Tamil-script fragments in 1 of 10, mid-word script switches in 4 of 10.
Full train + dev drafts generated to files (**not loaded into Label Studio**; waiting for your OK):
```
3123 clips drafted, 171.6 min audio in 488s (21x real time) -> data\work\drafts\sravaani\train.jsonl   network_audit: outbound attempts 0
362 clips drafted, 20.1 min audio in 64s (19x real time) -> data\work\drafts\sravaani\dev.jsonl         network_audit: outbound attempts 0
train.jsonl: 3123 lines, empty drafts: 11      dev.jsonl: 362 lines, empty drafts: 2
```
Empty drafts would load as an empty pre-fill (annotator types from scratch); the task would still say `start: draft`. Proposed: skip empty drafts so those tasks stay `start: scratch`.

---

## Phase 5 (revised): maximum automation

**Status: clean-up DONE; agent mapping found 0 matches (STOP, see below); test_v2_core LOCKED; agreement pipeline READY (waits for IndicConformer). Training labels today: 0.**

### 2026-11-03: your decisions
- Don't load SraVaani drafts into Label Studio; nobody hand-corrects train/dev. Empty drafts: skip and mark.
- You requested access to the renamed IndicConformer repo; I retry when you confirm, then show the same 10 samples.
- Human time: one person checks ~100 clips once. Plan: (1) agent clips from the script, (2) automatic script clean-up,
  (3) customer clips only where both models agree, (4) test_v2_core ~100 C clips, human from scratch, locked,
  (5) label-source report, (6) one re-label round after the first fine-tune, only if test_v2_core improves.

### Step 2: automatic script clean-up (`src/kanglish_stt/cleanup.py`, `scripts/cleanup_drafts.py`)
Rules: reject empty drafts, any letter of another script (Tamil, Devanagari, ...), and words that switch script mid-word,
except STYLE_GUIDE §5 "English stem + Kannada suffix starting with a full letter" (`loanಗೆ`, `WhatsAppಗೆ` stay valid).
Fix: Kannada-script English loanwords → English, suffix kept if it is a known bound ending (ಲೋನ್ಗೆ → loanಗೆ; ಸರ್ಕಾರ untouched);
acronym/brand casing (emi → EMI). Loanword list: new `kannada_script_loanwords` in `configs/domain_terms.yaml` (needs native check).
Bug caught before running on data: my first rule allowed any remainder starting with a full letter, so ಸರ್ಕಾರ ("government")
would have become `sirಕಾರ`. Fixed with a bound-suffix list; test added.
```
split  side  clips   pass  fixed  rejected  % usable
train  A      1676    307    363      1006     40.0%
train  C      1447    538    194       715     50.6%
train  all    3123    845    557      1721     44.9%
  train rejection reasons: mid_word_switch 771, Tamil 298, Devanagari 298, Telugu 233, Malayalam 140, Gujarati 44, Gurmukhi 12,
                           empty 11, Bengali 9, Arabic 9, Oriya 4, Meetei 3
  train top conversions: sir 475, loan 96, amount 70, details 42, hello 34, Runamarga 32, support 28, purchase 25, madam 15, ...
dev    all     362     89     75       198     45.3%   (A 37.7%, C 54.6% usable)
```
"pass" means the script is valid, not that the words are right.

### Step 1: agent clips from the script: 0 matches (STOP)
`configs/agent_script.yaml` = STYLE_GUIDE §12.1 lines (from LOAN_QUESTIONNAIRES.md). `scripts/map_agent_script.py` accepts a line only if the
draft matches it at romanised similarity >= 0.80 and beats the next line by >= 0.10 (turn is reported, not used to decide).
```
train: agent clips 1676, matched to a script line 0 (0.0%)
dev: agent clips 199, matched to a script line 0 (0.0%)
best-similarity quartiles over all agent clips: [0.279, 0.3, 0.324]
sanity: identical text 1.0 | golden g03 reference vs its SraVaani draft 0.84
closest: [clip transcript, redacted] vs BL7 "loan amount ಎಷ್ಟು ಬೇಕು ಈಗ?" 0.66
```
Cause: **the recorded agents follow a different script**, not LOAN_QUESTIONNAIRES.md. But they repeat themselves:
```
agent clips with a draft: 1875; clusters at similarity >= 0.70: 104
  top 10 clusters cover 32.4%, top 20 50.1%, top 30 63.7%, top 50 82.4% of agent clips
top lines (romanised): "namaskara sir runamarga financial services" (139, mostly T1), "details tilisteve sir name hagu full location heli" (~145, T2),
"hello sir runamarga support inda" (53), "executive contact madtare sir bye" (~90, T6), "details whatsappge kalisutteve" (48), ...
```
No script labels until you choose how to get the real agent lines (options in the report to you).

### Step 4: test_v2_core (LOCKED)
`scripts/make_core_test.py`: from locked test_v2 only; customer clips 1.5–20 s; one clip per conversation; conversations per batch in proportion; seed 20261103;
metadata only (no model output), so selection can't favour easy clips.
```
test_v2_core: 100 customer clips from 100 conversations (of 128 eligible test conversations), 5.61 min
  per batch: {'Q1': 11, 'Q2': 4, 'Q3': 85}   duration min/median/max: 1.5 / 3.0 / 9.1 s
LOCKED test_v2_core: 100 clips, 100 unique audio, 5.61 min (A 0.0, C 5.61), 100 conversations
manifest_sha256:     d9cf2cde9843be6f53b92f64f09943550bb75b72e2a934c8a1a77d7fb97e7c03
audio_hashes_sha256: c45c30d00e84b178697818db26ad5bc784b780a96978e90b43623253971fe0d4
```
Label Studio: project 4 `test_v2_core (LOCKED)`, 100 tasks, start=scratch, predictions hidden, draft loader refuses it.
Phase 6 gate now checks test_v2_core (`run_baseline.py --check-only` → REFUSING, 100 of 100 not transcribed).
The rest of test_v2 stays locked and untranscribed (never trained on; no reference, so not scored).
**Honest limit:** 5.6 min / 100 clips gives a WER with wide error bars (roughly ±3–5 points absolute); Phase 6 will report a bootstrap interval by conversation.

### Steps 3 + 5: agreement pipeline and label sources (`src/kanglish_stt/autolabel.py`, `scripts/build_labels.py`)
Sources: `script` (approved agent line), `auto-agreed` (both models pass clean-up and agree at romanised similarity >= **0.90**,
i.e. inter-model character error <= 10%; label = SraVaani's cleaned text, which follows the style guide's Latin-for-English rule), `human`.
Never: single-model drafts, rejected drafts, disagreeing drafts. Threshold fixed in advance; never tuned on a test set.
```
agreement threshold: romanised similarity >= 0.9 | script labels not approved yet (not used)
split   clips  hours |        script   auto-agreed  human |        unlabelled
train    3123   2.86 |      0  0.00h      0  0.00h     0  0.00h |  3123  2.86h {'single_model': 3123}
dev       362   0.33 |      0  0.00h      0  0.00h     0  0.00h |   362  0.33h {'single_model': 362}
leakage guard on auto_v1 manifests: PASSED (0 entries vs ['test_v2', 'test_v2_core'])
> pytest
93 passed
```

### Honest limits of auto-labelled data
- Agreement keeps the clips **both** models already get right, so training data skews to easy, clear audio; hard accents, noise and rare terms are under-represented, which caps what fine-tuning can learn.
- When both models make the **same** mistake (likely on English loanwords and loan terms), the error becomes a "label".
- Auto-labels are only as good as the clean-up rules and the script lines, which still need a native-speaker check.
- test_v2_core (5.6 min) is the only ground truth: small, customer-side only, "seen speakers, likely optimistic".

### Next
1. You: confirm IndicConformer access → download, golden check, the same 10 samples, then drafts for train/dev → agreement labels.
2. You: choose how to get the real agent script (Step 1).
3. Human: transcribe test_v2_core (100 clips) from scratch in Label Studio.
4. Phase 6 only when `run_baseline.py --check-only` passes.

---

## Phase 5b: existing transcripts matched to clips

**Status: matched + converted; 644 train/dev clips labelled "matched_transcript". STOP: nothing trained; decisions needed (test references, formal-vs-spoken).**

### 2026-11-03: what the files are
Not in `data/transcripts_raw/` but in **`data/raw/transcripts_raw/`** (read-only): two Google-Docs PDFs.
- `Audio Transcripts.pdf`: 1014 pages, **18,996 lines** (A 9,500, C 9,496), 949 conversation numbers (1–1234) in 1,236 blocks;
  284 numbers repeat. Grouped as `Conversation N` → `Turn K` → `Agent:` / `Customer:`. Script: mixed Kannada + Latin
  (15,644 lines), Latin-only 3,352. Style already close to ours (English in Latin, `Runamargaದಿಂದ`), but **digits** in 4,143 lines
  (`45 lakh`, `₹2,00,000`) and **formal written Kannada** where speakers were colloquial.
- `Audio Transcripts 3.pdf`: 2 pages, 23 lines, 2 conversations; 20 of 23 lines lost glyphs in extraction → unusable.
- It is **the role-play script these recordings were made from**: its first agent line is the most common agent utterance in the audio.

Dependency (explained before installing): `pypdf==6.21.4` into `.venv` (pure Python, no dependencies). `uv pip install --dry-run` → `+ pypdf==6.21.4` only; freeze diff `=> pypdf==6.21.4`; torch 2.9.1+cu128 unchanged.

### 2026-11-03: extraction repair (`src/kanglish_stt/transcripts.py`, `scripts/parse_transcripts.py`)
pypdf gives one word per line, splits Latin/Kannada parts of a word, and emits Kannada in **visual order** (vowel sign before virama+consonant):
`ನಮಸಾ್ಕರ` → `ನಮಸ್ಕಾರ`, `ಬೇಕಿತು್ತ` → `ಬೇಕಿತ್ತು`, `ಮಾಡುತೆ್ತೕವೆ` → `ಮಾಡುತ್ತೇವೆ` (reorder + NFC). Not recoverable: dropped reph (`ಸಂಪೂಣ` for ಸಂಪೂರ್ಣ), NUL glyphs.
Check: Kannada words that SraVaani also produces somewhere: raw extraction 46.5% → after repair **87.0%**.
```
Audio Transcripts 3.pdf: 23 lines (A 12, C 11), 2 conversations, damaged (lost glyphs) 20
Audio Transcripts.pdf: 18996 lines (A 9500, C 9496), 949 conversations, damaged (lost glyphs) 896
total 19019 lines; (conversation, turn, side) keys 14637, keys with >1 line 4347
```

### 2026-11-03: matching (`scripts/match_transcripts.py`), three attempts
1. **Line-only** (each clip's draft vs every line, cross-script similarity on romanised text): matches mostly landed on generic lines repeated across
   conversations; metadata confirmed only ~50% even at score > 0.9, and a conversation's matches pointed to many different script conversations.
2. **Whole-conversation alignment** (TF-IDF over all turns): too flat; median second/best = 0.985 (templated conversations).
3. **Metadata first (used):** the line at the clip's own (conversation, turn, side), checked against a random-conversation control:
```
Q1 A/C: own line median 0.20 / 0.17 = random 0.22 / 0.17   -> transcripts don't cover Q1
Q2 A/C: own line median 0.42 / 0.19,  random 0.23 / 0.17   -> no usable signal
Q3 A: own line median 0.76, >= 0.70: 69.4%  | random median 0.23, >= 0.70: 1.9%  (false-accept estimate)
Q3 C: own line median 0.77, >= 0.65: 70.0%  | random median 0.18, >= 0.65: 0.8%
```
Rule: own line, score >= C 0.65 / A 0.70 (from the control above, train/dev only), and >= 0.05 above the best *different* line elsewhere.
```
split  side  clips  matched  hours  ambiguous  no match  no-match reasons
train  A      1676      328   0.31        277      1071  {'below_threshold': 394, 'no_own_line': 677}
train  C      1447      275   0.20        208       964  {'below_threshold': 391, 'empty_draft': 11, 'no_own_line': 562}
dev    A       199       45   0.04         33       121  {'below_threshold': 72, 'no_own_line': 49}
dev    C       163       40   0.03         29        94  {'below_threshold': 58, 'empty_draft': 2, 'no_own_line': 34}
matched by batch: {'Q3': 683, 'Q2': 5}
```
20 random matches shown to you (texts in `logs/*_match_transcripts.log`, git-ignored: names). All 20 are the right line; the systematic difference
is **formal script vs colloquial speech** (spoken `ತಿಳಿಸ್ತೇವೆ`, transcript `ತಿಳಿಸುತ್ತೇವೆ`; `ಮಾಡ್ಕೊಂಡಿದ್ದೇವೆ` vs `ಮಾಡಿಕೊಂಡಿದ್ದೇವೆ`; `ನನ್ನ ಹೆಸ್ರು` vs `ನನ್ ಹೆಸರು`).

### 2026-11-03: conversion to style-guide form (`to_style`, `scripts/convert_matched.py`)
Latin word + separate bound suffix → joined (`WhatsApp ಗೆ` → `WhatsAppಗೆ`); English lowercased when the models write it lowercase (203-word vocabulary
from the drafts); acronyms and domain-term brands keep casing; capitalised unknown words (names) kept; domain_terms.yaml + clean-up applied.
Original kept in `text_original`. Not usable: digits (spoken form unknown), lost glyphs, extraction glitches, other script.
```
split  side  matched  usable  hours  issues
train  A         328     314   0.28  {'digits': 13, 'lost_glyphs': 1}
train  C         275     249   0.17  {'lost_glyphs': 22, 'digits': 4}
dev    A          45      43   0.04  {'digits': 2}
dev    C          40      38   0.03  {'digits': 1, 'lost_glyphs': 1}
text changed by conversion: 543 of 688
test_v2_core: 60 of 100 clips have a transcript line at their own (conversation, turn, side) (Q1 11, Q3 45, Q2 4; metadata only)
```
Not converted automatically: Kannada formal → spoken forms; Latin-script names inside Kannada sentences (STYLE_GUIDE §6 wants Kannada script).

### 2026-11-03: label sources (`scripts/build_labels.py`; source `matched_transcript`, train/dev only)
```
split   clips  hours |  script  matched_transcr.  auto-agreed  human |  unlabelled
train    3123   2.86 |  0       563  0.46h        0            0     |  2560  2.41h
dev       362   0.33 |  0        81  0.06h        0            0     |   281  0.27h
leakage guard on auto_v1 manifests: PASSED (1288 entries vs ['test_v2', 'test_v2_core'])
> pytest
98 passed
```
Test clips: never matched (no model output on test), never used as training labels.

### 2026-11-03: your decisions (no human transcription available)
1. test references = matched script lines (finding the line with a SraVaani draft is fine; text from the script). Headline metrics:
   number accuracy, loan-term accuracy, English-word accuracy, CER; WER reported as "approximate vs formal script". Lock them.
2. Recover more: (a) digits → spoken number words decided by the draft, (b) formal → spoken forms where the draft has a close
   valid colloquial variant ("script+draft"), (c) re-try ambiguous matches. 3. Retire the LOAN_QUESTIONNAIRES mapping.
4. Then a first small fine-tune (pipeline test) vs untouched SraVaani on test. 5. Show the label table + 20 examples before training.

### 2026-11-03: test clips drafted for matching only
`draft_transcripts.py --split test --test-for-matching` (explicit flag; refused without it). Used only to find script lines and as the
untouched baseline; never loaded into Label Studio, never a label, never used to build the spoken-form table.
```
803 clips drafted, 45.1 min audio in 86s (31x real time) -> data\work\drafts\sravaani\test.jsonl   network_audit: outbound attempts 0
```

### 2026-11-03: numbers (`src/kanglish_stt/numbers.py`)
Parses Kannada + Indian-English number words to values (ನಲವತ್ತೈದು ಲಕ್ಷ, ಏಳುನೂರ ಐವತ್ತು, ಒಂದೂವರೆ ಕೋಟಿ, twenty-five thousand, digit-by-digit).
Parsing only, no generation: an unknown form is just not recovered. Bug found by tests and fixed: the digit regex ate the space before
the number ("Amountನಲವತ್ತೈದು"). Used for (a) value-checked digit recovery, (b) matching and scoring with numbers normalised to digits.
Matching with numbers normalised: Q3 C own-line median 0.77 → 0.82 (random control still <= 2.1%); train C matched 275 → 312.

### 2026-11-03: test_v2_script (LOCKED) = step 1 references
test_v2_core (100 clips) could only get ~45 script lines (Q1/Q2 not in the transcripts) and locks are never overwritten, so a new lock
from all of locked test_v2: every clip matched to its own script line. **References = script text in style-guide form, with NO
draft-derived change** (no spoken swaps, no number words from SraVaani) so they don't lean toward SraVaani. Digits kept: scored by value.
```
test_v2_script: 138 clips from 49 conversations (C 91 = 4.50 min, A 47 = 2.87 min); batches {'Q3': 138}
  dropped: {'lost_glyphs': 9}   references with digits: 10
LOCKED test_v2_script: 138 clips, 138 unique audio, 7.38 min (A 2.87, C 4.5), 49 conversations
manifest_sha256:     bc093ac34b2b84dce1b285ead836ba8aa5839f813084f4d2f2ae60a1b9c3f1c6
audio_hashes_sha256: 8ca9e92f55ea2140d47140205d660c8ecf31b43fc4e7840afbd2628186e47206
```
Phase 6 gate (`run_baseline.py --check-only`) now checks this lock: `PHASE 6 GATE PASSED: test_v2_script locked and unchanged`.
**Honest limits:** (1) selection bias: only clips whose SraVaani draft matched their script line are in the test set (91 of 518 test C clips),
so it favours clips SraVaani already handles; an untouched-SraVaani baseline on it is optimistic. (2) Only 10 references contain numbers:
number accuracy will be very noisy. (3) References are formal script, not verbatim. (4) Q3 only; 49 conversations.

### 2026-11-03: steps 2a-2c (`scripts/recover_labels.py`, `src/kanglish_stt/spoken.py`), train/dev only
2b table (learned over 737 matched train/dev clips; pair kept if Kannada-only, similarity >= 0.6, seen >= 3x, >= 30% of that word's
alignments, real draft word; then swapped per clip only where that clip's draft says it), `data/work/labels/spoken_table.json`:
`ತಿಳಿಸುತ್ತೇವೆ→ತಿಳಿಸ್ತೇವೆ, ಹಾಗೂ→ಹಾಗು, ಮಾಡುತ್ತೇವೆ→ಮಾಡ್ತೇವೆ, ನನ್→ನನ್ನ, ಕಳುಸಿ→ಕಳಿಸಿ, ಸಂಪೂಣವಾಗಿ→ಸಂಪೂರ್ಣವಾಗಿ, ಸಂಪೂಣ→ಸಂಪೂರ್ಣ, ಇದ್ದರೆ→ಇದ್ರೆ,
ನೋಡುತ್ತಿದ್ದೇವೆ→ನೋಡ್ತಿದ್ದೇವೆ, ಕೇಳಬಹುದು→ಕೇಳ್ಬಹುದು, ವಷ→ವರ್ಷ, ಮಾಡಬೇಕು→ಮಾಡ್ಬೇಕು, ಗಾಗಿನೇ→ಗಾಗಿಯೇ, ತುಂಬಾ→ತುಂಬ`.
Mostly colloquial contractions; some repair the PDF's lost reph (ಸಂಪೂರ್ಣ, ವರ್ಷ); `ಹಾಗೂ→ಹಾಗು`, `ತುಂಬಾ→ತುಂಬ` may be the model's spelling habit, not speech.
```
2a digits: 68 clips had digits; fully recovered 59, still unresolved 9; number expressions recovered 62
2b spoken forms: 213 clips changed, 273 words
2c ambiguous retried: 596, now matched 23
```
20 random "script+draft" examples shown to you (`logs/*_recover_labels.log`, git-ignored: names).

### 2026-11-03: questionnaire mapping retired
`scripts/map_agent_script.py`, `configs/agent_script.yaml` removed (in git history); the role-play script replaces them.

### 2026-11-03: label sources (train/dev; test never)
```
split   clips  hours | matched_transcript  script+draft   auto-agreed  human |  unlabelled
train    3123   2.86 |   411  0.30h        221  0.21h     0            0     |  2491  2.35h
         labelled side A: 332 clips, 0.31 h   side C: 300 clips, 0.20 h
dev       362   0.33 |    66  0.05h         28  0.03h     0            0     |   268  0.26h
leakage guard on auto_v1 manifests: PASSED (1452 entries vs ['test_v2', 'test_v2_core', 'test_v2_script'])
> pytest
118 passed
```

### 2026-11-03: step 4 (fine-tune) is blocked
- The SraVaani download is a TorchScript inference export: not trainable. Fine-tuning uses a separate `.nemo` checkpoint from the
  SraVaani-live repo (Google Drive, **access by request**), mainline NeMo (we have 3.0.0; it says `nemo_toolkit[asr,cu12]` for the
  RNNT-loss GPU kernels), **16 GB+ VRAM recommended at batch 4**; its default script freezes the encoder (decoder/joint only), so batch
  1-2 on 6 GB may work but is unproven.
- IndicConformer (120M, fits 6 GB better) still waits for your gated-repo access.
- Training data today: 0.59 h labelled (0.51 h train). A pipeline test, not enough to expect real gains.

---

## Phase 6 (start): untouched SraVaani baseline; IndicConformer fine-tune prepared

### 2026-11-03: your decisions
Spoken-form table: drop `ಹಾಗೂ→ಹಾಗು`, `ತುಂಬಾ→ತುಂಬ` (spelling habits); keep the other 12 (`configs/spoken_forms.yaml`, never learned again).
Access requested for IndicConformer and the SraVaani-live training checkpoint: use whichever arrives first.
While waiting: baseline now; IndicConformer fine-tune config ready; report why train clips are unlabelled.

Labels rebuilt without the 2 pairs: 12-pair table, 199 clips / 209 words changed; train 422 matched_transcript + 210 script+draft (0.51 h), dev 68 + 26.

### 2026-11-03: scoring (`src/kanglish_stt/scoring.py`) and evaluation (`scripts/eval_model.py`)
Metrics: number accuracy (by value), loan-term accuracy (domain terms, any listed spelling, either script; lakh/ಲಕ್ಷ and crore/ಕೋಟಿ
are one concept), English-word accuracy strict (Latin) and any-script, CER strict and romanised (script-agnostic), WER "approximate vs
formal script"; corpus-level; bootstrap 95% CI by conversation. Variants: tel (8 kHz telephone, headline per the brief) and clean.
Three scorer bugs found on the first run and fixed before reporting (tests added):
1. term detection ran after numbers became digits, so "lakh" could never match (customer refs showed 0 terms);
2. Latin-script names in references (a person's name, a town) counted as English words; now only lowercase words and acronyms;
3. the script's "45 lakh" (spoken ನಲವತ್ತೈದು ಲಕ್ಷ) counted as a missed English word; number expressions are now left to number accuracy.

### 2026-11-03: untouched SraVaani baseline on test_v2_script (`experiments/2026-11-03_baseline_sravaani/metrics.json`)
```
== sravaani-0.5-live 29a15303a556-la13 | test_v2_script | tel | 7.38 min audio in 22s
                 clips  number  loan_term  en_strict  en_any  cer     cer_rom  wer_approx
untouched/C         91  0.8571  1.0        0.5382     0.5818  0.2976  0.1724   0.5339
untouched/A         47  1.0     0.5        0.5933     0.6268  0.2552  0.1975   0.5612
untouched/all      138  0.9091  0.6471     0.562      0.6012  0.2798  0.1829   0.5447
+cleanup/C          91  0.8571  1.0        0.5818     0.5818  0.285   0.1677   0.513
  customer: CER 95% CI (0.244, 0.3549), romanised CER CI (0.1456, 0.2031); numbers in refs 7, loan terms 5, English words 275
== clean (16 kHz): customer cer 0.3298 (0.2742, 0.3847), cer_rom 0.1551, en_strict 0.4545, en_any 0.5491, wer 0.5252
network_audit: outbound attempts 0
```
Reading it: number (n=7) and loan-term (n=5) accuracy are too small to mean much. Romanised CER (17%) vs strict CER (30%): about
half the character errors are script choice (English written in Kannada, Tamil/Devanagari fragments), not mishearing.
Part of the strict CER is the references: names are in Latin in the script (a person's name and locality) while the model writes them in
Kannada script, which STYLE_GUIDE §6 actually asks for (c403: 44/54 char errors on a largely correct hypothesis).
Same caveats as the lock: selected by SraVaani matches (optimistic for SraVaani), formal script, seen speakers, Q3 only.

### 2026-11-03: IndicConformer fine-tune prepared (`configs/finetune/indicconformer_kn_rtx3050.yaml`, `scripts/finetune_indic.py`)
fp16 (16-mixed), batch 8 × accumulation 4 = effective 32, decoder-only first (encoder frozen; 0.5 h of data), AdamW 1e-4, cosine,
warmup 50, max 40 epochs (~800 steps), early stopping on val_wer (patience 6), num_workers 0 (Windows), 8 kHz telephone audio.
Order: leakage guard → training-text manifests → data checks → [model] tokenizer round-trip check → train → save .nemo → eval_model.
```
> .venv-indic\Scripts\python.exe scripts\finetune_indic.py --dry-run
leakage guard PASSED: 726 train/dev entries vs ['test_v2', 'test_v2_core', 'test_v2_script']
train: 632 clips, 0.513 h (matched_transcript 422, script+draft 210), latin_share 0.998
dev: 94 clips, 0.076 h
optimizer_steps_per_epoch 20, max_steps_estimate 800
nemo 1.23.0rc0 | torch 2.3.1+cu121 | lightning 2.2.5 | cuda True NVIDIA GeForce RTX 3050 6.0 GiB
DRY RUN OK. Model file present: False
```
**Likely blocker:** 99.8% of training labels contain Latin-script English. If IndicConformer's tokenizer is Kannada-only (likely for a
Kannada model; can't confirm until it downloads), almost no label survives the round trip and the script refuses rather than train on
mangled text. Fixing that means a new bilingual tokenizer (decoder/joint retrained from little data) — SraVaani (multi-script tokenizer)
fits our style guide better.

### 2026-11-03: why 2,491 train clips are unlabelled (`scripts/unlabelled_report.py`)
```
reason                  clips  hours     A     C  by batch
batch_not_in_script       348   0.35   173   175  {'Q1': 169, 'Q2': 179}
no_own_line              1239   1.11   677   562  {'Q3': 1239}
empty_draft                 5   0.00     0     5
below_threshold           357   0.24   194   163
ambiguous                 510   0.60   294   216
matched_not_usable         32   0.04     6    26
```
no_own_line: **the conversation is missing from the script PDF** (181 of 408 Q3 train conversations, mostly numbers 467–744; both
naming series). The files are "Audio Transcripts.pdf" and "Audio Transcripts 3.pdf": an "Audio Transcripts 2" may hold them.
dev: 268 unlabelled (Q1/Q2 69, no own line 83, below threshold 51, ambiguous 63, not usable 2).

### VERIFY
```powershell
.venv\Scripts\python.exe scripts\eval_model.py --model sravaani --tag baseline_sravaani   # expect: tel customer cer 0.2976, cer_rom 0.1724
.venv-indic\Scripts\python.exe scripts\finetune_nemo.py --config configs/finetune/indicconformer_kn_rtx3050.yaml --dry-run   # (renamed from finetune_indic.py; now 686 clips)
.venv\Scripts\python.exe scripts\unlabelled_report.py                                    # expect: train 2491 unlabelled, no_own_line 1239
```

---

## Phase 6: second script PDF, IndicConformer, scoring v2, model choice

### 2026-11-03: your decisions
IndicConformer access granted; "Audio Transcripts 2.pdf" added; SraVaani-live checkpoint requested (pending). Scoring: names count in
either script, CER with and without names, "English words in Latin script" is a headline metric (fine-tuning must fix it). Then:
(a) new PDF, same rules; (b) IndicConformer tokenizer proof; (c) IndicConformer untouched vs SraVaani, same 10 clips;
(d) recommendation; (e) SraVaani-live config for the RTX 3050. STOP before fine-tuning.

### Scoring v2 (`src/kanglish_stt/scoring.py`)
Names = capitalised Latin words in a reference that aren't acronyms or known brands (to_style lowercases common English). Aligned to
the hypothesis word by word; correct in either script when romanised similarity >= 0.8, or <= 1 letter apart for names of >= 3 letters
(e.g. `Acharya`/`ಆಚಾರ್ಯ` romanise to "acharya"/"acarya"; caught by a test). CER names-either-script = that word stands in the reference; CER without names
= names and their aligned hypothesis words removed. A wrong name still counts as an error.

### (a) "Audio Transcripts 2.pdf"
```
Audio Transcripts 2.pdf: 14826 lines (A 7416, C 7410), 1010 conversations, damaged (lost glyphs) 487
new PDF conversation numbers: 466-485 (20) and 1000-2000; repair check: 73.9% of its Kannada words also produced by SraVaani
previously missing Q3 conversations now covered: train 15 of 181, dev 1 of 13, test 4 of 55
still missing train ids per hundred: {400: 13, 500: 73, 600: 66, 700: 14}
```
It doesn't cover 500–745, where the gap is. Its 1100s are not the Q2 audio (Q2 own-line median 0.20 = random 0.16).
Same thresholds; control still clean (Q3 A random >= 0.70: 1.5%, C >= 0.65: 0.9%):
```
train A matched 333 -> 364, C 312 -> 337 | test matched 156 (not added: test_v2_script lock is never overwritten)
labels: train 466 matched_transcript (0.35 h) + 220 script+draft (0.20 h) = 686 clips, 0.55 h (was 632, 0.51 h)
        dev 69 + 26 = 95 clips | leakage guard PASSED (1562 entries vs test_v2, test_v2_core, test_v2_script)
unlabelled train 2437: Q1/Q2 348, no own line 1066, below threshold 407, ambiguous 573, not usable 38, empty 5
```

### (b) IndicConformer tokenizer (`scripts/check_tokenizer.py`)
```
IndicConformer: EncDecHybridRNNTCTCBPEModel / MultilingualTokenizer: 22 languages; 'kn' sub-tokenizer:
  vocabulary: 256 pieces | with Latin letters: 1 ('<unk>') | with Kannada letters: 254
  CHANGED '[sample 1, redacted]' -> ' <unk> <unk> ಬೇಕು <unk>'
  CHANGED 'WhatsAppಗೆ ಕಳಿಸಿ' -> ' <unk>ಗೆ ಕಳಿಸಿ'
  CHANGED 'thank you bye' -> ' <unk> <unk> <unk>'
  training labels surviving the round trip unchanged: 1 / 686 (0.1%)
SraVaani: SentencePiece 5000 pieces | with Latin letters: 284 | with Kannada letters: 424
  SAME for all 7 samples ('[sample 1, redacted]', 'WhatsAppಗೆ ಕಳಿಸಿ', 'CIBIL score', ...)
  (redacted for publication; the samples are now made-up lines, rerun the script for current output)
  training labels surviving the round trip unchanged: 682 / 686 (99.4%)
network_audit: outbound attempts 0 (both)
```

### (c) Both models untouched on test_v2_script (`scripts/eval_model.py`, `scripts/compare_models.py`)
IndicConformer: RNNT decoder, `language_id='kn'`, `.venv-indic`. Customer clips, 8 kHz telephone:
```
metric                                     untouched              +cleanup
                               sravaani   indicconf  sravaani   indicconf
English words, Latin script        0.5382        0.0     0.5818     0.5891
CER, names either script            0.224     0.4536     0.2114     0.2399
CER without names                  0.1896     0.5097     0.1748     0.2609
CER strict                         0.2976     0.5695      0.285      0.359
CER romanised                      0.1724     0.2041     0.1677     0.1294
Names, either script               0.5522     0.8657     0.5522     0.8657
English words, any script          0.5818     0.5891     0.5818     0.5891
Numbers (n=7)                      0.8571        1.0     0.8571        1.0
Loan terms (n=5)                      1.0        1.0        1.0        1.0
WER approx vs script               0.5339       0.72      0.513       0.44
SraVaani customer 95% CI: English-Latin (0.462, 0.614), CER names-either (0.187, 0.266)
IndicConformer customer 95% CI: CER names-either (0.411, 0.497)
```
Same 10 clips shown to you (`logs/*_compare_baselines.log`, git-ignored: names). Pattern: IndicConformer writes clean Kannada and gets names
right (no Tamil/Devanagari fragments) but writes every English word in Kannada script; our clean-up only converts listed words
(sir, loan, property), not ಡಿಸ್ಪರ್ಸ್ಮೆಂಟ್ / ಮೆಡಿಕಲ್ / ಕಾರ್ / ಬಾಯ್. SraVaani writes English in Latin but adds foreign-script noise and garbles names.
Note the test set was selected by SraVaani matches (favours SraVaani), yet IndicConformer still wins on names and romanised CER after clean-up.

### (d) Recommendation: fine-tune SraVaani-live (details in the report to you)

### (e) SraVaani-live config (`configs/finetune/sravaani_live_rtx3050.yaml`) and one generic script (`scripts/finetune_nemo.py`)
`finetune_indic.py` renamed and generalised: same steps for both models (leakage guard, training text, tokenizer round-trip refusal,
decoder-only, fp16, checkpoint on val_wer). SraVaani-live: batch 2 × accumulation 16 = 32, encoder frozen (their default), lr 1e-4,
40 epochs (~880 steps), 8 kHz telephone audio, init_from `models/sravaani_live` (the training .nemo, not the TorchScript export).
```
=== SraVaani-live (main .venv)
leakage guard PASSED: 781 train/dev entries vs ['test_v2', 'test_v2_core', 'test_v2_script']
train 686 clips 0.553 h, dev 95 clips; 22 steps/epoch, ~880 steps; torch 2.9.1+cu128, nemo 3.0.0, RTX 3050 6.0 GiB, numba_cuda false
DRY RUN: config, data and guard OK. Blocking a real run: numba CUDA not available (needs numba-cuda[cu12]: dependency change, ask first);
  no .nemo in models/sravaani_live
=== IndicConformer (.venv-indic): same data; nemo 1.23.0rc0, torch 2.3.1+cu121, numba_cuda false
  (and the tokenizer check would refuse: 1/686 labels representable)
```
**Dependency needed before any real fine-tune (not installed):** `numba-cuda` with CUDA-12 support in `.venv` (the SraVaani-live README
installs `nemo_toolkit[asr,cu12]` for exactly this: the TDT/RNNT loss GPU kernels). Dry run first, freeze diff shown, torch must not change.

### VERIFY
```powershell
.venv\Scripts\python.exe scripts\parse_transcripts.py                                     # expect: 14826 + 23 + 18996 lines
.venv\Scripts\python.exe scripts\build_labels.py                                          # expect: train 466 + 220, dev 69 + 26; guard PASSED
.venv-indic\Scripts\python.exe scripts\check_tokenizer.py --model indicconformer          # expect: 256 pieces, 1 Latin (<unk>), 1 / 686
.venv\Scripts\python.exe scripts\check_tokenizer.py --model sravaani                      # expect: 284 Latin pieces, 682 / 686
.venv\Scripts\python.exe scripts\compare_models.py baseline_sravaani baseline_indicconformer   # expect: the table above
.venv\Scripts\python.exe scripts\finetune_nemo.py --config configs/finetune/sravaani_live_rtx3050.yaml --dry-run
```

---

## Phase 6: numba-cuda, IndicConformer as labelling helper

### 2026-11-03: your decisions
Fine-tune SraVaani-live; IndicConformer as helper only. (1) Install numba-cuda (CUDA 12) in `.venv`, dry run, diff, torch stays
2.9.1+cu128, tiny CUDA loss test. (2) IndicConformer on train/dev only (never test): (a) two-model tie-break for ambiguous and
below-threshold clips, compared in romanised form; (b) learn the English back-conversion list. (3) Names: IndicConformer's spelling
where the models disagree and the script supports it. STOP before fine-tuning.

### 2026-11-03: numba-cuda (dependency change, approved)
```
dry run numba-cuda[cu12]: + cuda-core 1.2.2, cuda-toolkit 12.9.2.0, numba-cuda 0.30.4, nvidia-cuda-{cccl,nvcc,nvrtc,runtime}-cu12 12.9.x,
                          nvidia-nvjitlink-cu12 12.9.86; cuda-bindings 13.4.4 -> 12.9.10 (only nemo-toolkit uses it, unpinned;
                          its cu12 extra wants the 12.x series)
```
First loss test FAILED:
```
cuda.bindings.nvjitlink.nvJitLinkError: ERROR_INTERNAL (6)
nvJitLink error log: ERROR 4 in nvvmAddNVVMContainerToProgram, may need newer version of nvJitLink library
```
Cause (proved): torch ships its own nvJitLink 12.8 and loads it first; the 12.9 NVVM then emits code too new for it:
```
numba_only   nvJitLink reports version (12, 9)
torch_first  nvJitLink reports version (12, 8)
```
(numba itself found the pip CUDA 12.9 NVVM/libdevice, not the system CUDA 13.2 toolkit.)
Fix: pin the pip CUDA toolkit to 12.8 to match torch (`cuda-toolkit==12.8.*`: nvcc/nvrtc/runtime/cccl 12.9 -> 12.8). Total diff vs before:
```
=> cuda-bindings==12.9.10   <= cuda-bindings==13.4.4
=> cuda-core==1.2.2  => cuda-toolkit==12.8.2.0  => numba-cuda==0.30.4  => nvidia-cuda-cccl-cu12==12.8.90
=> nvidia-cuda-nvcc-cu12==12.8.93  => nvidia-cuda-nvrtc-cu12==12.8.93  => nvidia-cuda-runtime-cu12==12.8.90  => nvidia-nvjitlink-cu12==12.9.86
torch 2.9.1+cu128 cuda 12.8 True
```
`scripts/check_cuda_loss.py` (under network_audit):
```
torch 2.9.1+cu128 | cuda True NVIDIA GeForce RTX 3050 | numba.cuda.is_available() True
RNNT warprnnt_numba  loss 125.59805
RNNT pytorch         loss 125.59805
RNNT numba vs pytorch: |loss diff| 0.00e+00, max |grad diff| 7.87e-06 -> PASS
TDT  numba CUDA       loss 42.53719, grad finite and non-zero -> PASS
CUDA loss test: PASS                      network_audit: outbound attempts 0
gpu_smoke_test.py (re-run after the change): forward 15.6 ms, peak VRAM 74 MiB, PASS
```
Pins in `requirements/base.txt` (with the reason); `requirements/lock-win-gpu.txt` regenerated.

### 2026-11-03: IndicConformer drafts (train/dev only)
```
3123 clips drafted, 171.6 min audio in 284s (36x real time)   network_audit: outbound attempts 0
362 clips drafted, 20.1 min audio in 28s (44x real time)      network_audit: outbound attempts 0
test drafts exist (must be False): False
```

### 2026-11-03: (2b) learned English back-conversion (`scripts/learn_backconvert.py`)
Aligned IndicConformer drafts with usable train/dev labels; kept Kannada-script -> lowercase English pairs seen >= 3x, >= 50% of that
word's alignments, romanised similarity >= 0.5, >= 3 letters. First pass had dangerous entries (ಆ->a: ಆ = "that"; ಅ->a; ಕಾಲ್->call: also
"leg"; ನಾಮ->name): blocked via `backconvert_never` in `configs/spoken_forms.yaml`.
```
learned back-conversions: 75 (curated list already has 76)
most frequent: ಸಿರ->sir (240), ಮ್ಯಾಮ್->mam (74), ಫುಲ್->full (68), ನೇಮ್->name (66), ದೇಟೇಲ್ಸ್->details (62), ಫಿನಾನ್ಷಿಯಲ್->financial (39),
ಸರ್ವಿಸ್->services (36), ಬ್ಯುಸಿನೆಸ್->business (18), ಅಪ್ಡೇಟ್->update (13), ವೆಹಿಕಲ್->vehicle (11), ಪುರ್ಚಸ್->purchase (10), ...
```
Used via `clean(text, extra_map=...)` for IndicConformer drafts only (default clean() unchanged).

### 2026-11-03: (2a) matching with IndicConformer as evidence and the tie-break
`match_transcripts.py --model indicconformer` (same thresholds) and its random-conversation control:
```
Q3 A: own line median 0.87, >= 0.7: 94.1%   | random median 0.24, >= 0.7: 1.9%
Q3 C: own line median 0.89, >= 0.65: 92.7%  | random median 0.20, >= 0.65: 3.1%
Q1/Q2: no correspondence (Q2 C own 0.22 vs random 0.18)
```
Rule: a SraVaani-ambiguous or below-threshold **Q3** clip is accepted when IndicConformer matches the own line on its own (threshold +
margin) AND SraVaani doesn't contradict (own >= rival). Bug found and fixed: the matcher stores below-threshold as decision "no_match"
(why "below_threshold"); the first run never offered those 444 clips to the tie-break (it reported 74, all from ambiguous).
```
tie-break by IndicConformer agreement (Q3): 307 clips (from ambiguous 74, from below-threshold 233); usable 298, 0.22 h
2a digits: 87 clips had digits; fully recovered 73 (6 with IndicConformer's draft); spoken forms: 270 clips, 284 words
names -> IndicConformer's Kannada spelling: 236 names in 74 clips; SraVaani's word disagreed for 73
```
(3) Names: a Latin name becomes IndicConformer's aligned Kannada word when it is the same name (romanised similarity >= 0.8 or <= 1
letter apart) and the sentence is Kannada (STYLE_GUIDE §6). Limitation: romanisation differences leave some names unconverted
(`ಮೈಸೂರು` "maisuru" vs "mysuru"), so a line can end up mixed (`<name> <locality>, Mysuru, ಕರ್ನಾಟಕ`) — not wrong, half-converted.
Examples (5 tie-break, 5 names) in `logs/*_tiebreak_name_examples.log` (git-ignored: names).

### 2026-11-03: label sources (train/dev; test never)
```
split   clips  hours | matched_transcript  script+draft   auto-agreed   human |  unlabelled
train    3123   2.86 |   632  0.45h         305  0.28h    283  0.31h    0     |  1903  1.81h
         labelled side A: 653 clips, 0.63 h   side C: 567 clips, 0.42 h
dev       362   0.33 |    99  0.07h          33  0.03h     38  0.04h    0     |   192  0.19h
leakage guard on auto_v1 manifests: PASSED (2780 entries vs ['test_v2', 'test_v2_core', 'test_v2_script'])
unlabelled train 1903: Q1/Q2 294, no own line 986, below threshold 196, ambiguous 389, not usable 33, empty 5
```
Script-based labels: train 937 clips / 0.73 h (was 686 / 0.55 h): +251 clips. `auto-agreed` is new: with a second model the earlier
agreed rule (both drafts pass clean-up and agree at romanised similarity >= 0.90) applies; label = SraVaani's cleaned draft
(Q1 46, Q2 19, Q3 256 clips incl. 91 with no script line). It is self-training data and may teach SraVaani its own errors:
`label_sources` in the fine-tune config decides whether it's used.

### 2026-11-03: fine-tune dry run (SraVaani-live config)
```
leakage guard PASSED: 1390 train/dev entries vs ['test_v2', 'test_v2_core', 'test_v2_script']
train 1220 clips 1.05 h (matched_transcript 632, script+draft 305, auto-agreed 283); dev 170 clips 0.145 h
39 optimizer steps/epoch, ~1560 steps; numba_cuda true
DRY RUN: config, data and guard OK. Blocking a real run: no .nemo in models/sravaani_live (checkpoint access pending)
> pytest
127 passed
```

### VERIFY
```powershell
.venv\Scripts\python.exe scripts\network_audit.py scripts\check_cuda_loss.py   # expect: RNNT numba == pytorch, TDT PASS, 0 outbound
.venv\Scripts\python.exe -c "import torch; print(torch.__version__)"           # expect: 2.9.1+cu128
.venv\Scripts\python.exe scripts\learn_backconvert.py                          # expect: 75 learned back-conversions
.venv\Scripts\python.exe scripts\recover_labels.py --examples 0                # expect: tie-break 307 (74 + 233), names 236
.venv\Scripts\python.exe scripts\build_labels.py                               # expect: train 632 / 305 / 283; guard PASSED
.venv\Scripts\python.exe scripts\finetune_nemo.py --config configs/finetune/sravaani_live_rtx3050.yaml --dry-run   # expect: only the checkpoint blocks
```

---

## Local voice test tool (before fine-tuning)

### 2026-11-03: your request
Test both models with your own voice: record (browser mic) or upload (m4a, wav, mp3, ogg/opus from WhatsApp); BOTH untouched models
side by side with raw output, output after our clean-up, and time; a "phone quality" (8 kHz) toggle; recordings saved in
`data/my_tests/` (git-ignored), never in train/dev/test, never trained on unless you say so. 127.0.0.1 only, no internet/telemetry.

### Built
- `scripts/mytest_server.py` (FastAPI + uvicorn, already in `.venv`): page inline (no external scripts/fonts/CDNs), strict
  Content-Security-Policy, bound to 127.0.0.1:8090, socket guard on. SraVaani in this process.
- `scripts/ic_worker.py`: IndicConformer in `.venv-indic`, started by the server, stdin/stdout pipes only (NeMo's stdout logs moved to
  stderr), socket guard on. Both models load once (~1 min).
- Uploads are sent as raw bytes (FastAPI form uploads would need `python-multipart`: avoided, no new dependency).
- `kanglish_stt.audio`: PyAV now also decodes .webm/.opus/.ogg/.oga/.mp3/.3gp/.amr (browser recordings, WhatsApp voice notes).
- Clean-up per model: `clean()` (script filter, domain_terms.yaml, curated Kannada-script English); IndicConformer also the learned
  back-conversion list. Each test saves: original file, the 16 kHz wav the models heard, result.json.
- Tests: the five compressed formats decode (tone encoded with PyAV, decoded through our reader); no manifest under
  `data/work/manifests` mentions `my_tests`.

### Smoke test (a train clip, files removed afterwards)
```
GET /: HTTP 200 | CSP: default-src 'none'; ... | external URLs in page: []
POST clip.wav phone=0: HTTP 200 | network attempts 0
  sravaani       15.96 s (first request: GPU warm-up)   indicconformer 0.83 s
  indicconformer raw [8-word clip transcript, redacted] -> cleaned: same line, hello/sir/purchase/business/loan now in Latin
POST clip.wav phone=1: HTTP 200 | sravaani 3.38 s, indicconformer 0.19 s
POST recording.webm (opus, 48 kHz): HTTP 200 | sravaani 0.1 s, indicconformer 0.2 s
unsupported type: 400 | empty body: 400 | path traversal attempt: 404 | LAN address: not reachable
server log BLOCKED lines: 0 | worker log BLOCKED lines: 0 | data/my_tests git-ignored
```

### VERIFY
```powershell
.venv\Scripts\python.exe scripts\mytest_server.py      # wait for "open http://127.0.0.1:8090", then open it in the browser
# expect: Record / upload works; two cards (SraVaani, IndicConformer) with raw, cleaned, seconds; files appear in data\my_tests
```

---

## SraVaani-1.0 evaluated (third model)

### 2026-11-03: your request
Access accepted to ARTPARK-IISc/SraVaani-1.0 (full TDT-CTC, ~430M, MIT). Read its code first (same checks), add it to the voice
test tool, run it untouched on test_v2_script side by side with time per clip and VRAM, tokenizer proof, recommend 1.0 vs 0.5-live
(sentence-level after VAD is fine if < ~300 ms per utterance), check whether the GitHub checkpoint request covers 1.0. STOP before fine-tuning.

### Download and code review
`fetch_models.py --only sravaani_1`: revision a7254684e699e464fb70d10ad301e28fa0330cad, model-asr.fp16.ts 908.8 MB, MIT.
Read `modeling_sravaani.py`, `processing_sravaani.py`, `configuration_sravaani.py`: only network path is `snapshot_download` when
given a repo id (we pass the local folder, offline mode, socket guard); no eval/exec/subprocess; `torch.load` only for preproc.pt.
Full-utterance TDT greedy decoding (not streaming); fp32 on GPU unless fp16 is requested. Adapter: `src/kanglish_stt/models/sravaani1.py`.

### Tokenizer (`check_tokenizer.py --model sravaani1`)
```
SentencePiece 5000 pieces | with Latin letters: 284 | with Kannada letters: 424
all 7 samples SAME; training labels surviving the round trip unchanged: 682 / 686 (99.4%)
tokenizer.model and preproc.pt are byte-identical to SraVaani-0.5-live's (same SHA-256)
```

### Untouched on test_v2_script, customer clips, tel (`eval_model.py`, now one clip at a time, GPU-synced, + peak VRAM)
```
untouched                       srav-0.5   srav-1.0 fp32  srav-1.0 fp16  indicconformer
English words, Latin script        0.5382        0.0836         0.0836        0.0
CER, names either script           0.224         0.4591         0.4591        0.4536
CER romanised                      0.1724        0.2907         0.2907        0.2041
Names, either script               0.5522        0.5522         0.5522        0.8657
+cleanup English Latin / CER-names 0.5818/0.2114 0.5382/0.2981  same          0.5891/0.2399
latency, steady state (clean run): median 73 ms   66 ms         46 ms         170 ms
                                   p90    119 ms   99 ms         61 ms         228 ms
peak VRAM MiB                      1741           1777          898           618
network_audit: outbound attempts 0 (all runs)
```
fp16 = fp32 accuracy on this set. The first variant run per model includes TorchScript warm-up (new input lengths re-specialise the
graph): max 2.8–3.5 s, fp16 tel median 289 ms. Steady state is the clean run. "VRAM after load 0" for the SraVaani models: they load
weights lazily on the first call, so only the peak is meaningful.

### Less biased check (test_v2_script was selected via 0.5-live matches)
Untouched models on train/dev clips whose script line was confirmed by EITHER model; reference = pure script text; clean audio:
```
all script-confirmed clips (1069)        En-Latin  CER-names  CER-rom  names
  sravaani-0.5-live                      0.391     0.378      0.234    0.612
  sravaani-1.0                           0.027     0.603      0.305    0.699
  indicconformer                         0.000     0.609      0.260    0.777
IndicConformer tie-break clips, where 0.5-live had failed (298)
  sravaani-0.5-live                      0.188     0.551      0.370    0.458
  sravaani-1.0                           0.007     0.661      0.311    0.712
```
SraVaani-1.0 writes English in Kannada script (like IndicConformer) although its tokenizer can write Latin; on hard clips it hears a
bit better than 0.5-live (romanised CER 0.31 vs 0.37) and gets names better.

### Checkpoint access (GitHub)
`ARTPARK-Speech-Models/SraVaani` (1.0): `SraVaani-nemo-checkpoint.nemo` (~1.7 GB), its own Google Drive folder and its own request form.
`ARTPARK-Speech-Models/SraVaani-live`: a different folder and a different form. **The live request does not cover 1.0.** Same recipe
for both: NeMo, encoder frozen by default, 16 GB VRAM recommended at batch 4, numba-cuda required (installed and tested here).

### Voice test tool: third card
SraVaani-1.0 in fp16 (same accuracy, half the VRAM); clean-up for it also uses the learned back-conversion list; all three models
pre-warmed at start-up. GPU use with all three loaded: 3996 / 6144 MiB. Smoke test: 3 cards, 0 network attempts.
Still: a never-seen clip length can cost SraVaani-1.0 a ~3 s re-specialisation (seen once in the smoke test).

### VERIFY
```powershell
.venv\Scripts\python.exe scripts\check_tokenizer.py --model sravaani1        # expect: 284 Latin pieces, 682 / 686
.venv\Scripts\python.exe scripts\eval_model.py --model sravaani1 --tag baseline_sravaani1   # expect: tel C En-Latin 0.0836, CER-names 0.4591
.venv\Scripts\python.exe scripts\compare_models.py baseline_sravaani baseline_sravaani1 baseline_sravaani1_fp16 baseline_indicconformer
.venv\Scripts\python.exe scripts\mytest_server.py                             # expect: 3 cards at http://127.0.0.1:8090
```

---

## Unbiased test set, back-transliteration, model choice revisited

### 2026-11-03: your decisions
Your own voice tests: SraVaani-1.0 hears much better (~80% of words incl. "Skoda Slavia"); its problem is writing English in Kannada
script, an output habit. So: (1) an unbiased test set (no model output in selection), all models on it; (2) SraVaani-1.0 +
back-transliteration (offline, English dictionary check, fixed domain_terms) scored next to 0.5-live on both test sets;
(3) 4th card in the voice tool; (4) recommendation from the unbiased set; fine-tune 1.0 first if its .nemo arrives.
Fix "to"->"turnover" and "lakhs"->"lakh" first.

### Clean-up bugs fixed
Cause: `loanword_maps()` turned domain_terms.yaml Latin **variants** (meant for matching) into rewrites: `TO` (turnover variant) made
every "to" a "turnover"; lakhs/lac/lack -> lakh and civil -> CIBIL changed spoken words (verbatim rule). Now only case changes of the
canonical form (emi -> EMI) and Kannada-script -> Latin conversions. Regression tests added. Labels rebuilt: 3 of 1,117 script labels
changed (2× turnover -> to, 1× lakh -> lakhs). Locked test_v2_script references: 0 of 138 affected (checked by recomputing).

### (1) test_v2_meta (LOCKED): metadata-only selection (`scripts/make_meta_test.py`)
Locked test_v2 clips get their script line from (conversation, turn, side) only: Q3; conversation number in exactly one script block;
exactly one line at that key; not damaged; plausible length (4–25 reference chars per audio second). No model output used.
```
test_v2_meta: 203 clips from 35 conversations (C 137 = 6.45 min, A 66 = 3.89 min)
  excluded: not_Q3 135, conversation number missing or repeated 454, damaged 8, implausible length 1, no/several lines 2
  overlap with test_v2_script: 68; never selected by any model: 135
  reference-error estimate (train, same rules, 972 clips): no model draft reaches similarity 0.4: 1.3% (0.5: 2.1%)
LOCKED test_v2_meta: manifest_sha256 8d4067982e35891a2b241c586aeba14b88b7fb0348a0a49976a98ec3539a65df
```

### (2) Back-transliteration (`src/kanglish_stt/backtranslit.py`, tuned by `scripts/tune_backtranslit.py`)
IndicXlit rejected: needs fairseq (conflicts with our torch) and downloads its models on first use. Instead: `wordfreq==3.1.1`
(pure Python, English frequencies bundled, offline; dependency change: +5 small packages, torch unchanged; 0 network attempts).
Kannada-script word -> romanise -> shared phonetic key (Indian-English vowels o~a, e~i; c/k, ph/f, w/v, sh/s, th/t, glide y,
nasal m/n, final u) -> English words within edit distance 1–2 (deletion index) -> accept if similarity >= 0.75, beats the next
candidate by 0.05, and the word is common (zipf >= 3.0), in the script vocabulary, or a rare word on an EXACT match (brand names).
Never converted: Kannada words from the script PDFs, a data-driven guard (143 draft words that align with Kannada labels in train),
and a human list (`backconvert_never`: ಆ, ಅ, ಕಾಲ್, ನಾಮ, ಇದ್ಯಾ, ಇದ್ಯ, ಬೈ). Short function words (to, is, am, of, for, can, new, ...) listed
explicitly in domain_terms.yaml; `ಲಾಕ್/ಲಾಕ್ಸ್ -> lakh/lakhs`.
Tuning on TRAIN SraVaani-1.0 drafts vs pure script labels, confirmed on DEV (test never used):
```
train untouched: En-Latin 0.0241, CER-names 0.5996 -> chosen (min_sim 0.75, min_zipf 3.0): En-Latin 0.7081, CER-names 0.1733,
                 2999 words converted, 22 false (0.7%: converted where the label is Kannada)
dev:   untouched En-Latin 0.0484, CER-names 0.6286 -> En-Latin 0.7116, CER-names 0.1603; 411 converted, 5 false
```
Caveat: the learned back-conversion list (75 words) came from IndicConformer's train drafts, so its spellings favour IndicConformer.

### Results, customer clips, 8 kHz (tel); 95% CI by conversation
```
test_v2_meta (UNBIASED, 137 C clips; refs: 408 English words, 122 names, 21 numbers, 20 loan terms)
                   untouched                          + back-transliteration
                   En-Latin        CER-names          En-Latin               CER-names
  SraVaani-0.5     0.444 (.38-.52) 0.327 (.29-.36)    0.537 (.47-.61)        0.292 (.26-.32)
  SraVaani-1.0     0.012           0.529              0.664 (.60-.72)        0.243 (.20-.29)
  IndicConformer   0.000           0.499              0.760 (.71-.80)        0.184 (.16-.22)
test_v2_script (selected via 0.5-live matches, 91 C clips)
  SraVaani-0.5     0.538           0.224              0.629                  0.210
  SraVaani-1.0     0.084           0.459              0.687                  0.206
  IndicConformer   0.000           0.454              0.716                  0.154
latency (unbiased set, steady state, one clip at a time): 0.5 median 84 ms; 1.0 59 ms; IndicConformer 165 ms (all p90 < 250 ms)
network_audit: outbound attempts 0 (every run)
```
The bias was real: 0.5-live's untouched CER is 0.224 on its own selection, 0.327 on the unbiased set.

### Your recording (SraVaani-1.0 + back-transliteration)
[transcript not kept in the repo: a mixed English/Kannada loan enquiry, about 45 words]
Left: hearing errors (one word misheard, two words merged), ambiguous ಬೈ (buy/by/bye) kept in Kannada script on purpose.

### (3) Voice tool: 4th card "SraVaani-1.0 + back-translit" (same raw output, converted words underlined). Smoke test: 4 cards, 0 network attempts.

### VERIFY
```powershell
.venv\Scripts\python.exe scripts\make_meta_test.py                           # expect: 203 clips, 35 conversations, ref-error 1.3%
.venv\Scripts\python.exe scripts\tune_backtranslit.py                        # expect: chosen 0.75 / 3.0; dev En-Latin 0.71, CER 0.16
.venv\Scripts\python.exe scripts\compare_models.py meta_sravaani meta_sravaani1 meta_indicconformer --variant tel
.venv\Scripts\python.exe -m pytest                                            # expect: all pass
```

### VERIFY (Phase 5b/5c)
```powershell
.venv\Scripts\python.exe scripts\parse_transcripts.py           # expect: 18996 + 23 lines, 949 + 2 conversations
.venv\Scripts\python.exe scripts\match_transcripts.py --explore  # expect: Q3 own >= threshold ~70%, random <= 2%
.venv\Scripts\python.exe scripts\match_transcripts.py --show 20  # expect: matched train A 328 / C 275, dev A 45 / C 40
.venv\Scripts\python.exe scripts\recover_labels.py --examples 20 # expect: 12-pair table; digits 59/68; 2c 23 of 596
.venv\Scripts\python.exe scripts\build_labels.py                 # expect: train 422 + 210, dev 68 + 26; guard PASSED (3 locks)
.venv\Scripts\python.exe scripts\run_baseline.py --check-only    # expect: PHASE 6 GATE PASSED: test_v2_script
```

### VERIFY
```powershell
.venv-ls\Scripts\python.exe scripts\labelstudio_start.py         # leave running; open http://127.0.0.1:8080, log in with the .env values
.venv\Scripts\python.exe scripts\labelstudio_check.py             # expect: 10/10 checks passed
# expect: only "BLOCKED ... raw.githubusercontent.com" (tips) in the server window, never sentry/analytics;
#         a clip in "test_v2 (LOCKED)" plays and its header shows "start: scratch"
.venv\Scripts\python.exe scripts\labelstudio_progress.py          # expect: 0 / 803, 0 / 362, 0 / 3123; gate NOT READY
.venv\Scripts\python.exe scripts\run_baseline.py --check-only     # expect: REFUSING TO RUN THE BASELINE. (exit 3)
```

---

## Voice-tool tags, IndicConformer fine-tune (A1 / A2 / B), want / don't-want

### 2026-11-04: your request
Tags on every voice-tool card (latency, quality, reference check, summary bar, JSON + CSV); then fine-tune IndicConformer on
the script labels with English written in Kannada script: A1 (decoder + joint + CTC), A2 (+ top encoder layers),
B = better of A1/A2 + 283 auto-agreed labels; smoke test, leakage guard, untouched original, evaluation with
back-transliteration, best model as a card. Later: ಬೇಡಿ -> "beady" bug, want / don't-want metric, seen vs never-seen split.

### Voice tool tags (`scripts/mytest_server.py`, `src/kanglish_stt/models/instrument.py`, `scripts/ic_worker.py`)
Per card: audio length; preprocessing (decode + resample, shared); model time split features / encoder / decode (GPU-synced);
clean-up; total + RTF; COLD/WARM (first time this model sees this input length); device, precision, peak GPU memory;
word confidence (min max-prob over a word's tokens), low-confidence words underlined orange (< 0.6); script mix; reference
box -> CER, WER, English-in-Latin, CER names-either + word diff; summary bar (fastest / most accurate); every test's tags in
`data/my_tests/<stamp>_result.json`; `/results.csv`. New cards: IndicConformer + back-translit, fine-tuned A2 and B.
- Text identical to plain `transcribe()`: SraVaani 20/20 (wrappers record what the greedy loop picks from, decode loop
  untouched); IndicConformer 10/10 via NeMo's own `transcribe(return_hypotheses=True)` + ConfidenceConfig. (A direct
  features -> encoder -> decode path gave different text, cause not found; not used.)
- g04 golden clip, warm: SraVaani-1.0 272 ms total (model 61 ms), IndicConformer 471 ms (decode 192 ms of 260); first
  (COLD) runs 0.7-4.2 s. Preprocessing a 48 kHz upload costs ~210 ms, more than any model.
- SraVaani-0.5-live runs fp32 (its export fails the fp16 probe and falls back); the tag shows it.

### Labels (`scripts/make_kannada_labels.py`, `src/kanglish_stt/kannada_labels.py`)
Each English word gets ONE Kannada spelling for the whole set: IndicConformer's own aligned train-draft spelling that
back-transliteration maps back to the same word (draft+bt), else most frequent draft spelling, confirmed name spelling,
list spelling, acronym letters, rule fallback. Train word tokens: draft+bt 3973 (88%), draft 367, lists 96, names 43,
acronym 5, rules 53 (1.2%: rare places + junk Latin fragments already in the labels). Tokenizer: 937/937 round trip,
0 `<unk>` (one `%` written as the spoken word). Full report with examples: `data/work/manifests/auto_v1_kn/report.json`
(git-ignored: label text); counts in `experiments/2026-11-04_ic_kn_labels/`.

### Training (`scripts/finetune_nemo.py`, `scripts/run_ic_finetune_plan.py`, configs `ic_kn_A1/A2/B.yaml`)
fp16, 8 kHz copies, LR 5e-5, batch 8 x 4, early stopping on 132 script-based dev labels (patience 6). Fixed before
training: frozen encoder held in eval mode (BatchNorm), multi-softmax needs `return_language_id`, best checkpoint
reloaded before saving (was: last epoch), UTF-8 mode for NeMo's manifest reader. Leakage guard passed before every run;
original `.nemo` sha256 identical after every run. Smoke tests (50 steps): loss fell in all three.
```
run  trains                       best dev val_wer  epochs  minutes  peak GPU
A1   decoder+joint+CTC (14.1 M)   0.0862            20      12.1     1367 MiB
A2   + top 2/17 encoder layers    0.0450            33      21.7     1763 MiB
B    A2 recipe + 283 auto-agreed  0.0566            29      25.2     1826 MiB   (B recipe chosen on DEV, never test)
```

### Results (test_v2_meta, 8 kHz, + back-transliteration; same scorer and fixed back-transliteration for all)
Every conversation reads the same script, so many test sentences are also training labels
(`scripts/check_text_overlap.py`: 41% of customer references exact, 154/203 clips exact or near-duplicate >= 0.85 vs
train + dev labels). HEADLINE = the 45 customer clips whose sentence was never seen (`scripts/score_seen_unseen.py`,
paired bootstrap by conversation, 29 conversations):
```
customer, NEVER seen (45)   En-Latin  CER     CER names-either   diff vs untouched (95% CI)
untouched                   0.748     0.258   0.186
A1                          0.821     0.209   0.128              En-Latin +0.073 [+0.019, +0.136]  CER-ne -0.059 [-0.082, -0.034]
A2                          0.846     0.191   0.112              En-Latin +0.098 [+0.044, +0.157]  CER-ne -0.074 [-0.102, -0.044]
B                           0.846     0.200   0.114              En-Latin +0.098 [+0.044, +0.161]  CER-ne -0.072 [-0.095, -0.047]
customer, seen (92)         untouched 0.765 / 0.183 / 0.182 -> A2 0.947 / 0.068 / 0.068 (mostly recall of script lines)
agent clips                 62 of 66 seen; seen: CER-ne 0.187 -> A2 0.109; never seen: only 4 clips (too few to say)
whole set (customer)        En-Latin 0.760 -> A1 0.907, A2 0.917, B 0.922; CER-ne 0.184 -> 0.096 / 0.088 / 0.085
```
Reading: fine-tuning helps on new sentences too (intervals exclude 0), by about +10 points English-in-Latin and -7 CER
points; the whole-set gain (+16 points) is about half recall of script sentences. test_v2_script (23 never-seen
customer clips) agrees in direction, wider intervals. Agent-clip CER gate: PASS for all three. Numbers 0.62-0.71, loan
terms 0.90-1.00 (20 terms: noise). Golden clips (4 scored; g01 pending): A2 lost "home loan" on g05 at 8 kHz, B and
A1 equal to untouched on 3 of 4. A2 vs B: no difference we can measure; both are cards in the tool for your own tests.
Summaries: `experiments/2026-11-04_ic_kn_summary/`, `experiments/2026-11-04_seen_unseen_*.json`.

### Want / don't want (`scoring.want_polarity`, in every evaluation)
Clips whose reference says want (ಬೇಕು ...) or don't want (ಬೇಡ, ಬೇಡಿ, ಬೇಕಿಲ್ಲ ...): share where the output says the same;
flips counted separately from missed. Result: 100% for every model, 0 flips, 0 missed - BUT test_v2_meta has 63 "want"
and 0 "don't want" references, test_v2_script 29 / 0, training labels 280 / 0, the whole script 7042 / 3. So the metric
cannot see a don't-want heard as want, and fine-tuning on want-only data may bias toward ಬೇಕು. Needs recordings.

### Back-transliteration bug: ಬೇಡಿ -> "beady" (`configs/kannada_lexicon.yaml`)
Cause: the Kannada guard came only from the script + draft alignment; the script never says don't want. Also flipped:
ಬೇಡಾ bidar, ಬೇಡ್ರಿ berry, ಬೇಡ್ bed, ಬೇಕೂ bike, ಬೇಕ್ bike, ಬೇಕಾದರೆ secondary. Fix: stems ಬೇಕ / ಬೇಡ guarded (every
form); 30/30 forms now untouched; 28 regression cases in `tests/unit/test_backtranslit.py`. All models re-scored after.

### Your clip re-checked (phone quality, warm second run)
Untouched IndicConformer still hears ಬೇಡಿ (word confidence 0.72: not flagged as low), now left as ಬೇಡಿ instead of
"beady". A2: ಬೇಕು (0.91) but a new back-transliteration error ("traffic"-word -> "tragically"). B: ಬೇಕ (want) and
"traffic" right. Warm totals 183-389 ms per card, COLD first runs 0.5-3.6 s.

### Dependency change (approved 2026-11-04)
`numba-cuda[cu12]==0.30.4` into .venv-indic (RNNT loss GPU kernels): 11 packages added, nothing changed;
`requirements/lock-indic-win-gpu.txt` regenerated. uv cache on D: (C: has 0 GB free).

### VERIFY
```powershell
.venv\Scripts\python.exe -m pytest tests/unit -q                                   # expect: 191 passed
.venv\Scripts\python.exe scripts\make_kannada_labels.py                             # expect: rows still containing Latin: 0
.venv-indic\Scripts\python.exe scripts\finetune_nemo.py --config configs/finetune/ic_kn_A2.yaml --dry-run   # 937/937, <unk> 0
.venv\Scripts\python.exe scripts\score_seen_unseen.py --test-set test_v2_meta --tags meta_indicconformer meta_ic_kn_A2 meta_ic_kn_B
.venv\Scripts\python.exe scripts\mytest_server.py --ic-finetuned models\finetuned\ic_kn_A2.nemo models\finetuned\ic_kn_B.nemo
```

---

## SraVaani-1.0 rebuilt in NeMo and fine-tuned (sv1_A); back-translit strong matches; VAD; real-speech set

### 2026-11-04: your request
A natural 33 s English-heavy clip showed the test sets mislead: SraVaani-1.0 ~80% right, IndicConformer (untouched, A2,
B) garbage. Stop IndicConformer fine-tuning (A2 kept as reference). Rebuild a trainable NeMo model from the SraVaani-1.0
TorchScript, verify identical outputs, fine-tune on the script labels (Latin English as is). Fix "prep 7691 ms". VAD
in the tool. Real-speech test set from approved clips. Then: back-translit = old rule but strong matches only.

### Rebuild (`scripts/rebuild_sravaani1_nemo.py`, `scripts/verify_sravaani1_nemo.py`, `kanglish_stt/models/sravaani1_nemo.py`)
The export is unfrozen: its 703 tensors carry NeMo's own names (ConformerEncoder, RNNTDecoder, RNNTJoint). Settings
without weights read from the graph: 17 layers, d_model 1024, 8 heads, conv kernel 9, xscaling (x 32), full attention,
dw_striding x8 (256 channels), TDT durations 0-4, no CTC head; preprocessor from `preproc.pt` (filterbank and window
bit-identical to NeMo's). 703/703 mapped, 0 missing / unexpected / shape mismatch. fp32 copy (fp16 weights widened)
in `models/sravaani1_nemo/`; the export's sha256 is unchanged.
- First check: 9/10 golden + 46/50 dev transcripts equal, encoder outputs up to 10% apart. Cause: NeMo >= 2.4 masks
  padded frames between the subsampling convolutions; the exporting NeMo did not, and every clip has one such frame.
  `UnmaskedConvSequential` restores the old behaviour (inference and training).
- Verified (fp32): **60/60 transcripts identical** (golden tel 5/5, golden clean 5/5, dev 50/50), encoder relative error
  <= 0.09%. fp16 57/60: the export computes features in fp16, the rebuild in fp32.
- Time: graph inspection 14:28 -> verified 14:55 -> smoke passed 15:01 (about 30 minutes).

### sv1_A (`configs/finetune/sv1_A.yaml`)
937 script labels (matched_transcript + script+draft), 8 kHz copies, English in Latin (932/937 round-trip; 5 contain
"-" or "%"); top 2 of 17 encoder layers + decoder + joint train (61 M of 444 M); lr 5e-5, batch 4 x 8, 16-mixed;
leakage guard passed. Smoke: loss 15.3 -> 1.35 in 50 steps, peak 4.6 GB. Dev WER 0.764 before (untouched writes English
in Kannada script) -> best **0.0386** (epoch 8 of 15, early stop). Saved by `scripts/finish_finetune.py` after torch
2.9 refused to reload the run's own checkpoint (fixed in `finetune_nemo.py`).

test_v2_meta, 8 kHz copies, customer clips **never seen in training** (45 clips, 29 conversations):

| | En-Latin | CER | CER names-either |
|---|---|---|---|
| SraVaani-1.0 untouched, no back-translit | 0.000 | 0.666 | 0.491 |
| SraVaani-1.0 untouched + back-translit (old rule) | 0.821 | 0.290 | 0.226 |
| SraVaani-1.0 untouched + back-translit (strong) | 0.805 | 0.350 | 0.250 |
| **sv1_A, no back-translit** | **0.959** | 0.306 | **0.074** |
| sv1_A + back-translit (old rule) | 0.959 | 0.134 | 0.068 |
| sv1_A + back-translit (strong) | 0.959 | 0.177 | 0.066 |
| IndicConformer A2 + back-translit (old rule), for reference | 0.846 | 0.191 | 0.112 |

sv1_A minus untouched + old-rule back-translit (paired bootstrap by conversation): En-Latin +0.138 [+0.083, +0.208],
CER names-either -0.158 [-0.239, -0.099]. Plain CER counts a name written in Kannada script as wrong (references write
names in Latin): sv1_A's 0.306 without back-translit is mostly that; CER names-either is the fair number.
Whole set: customer En-Latin 0.980, CER names-either 0.049; agent clips CER names-either 0.057 (untouched + back-translit
0.215): the agent gate passes. test_v2_script (customer / agent): En-Latin 0.967 / 0.986, CER names-either 0.029 / 0.034.
Golden (4 scored clips, tel): untouched + back-translit En-Latin 0.846, CER 0.173 -> sv1_A 0.923, 0.173 (+ back-translit
1.000, 0.150); clean: 0.846, 0.093 -> 0.846, 0.145 (worse on clean audio).
Latency (test_v2_meta tel, one clip at a time, fp32): median 52 ms, p90 68 ms (untouched fp32: 59 / 87).

User's 33 s clip (6 utterances by VAD, warm, fp16 in the tool): sv1_A per-utterance p50 49 ms, p90 57 ms; untouched
SraVaani-1.0 64 / 104 ms; IndicConformer 276 / 358 ms. Text: sv1_A fixes "down payment", "installment", "ನಾನು" in
utterance 4; new errors "hello man" (ನಾನು), "bye", and a "ಹೌದು" on the last 1 s fragment where untouched gives nothing.
Note: with VAD, untouched SraVaani-1.0 already writes the English-heavy utterances mostly in Latin.

### Back-transliteration: strong matches only (`scripts/tune_bt_strong.py`, `configs/backtranslit.yaml`)
The "isolated words only / mostly English" guards (first try today) took test_v2_meta customer En-Latin from 0.66-0.92
to 0.09-0.13: scripted Kanglish has English in runs. Reverted; instead a phonetic match converts only if it leads the
best other-sounding word by >= 0.1 and the word is common (zipf >= 4.5), in the role-play script's English, a number
word or a loan-domain term; curated / learned map entries always convert; weak matches stay in Kannada script.
Chosen on TRAIN drafts (SraVaani-1.0 + IndicConformer) by a rule fixed beforehand (fewest wrong conversions with mean
CER names-either at most 0.01 worse), confirmed on dev: wrong conversions 68 -> 49, En-Latin 0.712 -> 0.710 /
0.790 -> 0.787, CER names-either 0.161 -> 0.166 / 0.134 -> 0.133. On test_v2_meta never-seen customer clips it costs
SraVaani-1.0 and IndicConformer about 2-4 points of CER names-either (names stay in Kannada script) and helps sv1_A
slightly. Also: offensive words are never produced (a customer name had become a slur under the old rule); ನಾನ್ is in
the Kannada lexicon. All `metrics.json` "+backtranslit" numbers dated 2026-11-04 use the strong rule; the
seen/unseen files `..._bt_{none,previous,current}.json` hold all three side by side.

### Tool and data
- "prep 7691 ms": PyAV's first import (ffmpeg DLLs, 7.9 s) happened inside a request. Now loaded at start-up
  (`audio.warm_up()`); prep = resampling only (33 s: 20-36 ms), tested < 50 ms (`tests/unit/test_prep_timing.py`).
  Decoding the uploaded file (~50 ms per 33 s of webm) is its own grey tag, not in the total: a call streams PCM.
- VAD (`kanglish_stt/vad.py`, energy based, no dependency): long recordings split into utterances (0.5 s pause, 20 s
  cap); every model runs per utterance; per-utterance latency table, "worst utt" tag, │ marks splits. 33 s clip: 6
  utterances in 9 ms.
- Cards: SraVaani-0.5, SraVaani-1.0 (+ back-translit), **SraVaani-1.0 fine-tuned A**, IndicConformer and A2 as
  references; B dropped.
- Real-speech test set: per-clip "approve" checkbox + speaker pseudonym (spk1, spk2...) in the tool;
  `scripts/make_real_speech_test.py [--lock]` builds and locks `test_real_v1` from approved clips with typed
  references; `eval_model.py --test-set test_real_v1` splits long clips with the same VAD. Nothing approved yet.

### 2026-11-05: sv1_A is the main model (IndicConformer reference only)
`scripts/report_sv1.py` (strong back-translit rule), 8 kHz copies:

| test_v2_meta, never-seen customer clips (45) | En-Latin | CER names-either | want / don't want | Kannada kept | Kannada in Latin |
|---|---|---|---|---|---|
| SraVaani-1.0 untouched + back-translit | 0.805 | 0.250 | 17/17 | 0.847 | 1/137 |
| sv1_A raw | 0.959 | 0.074 | 17/17 | 0.964 | 2/137 |
| sv1_A + back-translit | 0.959 | 0.066 | 17/17 | 0.964 | 2/137 |

- Back-translit on sv1_A: CER names-either -0.008 [-0.017, -0.001] (test_v2_script -0.015), English-in-Latin and Kannada
  kept unchanged: a small help (names written in Kannada script -> Latin), no harm.
- New metric `kannada_kept` / `kannada_latinised` (`kanglish_stt.scoring.kannada_kept`): Kannada reference words aligned
  by sound, still in Kannada script vs written in Latin. sv1_A over-corrects 3/453 (test_v2_meta) and 1/361
  (test_v2_script) Kannada words; 3 of the 4 are mixed-script words (half Latin), 1 a whole word. No ಬೇಕು / ಬೇಡ flips;
  both test sets still have no "don't want" reference.
- Voice tool: sv1_A word confidence (NeMo computes it only with `return_hypotheses=True` and frame confidence on);
  sv1_A first; SraVaani-0.5-live off by default (`--with-sravaani05`).
- **fp16 latency trap**: in fp16 the NeMo encoder pays ~650 ms for every new input length (cuDNN kernel set-up; same with
  autocast), fp32 ~45 ms. The tool's "worst utterance 51 ms" was a repeat of the same lengths; real calls have new
  lengths. sv1_A now runs in fp32 in the tool (1.8 GB): the 33 s clip's first run 47-171 ms per utterance.
- Phrase boosting (`configs/boost_phrases.yaml`: 96 phrases = domain terms, number words, Bengaluru places;
  `scripts/eval_boosting.py`, NeMo GPU boosting tree, no Triton): works with the rebuilt model, but no gain. Dev (chooses):
  CER names-either 0.0170 (off) -> 0.0182 / 0.0194 / 0.0216 at alpha 0.5 / 1 / 1.5 -> off chosen. test_v2_meta at
  alpha 1 (descriptive): never-seen customer En-Latin 0.959 -> 0.968, all customer CER names-either 0.049 -> 0.054,
  false phrases 2 -> 4. Latency (fp32): median 46 -> 107 ms, p90 56 -> 159 ms per clip. 33 s clip: alpha 1 gives
  "buy", "Hasur road", "four crores"; alpha 2 over-boosts (whatsapp, magadi road). Off by default.

```
.venv\Scripts\python.exe -m pytest tests/unit -q
.venv\Scripts\python.exe scripts\verify_sravaani1_nemo.py                       # expect: verified true (fp32 60/60)
.venv\Scripts\python.exe scripts\score_seen_unseen.py --test-set test_v2_meta --tags meta_sravaani1 meta_sv1_A --bt-rule none
.venv\Scripts\python.exe scripts\mytest_server.py --ic-finetuned models\finetuned\ic_kn_A2.nemo --sv1-finetuned models\finetuned\sv1_A.nemo
```

---

## sv1_A2 / sv1_B: all ~4 hours, place names, first-run latency, upload warning (2026-11-05)

### Data (`scripts/build_labels_sv1.py`, `scripts/recover_labels.py --evidence sv1_A`)
All 3,485 train + dev clips drafted with sv1_A (3,123 + 362 clips, about 60x real time, 96% pass clean-up). Matching
with the same thresholds (C 0.65 / A 0.70, margin 0.05): own-line scores rose (Q3 customer median 0.81 -> 1.00; random
conversation 3.0% above threshold = the false-accept rate). 1,301 clips match (was 1,017): 284 new. Train script labels
937 -> 1,183 clips (0.74 -> 0.92 h), dev 132 -> 156. Pseudo-labels ("sv1_pseudo": sv1_A draft, every word confidence
>= 0.60, mean >= 0.90, agrees with untouched SraVaani-1.0 at romanised similarity >= 0.90): only **242 clips (0.23 h)**;
1,492 clips fail on "disagrees with untouched". So the trainable data is 1.15 h of the 2.86 h, not 4 h.
Text never leaves data/work/; 20 pseudo-label examples were shown on the console.

### Runs (same recipe as sv1_A; smoke tests passed; leakage guard passed)
| | train clips | best dev WER | epochs | time |
|---|---|---|---|---|
| sv1_A | 937 | 0.0386 (old dev, 132) | 15 | |
| sv1_A2 (script, re-matched) | 1,183 | 0.0336 | 25 | 44 min |
| sv1_B (A2 + 242 pseudo) | 1,425 | 0.0358 | ~28 | 61 min |
Dev (156 clips, same for the three): CER names-either 0.0321 / **0.0241** / 0.0259 -> rule (fixed before) picks sv1_A2;
pseudo-labels do not help on dev. test_v2_meta never-seen customer clips (47): A2 minus A CER names-either -0.020
[-0.034, -0.009], English-in-Latin +0.030 [0.000, +0.069]; B minus A -0.010 [-0.032, +0.008] (not significant).
test_v2_script: no difference is significant. Kannada written in Latin: A 2/316, A2 0/316, B 0/316 (meta, customer).
**The user's natural 33 s clip goes the other way**: A2 and B are worse than sv1_A (A2: "fifteen lakhs" for fifty,
"behal", a garbled opening; B: the model itself writes "Mangaluru" for Bengaluru, and a Santali-script fragment on the
last second). One clip of 6 utterances proves nothing alone, but it is the only natural speech we have.

### Place names (`kanglish_stt/placefix.py`, `configs/place_names.yaml`)
Deterministic post-correction by phonetic key (hasur / hossur -> Hosur, koramangla -> Koramangala), never touches Kannada
script or common English words (house, hose, user). On test_v2_meta it changes 1 word (a missing Kannada suffix case,
harmless); it cannot add accuracy there because the sets have almost no such errors. Training labels contain no
"Hosur" and no Latin-script "Bengaluru" (Kannada script): new recordings are needed to teach the model Hosur itself.

### First-run latency, fp32 (`scripts/measure_latency.py`, 342 utterances, every length new, after the tool's warm-up)
| utterance length | p50 | p90 | max | over 100 ms |
|---|---|---|---|---|
| 0-2 s | 47 | 53 | 97 | 0 / 33 |
| 2-4 s | 49 | 54 | 64 | 0 / 101 |
| 4-8 s | 60 | 67 | 78 | 0 / 109 |
| 8-21 s | 94 | 112 | 169 | 35 / 99 |
New lengths cost nothing extra in fp32 (the 700 ms problem was fp16). Time grows with length (~10 ms per second of
audio): the only utterances over 100 ms are those over ~9 s. Padding to 0.64 s buckets: no real gain (8-21 s p50 91 vs
94 ms) and it changes the text for 13 of 342 utterances (3.8%): not recommended.

### Upload warning (`mytest_server.py`)
An upload matching a train / dev / test / golden recording, by file name OR decoded audio (catches a renamed copy), shows
a red banner and cannot be approved for the real-speech set (HTTP 400). Live test: dev clip, test clip, renamed dev copy
all flagged and blocked; the user's own recording is not flagged. (The test itself approved a re-upload of the user's
clip with a placeholder reference by mistake; the four test results were deleted, 0 approved clips remain.)

### Kannada-only vs English-only vs mixed sentences (`scripts/report_by_sentence_type.py`, 2026-11-05)
Prompted by the user's natural 10 s clip: sv1_A / A2 handle the English part but miss pure-Kannada phrases that
IndicConformer gets (a pronoun and a 3-word Kannada phrase); A2 also turned the pronoun into an English word and
"can" into a number. Untouched SraVaani-1.0 misses the same phrases: a base-model weakness the fine-tunes did not fix.

test_v2_meta (8 kHz), Kannada-only sentences (17 clips, only 34 Kannada words: short scripted replies), main pipelines:
| | CER names-either | Kannada word accuracy (exact) | Kannada kept |
|---|---|---|---|
| SraVaani-1.0 untouched + back-translit | 0.403 | 0.18 | 0.59 |
| sv1_A / sv1_A2 / sv1_B | 0.104 / 0.069 / 0.101 | 0.50 / 0.50 / 0.50 | 1.00 |
| IndicConformer raw | 0.202 | 0.41 | 0.91 |
Mixed sentences (150 clips, 455 Kannada words): Kannada word accuracy untouched 0.69, sv1_A 0.86, A2 0.87, B 0.87,
IndicConformer 0.73; never-seen mixed (32 clips): 0.85 / 0.87 / 0.89 / 0.89 / 0.84. English-only (36 clips): CER
names-either 0.00-0.04 for the fine-tunes. test_v2_script: the same direction (8 Kannada-only clips, 16 words).
So on the locked sets the fine-tunes are NOT worse at Kannada: they are better than both untouched models. But the sets
hold almost no natural pure-Kannada speech, so they cannot confirm or rule out the user's observation.
Training data: 113 of 1,425 labels Kannada-only (8%), 40% of words in Kannada script; mining unlabelled clips for
Kannada-only sentences (IndicConformer all-Kannada, no English found by back-translit, sv1_A hears no English, agrees
with untouched) finds 0 clips: nearly every role-play utterance has an English word ("sir").
Signs of a script prior in the fine-tunes (A2 more than A): frequent script words and numbers where the speaker said
something else, and the agent's "we" verb forms where the speaker said "I".

## External data: IndicVoices Kannada (2026-11-05)

**Credit.** IndicVoices, AI4Bharat (IIT Madras): https://huggingface.co/datasets/ai4bharat/IndicVoices, licensed under
**CC BY 4.0** (https://creativecommons.org/licenses/by/4.0/). Paper: Javed et al., "IndicVoices: Towards building an
Inclusive Multilingual Speech Dataset for Indian Languages", Findings of ACL 2024. We use the Kannada subset only,
filtered and converted to 8 kHz telephone copies (changes made: clip selection, resampling 16 kHz -> 8 kHz -> 16 kHz,
labels = the corpus's `verbatim` field). The audio and labels stay on the local drive (data/, git-ignored).

Download (`scripts/indicvoices_kn.py --download`, gated: terms accepted by the project owner, read token in .env):
90 parquet files, 36.4 GiB, to data/external/indicvoices_kn/ (D:). Speech: 16 kHz FLAC, mostly extempore and
conversational (the conversations were recorded over 8 kHz phone calls), 2,131 speakers.

Kannada-only filter (`--prepare`, rule fixed before reading the train split): no English word tag in the corpus's
`unsanitized_normalized` field (it writes "ಆರ್ಡರ್ [order]"), no Latin letters or digits in the label, back-transliteration
finds no English word, 0.3-20 s, verification "excellent". Each kept clip: 8 kHz copy + the audit's audio hash.

| | downloaded | kept (Kannada-only) | speakers kept |
|---|---|---|---|
| train | 616.2 h, 313,221 clips | **64.8 h**, 58,257 clips (extempore 53.1 h, read 6.4 h, conversation 5.4 h) | 2,069 |
| valid | 7.0 h, 4,126 clips | 0.66 h, 719 clips | 146 |
| dev_natural_kn | | 427 clips, 0.37 h (speaker-spread sample of valid, max 5 per speaker) | 146 |
| train without valid speakers (for training) | | **59.7 h**, 53,370 clips | 1,927 |
Not kept (train): English tag 195,032, back-translit found English 56,595, Latin letters 9,621, duration 5,974.
Leakage guard: all 59,403 external entries pass against the four locked test sets (audio hash, id, speaker,
conversation). IndicVoices' own train and valid splits share speakers (142 of 146): training uses the file without
any valid speaker so dev_natural_kn stays unseen speakers.

**Finding: back-transliteration converts natural colloquial Kannada.** Of the validation clips the corpus marks as
Kannada-only, 51% (774 of 1,511) have a word back-translit turns into English: the filler "haan" -> home (381), ಒಂದ್ ->
and, ನಮ್ -> name, ಮತ್ -> mouth, ನೀವ್ -> new, ಯಾರ್ -> your, ಹಾಲು -> hall, ಅಕ್ಕಿ -> okay. Our Kannada guard comes from the
role-play script, which lacks these spoken forms. Consequences: (1) the back-translit filter removed 56,595 good train
clips (the corpus's tags alone keep 157.9 h) and biases the kept set away from colloquial speech; (2) the main
pipeline (sv1_A + back-translit) would do the same to natural Kannada. Adding the Kannada words of IndicVoices train
clips without English tags (54,295 words seen 2+ times) to the guard: wrong conversions on those clips 51% -> 4%; on
our dev drafts sv1_A is unchanged (En-Latin 0.983, CER names-either 0.022, conversions 8 -> 1) but untouched
SraVaani-1.0 / IndicConformer lose most conversions (En-Latin 0.71 -> 0.35 / 0.79 -> 0.37): use the larger guard for
the main pipeline only. Not applied yet (decision pending). **Update 2026-11-10: applied** for models that write English
in Latin (service pipeline loads data/work/labels/kannada_natural.json); gate v2 refuses to run if the file is missing
and prints "natural-Kannada protected list (IndicVoices): ON".

## Gentle retrains sv1_C1 / sv1_C2 and the evaluation gate (2026-11-10)

### Runs (configs/finetune/sv1_C1.yaml, sv1_C2.yaml; same data: script labels + IndicVoices Kannada)
| | trainable | train | best dev WER (scripted dev) | epochs | time | peak GPU |
|---|---|---|---|---|---|---|
| sv1_C1 | decoder + joint only | 3.44 h, 3,553 clips (IndicVoices 2.97 h) | 0.261 | 13 | 62 min | 3.3 GB |
| sv1_C2 | top 2 encoder layers + decoder (sv1_A recipe) | same | 0.119 | 12 | 62 min | 4.0 GB |
Dev WER before training 0.782 (untouched, same pipeline). 2026-11-10 memory fix used by both: 8 s clip cap, PyTorch
limited to 88 % of the 6 GB card (no spill into system RAM).

### Evaluation gate v1 (scripts/eval_gate.py, configs/eval_gate.yaml; report experiments/gate_report_2026-11-10.md)
Whole service pipeline (streaming endpointer cut at 8 s -> model -> place names -> back-translit). Every model **FAILED**,
the untouched model included. What the numbers say (test_v2_meta, 8 kHz):
| | CER names-either | English in Latin | Kannada word acc. | hallucination (silence / noise / hold music) |
|---|---|---|---|---|
| untouched SraVaani-1.0 | 24.1% | 70.0% | 66.7% | 0.07 |
| sv1_A | 4.7% | 97.5% | 84.0% | 0.17 (hold music 0.45) |
| sv1_A2 | 4.2% | 97.8% | 84.5% | 0.12 |
| sv1_C1 | 16.7% | 87.3% | 75.7% | 0.08 |
| sv1_C2 | 7.9% | 95.5% | 81.8% | **0.02** |
C2 fixed natural Kannada (dev_natural_kn Kannada word accuracy +21-25 points vs sv1_A, CER names-either -11 to -14
points) and the hold-music hallucination; sv1_A stays best on Kanglish, names and amounts (C1/C2 lose amount slots).
Public benchmarks: C1 ≈ untouched, C2 ~1 point worse, sv1_A / A2 ~4-5 points worse (Kathbath, FLEURS, Vaani English).
**Paired-bootstrap fix**: the comparison with the main model resamples whole conversations with replacement, the same
resample for both models, vectorised (count matrix x per-conversation sums). sv1_A2's gate row (0.4 min) is a resume
(`--resume-from-log`: A and C from its log, B from cached outputs) after that fix, not a short run.

### Gate v1 problems found, fixed in gate v2 (2026-11-10)
- **Benchmarks compared a pipeline with a raw model.** Each model's pipeline WER was checked against min(untouched raw,
  untouched pipeline); the pipeline itself costs ~10 WER points on Kathbath (17.5 raw vs 27.1 pipeline, untouched), so
  every model failed, untouched included. v2: candidate PIPELINE vs untouched PIPELINE; raw vs the model card is only
  the scorer validation (within 2 points on Kathbath / FLEURS / IndicTTS). scripts/pipeline_gap.py splits the gap into
  endpointer / place fix / back-translit (runs after the sv1_D gate).
- **Vaani is not a clean benchmark**: our seeded subset is not the official test split, and SraVaani-1.0 was trained
  on Vaani data (overlap can't be excluded; untouched scores 36.7 vs the card's 54.1). v2 reports it, info only.
- **cer_natural** read a missing value (FAIL "–"). v2: measured on a locked held-out set only (real_speech, else
  test_new_speakers), otherwise "pending", never FAIL. dev_natural_kn is sv1_D selection data from now on.
- **Kathbath per-speaker numbers counted 2,199 "speakers"**: file names are `<utterance>-<speaker>-<gender>` and the
  loader took the first part. Fixed (20 speakers per split; unit test).
- **Place slot read Latin spellings only**: the models write ಬೆಂಗಳೂರು / ಉಡುಪಿ in Kannada script. v2 romanises Kannada words
  and uses placefix's phonetic match, alias spellings (Mangalore / Mangaluru) count as one place: sv1_A place 7/35 ->
  33/35, untouched 20/35, C2 30/35 (cached outputs; the 2 sv1_A misses are real). Unit test.
- **yes/no 0% for untouched is real, not an extractor bug**: it writes "okay sir thanks" in Tamil / Devanagari script.
- "Seen" sentences now include sv1_D's training text; cached re-scoring transcribes sets locked after a model's run.

## Q4 recordings, test_new_speakers, sv1_D (2026-11-10)

Pseudonyms only (spk01-spk07; the name map stays in data/work/q4_audit/, git-ignored). E: is read-only, never written.

### Labels (scripts/label_q4.py --prepare; metadata only, test_v2_meta's strict rules)
"new" Q4 clips, B-series (no script, 1,567) skipped: conversation number one block across all script PDFs, exactly one
line at (conversation, turn, side), glyph repair + STYLE_GUIDE conversion clean, 4-25 characters per second; training
speakers also lose locked-test conversations (538). **9,111 clips (9.0 h) pass; 23,697 fail on the conversation
number** (missing from the PDFs or repeated across them): spk06 entirely missing, spk07 almost all repeated.

### Verification (scripts/label_q4.py --verify; sv1_A fp32)
Keep only if romanised similarity(draft, own line) >= 0.65 (C) / 0.70 (A) and own - best other line >= 0.05.
| speaker | kept h | dropped h | kept share |
|---|---|---|---|
| spk01 | 0.00 | 0.56 | 0% |
| spk02 | 1.09 | 2.40 | 35% |
| spk03 (test only) | 0.04 | 1.77 | 3% |
| spk04 (test only) | 1.09 | 0.75 | 66% |
| spk05 | 0.93 | 0.38 | 75% |
| spk07 | 0.00 | 0.01 | 0% |
Dropped: 4,136 below threshold, 1,411 margin (template lines that differ by one amount, e.g. own 1.00 vs other 0.99).
**spk01 and spk03 file numbering does not follow the script**: the draft matches another line almost perfectly
(e.g. own 0.33, other 0.97), and no fixed turn offset explains it (spk03: 285 of 300 clips match no line within ±2
turns). Batched TDT decoding crashed twice with a CUDA illegal memory access; the last 471 clips ran one at a time.

### test_new_speakers (LOCKED 2026-11-10, before sv1_D's gate)
scripts/make_test_new_speakers.py: whole conversations, round-robin over speaker x loan type, conversations no training
speaker recorded first. **1,051 clips, 1.05 h, 149 conversations: spk04 (M) 1.00 h, spk03 (F) 0.04 h**; A 0.60 h / C 0.45 h;
all loan types. Not the planned ~2 h balanced set: spk03 has almost no verifiable clips. Scripted reads, and kept by
sv1_A's verification, so it favours sv1_A-like models. Locked with speakers [spk03, spk04]; the guard also refuses
any training clip sharing their audio hashes or these 149 conversations.

### sv1_D data (scripts/build_sv1_D_data.py) and run
| source | hours |
|---|---|
| Q4 verified (spk02 0.45, spk05 0.51; after 8 s cap, max 3 copies per sentence, test conversations removed) | 0.96 |
| existing script labels (auto_v2) | 0.43 |
| IndicVoices Kannada (25 %) | 0.48 |
| empty-label clips (synthetic hold music, noise, hum, line tones, clicks; 2.5 %) | 0.05 |
| **total** | **1.92** |
30% of the Kanglish clips replaced by a noisy copy (pink or IndicVoices babble, 5-15 dB). Q4 digits -> the draft's
spoken number words (97 labels; 29 dropped, number not in the draft). The 3-copies cap halves the Q4 data: the speakers
read the same script lines. Recipe as sv1_A (top 2 encoder layers + decoder + joint, LR 5e-5, effective batch 32,
8 s cap, 88 % GPU limit), max 25 epochs, checkpoint chosen on the MEAN WER of the scripted dev and dev_natural_kn.
Leakage guard passed (5 locks, benchmark and held-out speaker hashes). Chain: scripts/run_sv1_D_chain.py (dry run ->
smoke -> train -> gate sv1_A and sv1_D on gate v2 -> untouched re-score -> pipeline gap -> report -> morning summary).
Results: experiments/morning_summary_2026-11-10.md.

### sv1_D results (gate v2, 2026-11-10; chain exit 0, 18 epochs, 63.5 min)
sv1_D beats sv1_A on every paired check: test_new_speakers MER 15.2% -> 8.5%, CER 6.3% -> 4.0%, amount 77% -> 93%;
dev_natural_kn Kannada word accuracy 37% -> 54%; hallucination 17% -> 0% (hold music 45% -> 0%). Both FAIL the gate:
latency p90 100.4 ms (sv1_A 59; likely the CUDA-graph decoder switched off at training and saved in the .nemo,
unverified), Kathbath / FLEURS 2-4 WER worse than the untouched pipeline (raw model gap, pipeline_gap.py), amount
88% on test_v2_meta (target 98%). Gate bug fixed 2026-11-11: cer_natural picked the empty real_speech lock ("–" FAIL);
now the first natural set with a value (test_new_speakers: sv1_D 4.0%, sv1_A 6.3%, target 10%). Map: docs/arch.md.

## Low latency; sv1_D promoted (2026-11-11)

No training. **Cause of sv1_D's slowness:** sv1_D.nemo saved `greedy.use_cuda_graph_decoder: False` (training
workaround: batched validation decoding crashed). sv1_A saves no value, so NeMo's CUDA-graph TDT decoder was on.
Now forced on at load (`SraVaani1Nemo.set_boosting`, used by service, gate and voice tool); weights not re-saved;
training still turns it off. 0 of 1,051 test_new_speakers transcripts change.

| Model time per utterance, test_new_speakers (1,051), fp32 | warm p50 | warm p90 | cold p90 |
|---|---|---|---|
| sv1_D graph on / off | 43.5 / 75.0 | **52.3** / 101.1 | 52.3 / 103.7 |
| sv1_A graph on / off | 46.4 / 73.8 | 67.1 / 100.1 | 54.9 / 103.1 |

- fp16: cold p90 497 ms (new lengths), rejected. bf16: CER 5.64 / MER 8.40 vs fp32 5.71 / 8.46, ~5 ms faster:
  bench-only (`latency_bench.py --dtype bfloat16`); the service stays fp32.
- Warm-up 1 / 2 / 4 / 8 s at start (service, gate, voice tool).
- Gate v2 re-run with the fix (experiments/gate_report_2026-11-11.md): latency p90 sv1_D 56.6 / sv1_A 57.3 ms (PASS,
  was 100.4). sv1_D FAILs 5 checks, sv1_A 7; sv1_D wins every paired check.
- **sv1_D promoted by owner decision without a gate PASS**: configs/service.yaml `model: sv1_D`, eval_gate.yaml
  `main_model: sv1_D`, voice tool default = service model + sv1_A side by side. sv1_A stays loadable (fallback).
- Service: `min_silence` 0.5 -> **0.4 s** (bad cuts 1.9% test_new_speakers / 1.3% dev, endpointer_sweep.py; -100 ms),
  `partial_interval` **0.3 s** (13% GPU per stream, finals not slowed), **turn joining** (`join_window` 1.0 s:
  speech starting within 1 s of the previous final also yields `{"type": "final", "joined": true}` with both texts;
  originals kept). Joining fixed 20/20 and 2/2 bad cuts, 0 ms extra delay (join_sweep.py); it also joins separate
  turns with a pause of <= 1.4 s. Off in the gate and in whole-file /v1/transcribe (would duplicate text).
- Budget "user stops talking -> final text" (stream_budget.py, real time, warm, 500 ms setting): ~555 / 570 ms
  p50 / p90 for both models, of which 500 ms is the endpointer wait; model ~50 ms; prep, VAD, clean-up, slots ~1 ms each.

**Known issues (open gate failures, main model sv1_D):**
1. `slot_amount` 0.88 on test_v2_meta (target 0.98); sv1_A 0.85. Next task.
2. Kathbath known/unknown and FLEURS: pipeline 2-4 WER worse than the untouched pipeline (16k and 8k; Kathbath unknown
   8k passes for sv1_D). Mostly the raw model (pipeline_gap.py).
3. Vaani (info only): worse than untouched, more so for sv1_D on Vaani English (18.8 vs 15.3 at 16k).

## Recording plan (for the real test set)

Written: [RECORDING_SHEET.md](../RECORDING_SHEET.md). Covers consent wording, phone-call recording, file naming (`R<speaker>_<side>_<line>.wav`),
20 agent lines, 49 customer read lines covering every required domain term, role-play prompt cards, a private speaker sheet, and batch-1 targets
(15 customers, 3 agents, ~90 min; test-only speakers assigned before recording).
While writing it I caught two of my own rule breaks (`ಅಪ್ಲೈ` → `apply`, `company ಅಲ್ಲಿ` → `companyಅಲ್ಲಿ`) and fixed them. **Needs a native-speaker check** like STYLE_GUIDE §12.

---

## Phase 2: Style guide

**Status: v1.0 APPROVED. Pending native-speaker review of §5 examples and §12 Kannada spellings.**

### 2026-11-02
Written: [STYLE_GUIDE.md](../STYLE_GUIDE.md) v0.1. It covers the script rules, the verbatim vs normalised fields, colloquial Kannada, English spelling and acronyms,
English-stem + Kannada-suffix words, names and places, numbers, a closed filler and tag set, punctuation and encoding, the scoring normalisation, and flag rules.
Seven open decisions (Q1–Q7) are listed in §11, each with a recommendation.
Corrections to the brief, raised as questions rather than applied:
- The brief's example "eradu laksha" is romanised Kannada. Under rule 1 the verbatim is `ಎರಡು ಲಕ್ಷ`.
- The brief writes *sir* as `ಸರ್` in one example and `sir` in the other (Q7).

### VERIFY
```powershell
Select-String -Path docs\STYLE_GUIDE.md -Pattern '^## ' | ForEach-Object Line
# expect 11 numbered sections (1. Core principle … 11. Open decisions) plus "Quick reference card"
```
Done: v1.0 approved. All 10 decisions resolved. Pending native-speaker review of §5 and §12.

### 2026-11-02: v0.2 from the loan questionnaires
Input: `docs/LOAN_QUESTIONNAIRES.md` (moved from repo root to `docs/` at owner's request).
- New `configs/domain_terms.yaml`: 28 domain terms with canonical spelling, variants, lang, normalised form and minimum test count. The single source for the style guide, test coverage, the normaliser and hotwords.
  The first draft had two variants with Cyrillic look-alike letters (`lakshа`, `kotі`), typed by mistake. They're removed, and a scan now confirms only ASCII + Kannada characters (+ `× — → §`).
- STYLE_GUIDE §12: 20 agent lines written in Kannada script, 9 customer-answer examples (verbatim vs normalised), a fixed-spelling table, and common mishearings.
  **The Kannada spellings were written by me from romanised notes and need a native-speaker check.**
- New questions: Q8 brand (`Runamarga` vs `ಋಣಮಾರ್ಗ`; the questionnaire's `ರುಣಮಾರ್ಗ` isn't the standard spelling), Q9 `ಖಾತಾ` vs `khata`, Q10 `eleven A` vs `11A` in verbatim.
- New [plans/test_set_coverage.md](plans/test_set_coverage.md): Phase 4 coverage minimums and handling for speakers, agents and repeated script lines.
- New [plans/normaliser_rules.md](plans/normaliser_rules.md): Phase 8 rules R1–R8 from the questionnaire amounts and terms.
- Open: the questionnaire mentions "5 verified examples" (Kannada script). Not found in the repo. Needed as golden-clip candidates.

VERIFY:
```powershell
Select-String -Path docs\STYLE_GUIDE.md -Pattern '^## ' -Encoding utf8 | ForEach-Object Line
# expect sections 1–12 + "Quick reference card"
Select-String -Path configs\domain_terms.yaml -Pattern '^required_test_coverage' -Encoding utf8 | ForEach-Object Line
# expect: required_test_coverage: [khata, form_11a, form_11b, emi, cibil, laksha, koti, gst, bbmp, fssai, udyam]
```

### 2026-11-02: Q8–Q10 approved, golden clips received

**Q8:** `Runamarga` in Latin everywhere. ✅ Applied to §11 and §12.3.
**Q9:** `ಖಾತಾ` (Kannada script). ✅ Already in the guide, confirmed.
**Q10:** Write as spoken (`eleven A` or `ಹನ್ನೊಂದು A`), normaliser makes `11A`. ✅ Already in domain_terms.yaml.
**Scoring:** scripted agent lines and free customer answers scored separately; headline on customer answers. ✅ Noted in test_set_coverage.md.
**LOAN_QUESTIONNAIRES.md:** moved from repo root to `docs/`. All 7 references updated.

**Golden clips (5):** received with approved transcripts. Stored in `tests/golden/golden.jsonl`.
Audio files not yet present (will be in `data/raw/` once copied).
Three clips break the new style rules. Proposed rewrites below (NOT applied yet, waiting for approval):

| Clip | Original | Proposed rewrite | Rules applied |
|---|---|---|---|
| g01 `1 T 4 A.wav` | [golden transcript, not kept in the repo] | [golden transcript, not kept in the repo] | §7: digits → words (`42` → `forty two`). Q4 pending: lowercase shown. |
| g02 `1 T1 A.wav` | [golden transcript, not kept in the repo] | [golden transcript, not kept in the repo] | Q8: `ರೂಣಾ ಮಾರ್ಗ` → `Runamarga` (brand in Latin). §1: `ಕಾಲ್` → `call` (English word in English letters). Note: `ರೂಣಾ ಮಾರ್ಗದಿಂದ` (with -inda suffix) → `Runamarga ಕಡೆಯಿಂದ` because the suffix was on the Kannada form; with the brand in Latin, the postposition needs a separate Kannada word. **CHECK with native speaker:** is `Runamargaದಿಂದ` (joined suffix) or `Runamarga ಕಡೆಯಿಂದ` (separate postposition) more natural? |
| g04 `1 T2 A.wav` | [golden transcript, not kept in the repo] | [golden transcript, not kept in the repo] | Q7: `ಸರ್` → `sir`. §4: lowercase English (`Loan` → `loan`, `Information` → `information`). |
| g05 `1 T2 C.wav` | [golden transcript, not kept in the repo] | [golden transcript, not kept in the repo] | Q7: `ಸರ್` → `sir`. Q4 pending: lowercase shown. |
| g03 `1 T1 C.wav` | [golden transcript, not kept in the repo] | [golden transcript, not kept in the repo] | Only Q4 (lowercase). Already clean otherwise. |

**Key question on g02:** the original says `ರೂಣಾ ಮಾರ್ಗದಿಂದ` where `-ದಿಂದ` is a Kannada case suffix meaning "from". With the brand rewritten to Latin `Runamarga`, we need to decide how to handle the suffix:
- Option A: `Runamargaದಿಂದ` (joined, like `loanಗೆ` in §5)
- Option B: `Runamarga ಕಡೆಯಿಂದ` (separate postposition meaning "from the side of")
- Option C: depends on what the speaker actually says — listen to the audio

This depends on Q1 (joined vs split) and on what was spoken. I've written option B for now because the suffix `-ದಿಂದ` attached to a Latin brand name is unusual even for Kanglish.

**Also for g01:** `42 lakhs` has digits in `text`. Under §7, the verbatim must be words. But did the speaker say "forty two" in English or "ನಲವತ್ತೆರಡು" in Kannada? **I can't tell without hearing the audio.** I've written `forty two` as a placeholder and flagged it. The correct form depends on what language the number was spoken in.

Still waiting: native-speaker check on §5 and §12, audio files in `data/raw/`, g01 audio check.

### 2026-11-02: Q1, Q4, Q7 approved; golden rewrites applied

**Q1:** Joined (`loanಗೆ`). ✅ Applied. Extended rule: applies to all English words including brands (`Runamargaದಿಂದ`, `WhatsAppಗೆ`). New examples added to §5. Key principle added: "verbatim means we never change the spoken words, only the script."
**Q4:** All lowercase, except acronyms and `Runamarga`. ✅ Applied to §4.3, §1 examples, and golden clips.
**Q7:** `sir`/`madam` always in Latin. ✅ Applied (was already marked, now applied to golden clips).

**Golden clip rewrites applied (g02–g05):**

| Clip | `text` (approved) | Changes from original |
|---|---|---|
| g02 | [golden transcript, not kept in the repo] | brand Latin + joined suffix, `call` not `ಕಾಲ್`, lowercase |
| g03 | [golden transcript, not kept in the repo] | lowercase only |
| g04 | [golden transcript, not kept in the repo] | `sir` Latin, lowercase English |
| g05 | [golden transcript, not kept in the repo] | `sir` Latin, lowercase |
| g01 | **PENDING** | Need audio to decide English vs Kannada for "42" |

Originals preserved in `text_original` field of `golden.jsonl`.

**Decisions approved so far: Q1, Q4, Q7, Q8, Q9, Q10 (6 of 10). Still open: Q2, Q3, Q5, Q6.**

### 2026-11-02: Q2, Q3, Q5, Q6 approved; style guide v1.0

**Q2:** Fillers in Latin, fixed list only (`hmm`, `haan`, `aa`, `um`, `uh`, `ah`). ✅ Applied.
**Q3:** Headline WER = without fillers. Report both. ✅ Applied to §9 scoring normalisation.
**Q5:** Hindi words in Latin as spoken, tagged `lang: hi`, clip flagged. ✅ Applied to §10.
**Q6:** Phone/account/card numbers unmasked in `text` (model needs digits). Stored only in `data/` (never git). **Always masked in logs, reports, PROGRESS.md and console output.** Test set: prefer staff recordings with made-up numbers. ✅ Applied to §10.

**Error fixed:** `accountಇಗೆ` → `accountಗೆ` in §5 examples. The suffix is `-ಗೆ` not `-ಇಗೆ` (confirmed from questionnaire line "Account ge barutte"). Reviewed all other §5 examples — no further errors found.

**All 10 decisions resolved. Style guide marked v1.0.**
Remaining: native-speaker review of §5 joined-suffix examples and §12 Kannada spellings, g01 audio check.

**Phase 2 STOP: style guide approved.** Next phases blocked on WSL2 + Docker + audio in `data/raw/`.

---

## Errors and fixes

| Date | Phase | Error | Cause | Fix | Result |
|---|---|---|---|---|---|
| 2026-11-05 | 7 | sv1_A ~700 ms per utterance on new lengths in fp16 (tool showed 51 ms on repeats) | NeMo encoder in fp16: cuDNN set-up per input shape | sv1_A runs in fp32 in the tool | **Fixed**: 47-171 ms on first-time lengths |
| 2026-11-05 | 7 | sv1_A confidence "–" in the tool | NeMo computes word confidence only with `return_hypotheses=True` + frame confidence | Both set | **Fixed**: confidence 0.93 on the 33 s clip |
| 2026-11-04 | 7 | Rebuilt SraVaani-1.0 differed from the export (5/60 transcripts, encoder up to 10%) | NeMo >= 2.4 masks padded frames inside the subsampling convs; the exporting NeMo did not | `UnmaskedConvSequential` (inference and training) | **Fixed**: 60/60 identical in fp32 |
| 2026-11-04 | 7 | sv1_A trained, then crashed before saving | torch 2.9 `weights_only` default refused the run's own Lightning checkpoint | `weights_only=False` for our own checkpoint; `finish_finetune.py` saved the best epoch | Fixed, no retraining |
| 2026-11-04 | 7 | Voice tool "prep 7691 ms" on a 33 s clip | PyAV's first import (ffmpeg DLLs) inside the request | Warm-up at start-up; decode shown apart; timing test | **Fixed**: prep 24 ms on the same clip |
| 2026-11-04 | 7 | "Isolated words only" back-translit guard removed most correct conversions (En-Latin 0.66-0.92 -> 0.09-0.13) | Scripted Kanglish has English in runs | Reverted; strong-match rule tuned on train, confirmed on dev | Replaced |
| 2026-11-04 | 7 | Old back-translit turned a customer's name into a slur | Weak phonetic match to a rare English word | Strong-match rule; never-output list; test | **Fixed** |
| 2026-11-04 | 6 | Back-transliteration turned ಬೇಡಿ ("don't") into "beady" (+6 other want/don't-want forms) | Kannada guard built only from the script, which never says don't want | Stem guard ಬೇಕ / ಬೇಡ in `configs/kannada_lexicon.yaml`; regression tests | **Fixed**: 30/30 forms untouched; all models re-scored |
| 2026-11-04 | 6 | IndicConformer training refused: numba CUDA unavailable in .venv-indic | `numba-cuda` package missing there | Installed `numba-cuda[cu12]==0.30.4` (approved; 11 added, none changed); first try failed: C: full, uv cache moved to D: | Fixed |
| 2026-11-04 | 6 | NeMo `UnicodeDecodeError` reading the Kannada manifests | NeMo opens manifests without an encoding (cp1252 on Windows) | `finetune_nemo.py` re-runs itself in Python UTF-8 mode | Fixed |
| 2026-11-04 | 6 | `finetune_nemo.py` would have saved the LAST epoch, frozen encoder BatchNorm would drift, multi-softmax batches lacked language ids | Found reading the script before the first real run | Reload best checkpoint; frozen parts held in eval mode; `return_language_id` | Fixed before training |
| 2026-11-04 | 6 | `eval_model.py --checkpoint` loaded the FIRST .nemo in the folder | `IndicConformer(model_dir=parent)` globbed the folder | Pass the exact file | Fixed before evaluating A1/A2/B |
| 2026-11-04 | 6 | Label report and tokenizer examples were written to `experiments/` (public repo) | Not separated | Text to git-ignored `data/work/`, numbers only in `experiments/` | Fixed before any commit |
| 2026-11-04 | 6 | `eval_golden.py` crashed | g01 has no approved reference yet | Score approved references only; g01 listed as skipped | Fixed |
| 2026-11-02 | — | `npm` not recognized | Node.js not installed | Started `winget install OpenJS.NodeJS.LTS` for the Claude Code CLI request. **Not needed by this project.** | **Stopped** at your request. `node.exe` confirmed absent. Won't reinstall without approval. |
| 2026-11-02 | 1 | Dry run `ResolutionImpossible` (antlr4-python3-runtime) | Package is source-only, and the dry run used `--only-binary=:all:` | Built that pure-Python package into a wheel locally and added `--find-links` | PASS: stack resolves |
| 2026-11-02 | 1 | WSL not installed, `docker` not recognized | Not installed on host | User installs WSL2 and Docker Desktop (needs admin and a reboot) | Pending |
| 2026-11-03 | 3b | 325 `.m4a` → `LibsndfileError` | libsndfile 1.2.2 has no AAC decoder; no ffmpeg/PyAV on the machine | Added PyAV 18.1.0 (approved); torch/numpy unchanged (freeze diff shows only `av`) | **Fixed**: 325/325 m4a decode |
| 2026-11-03 | 3b | `test_source_audio_exists` fails (307 missing) | Original clips moved into `data/raw/Q1/` | Rebuilt manifest from `data/raw/**` | **Fixed**: 51 passed |
| 2026-11-03 | 3b | PDF filename in `data/work/audit_batch2/files.csv` | My audit listed every file, including non-audio | Audit never records non-audio names; re-run overwrote the CSV | **Fixed**: name not found in data/work, logs or git |
| 2026-11-03 | 5 | Label Studio tried to send an error report to `o227124.ingest.sentry.io` | `settings/label_studio.py` hard-codes Sentry DSNs (I'd only read `base.py`, where the default is `None`) | Set `SENTRY_DSN` and `FRONTEND_SENTRY_DSN` to empty in the launcher | **Fixed**: all 4 attempts were blocked at DNS by the guard (nothing sent); re-test with the same probe: 0 attempts |
| 2026-11-02 | 2 | `accountಇಗೆ` wrong suffix in §5 | Incorrect Kannada suffix: `-ಇಗೆ` instead of `-ಗೆ` | Changed to `accountಗೆ`, confirmed from questionnaire ("Account ge") | Fixed. Reviewed all §5 examples, no others wrong. |
