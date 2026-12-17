# STT v1: Kanglish telephone speech-to-text (frozen 2026-11-13)

**STT v1 = `sv1_D` + the adaptive loudness gate at 10 dB + Silero end-of-speech confirmation with the 0.7 s long-pause rule + 5 s resume + AEC through the reference channel (ready, off) + the `lang` field per turn, behind the call gateway** (front end updated 2026-11-17/18, gateway 2026-11-19; release tag `stt-v1.0` on `sv1a-finetune`). Summary: [Release summary](#release-summary-stt-v10-2026-11-19). sv1_D is a fine-tune of SraVaani-1.0 (NeMo TDT). This is an owner decision after real-voice tests in the voice tool; it does **not** pass the evaluation gate (see [Gate](#gate)). `sv1_E2` is kept as an **alternative, not promoted**. `sv1_E3` and `sv1_F` (2026-11-17, background-voice data) are not released. Training experiments are stopped until real-call data exists (see `docs/REAL_CALL_TEST.md`). Why the retrains failed, and the rules for the next one: `docs/STT_LESSONS.md`.

## Release summary (stt-v1.0, 2026-11-19)

| Part | State |
|---|---|
| Model | sv1_D (fp32, CUDA-graph TDT decoder); fallback sv1_E2 |
| Turn end | start by energy; end confirmed by Silero VAD (p 0.35) + 0.7 s long-pause rule; candidate at 100 ms pause, final at 450 ms; max 8 s |
| Gate | adaptive loudness gate 10 dB (median of the caller's last 5 accepted turns, +6 dB margin until 3 are known) |
| Resume | session kept 5 s after a dropped connection (`&resume=<token>`) |
| Echo | AEC3 through `ref=1` stereo (caller + agent playback); the gateway always sends the reference; `echo: aec` to switch on once a real TTS plays |
| Language | `lang` (`kn` / `en` / `kn-en` / `other`), `lang_confidence`, `lang_shares` on candidate, end-of-turn and final ([STT_API.md](STT_API.md)) |
| Gateway | telephony WebSocket (Twilio / Exotel / Plivo, G.711 8 kHz), Asterisk AudioSocket and RTP, jitter buffer, barge-in, brain via the Dialog API, mock TTS ([GATEWAY.md](GATEWAY.md)) |
| Licences | [MODELS_AND_LICENCES.md](MODELS_AND_LICENCES.md) |

**Bench numbers** (bench run 28, sv1_D): clean WER 9.63%, noisy WER 35.96%, background speech 54.4%, STT p90 129 ms
from end of speech on one real-time stream; model latency p90 56 ms (2 streams).

**Fake calls through the gateway** (2026-11-19, 10 calls per transport, 30 ms jitter, 2% loss on WS / RTP;
ms after the caller stops, p50 / p90):

| Transport | STT candidate | STT final = brain reply | First mock-TTS audio |
|---|---|---|---|
| WebSocket μ-law | 339 / 425 | 897 / 1067 | 922 / 1101 |
| Asterisk RTP μ-law | 341 / 389 | 787 / 910 | 816 / 937 |
| Asterisk AudioSocket | 337 / 387 | 705 / 927 | 735 / 957 |

Real TTS time to first audio comes on top. Gateway limits: no authentication / TLS (local or trusted LAN only),
mock TTS, provider-side hang-up not wired, 8 kHz only.

## Models

| | Model file (git-ignored) | sha256 | Training data |
|---|---|---|---|
| **v1 (main)** | `models/finetuned/sv1_D.nemo` | `4813b92da6860809f51f7a4606ee37b1f983ed7c1cb92fd8efcdb26cfae5203d` | auto_v3, 1.9 h: Q4 verified 0.96, script + draft 0.24, matched transcripts 0.20, IndicVoices Kannada 0.47, empty clips 0.05 |
| alternative | `models/finetuned/sv1_E2.nemo` | `18bfce4df1c42384de8cb4c58f5f0868c9f96575c35308f3006a88d315e8eee2` | auto_v6, 8.2 h: + Q4 unlocked 2.29, pseudo 2.0, IndicVoices 1.92 |
| not released | `models/finetuned/sv1_E3.nemo` | `e480ff136dea9c89a2efa9e7a117a3097fa8b872947593c3002806f7a1584adc` | auto_v7 (30% speed copies), LR 2e-5 |
| base (untouched) | `models/sravaani1_nemo/sravaani1_fp32.nemo` | `d271e858cc3f1033d3495d64d9092c41e735a1f595acd85916985714c98cfa3d` | – |

- **sv1_D recipe** (`configs/finetune/sv1_D.yaml`): top 2 encoder layers + decoder + joint, LR 5e-5, fp16-mixed training, 8 s cap. Best checkpoint at 832 steps. The leakage guard passed.
- **Switching to the alternative:** set `model: sv1_E2` in `configs/service.yaml` (listed there as `fallback_model`) and `main_model: sv1_E2` in `configs/eval_gate.yaml`.

## Settings

| Setting | Value | Why |
|---|---|---|
| `model` / `fallback_model` (`configs/service.yaml`) | `sv1_D` / `sv1_E2` | owner decision 2026-11-13 |
| `dtype` | float32 | fp16 costs about 650 ms on every new input length |
| CUDA-graph TDT decoder | on (forced at load) | model latency p90 about 55 ms |
| `postprocess` | true | place names → **amount-unit safety net** → **back-transliteration (auto lexicon)** |
| Amount-unit safety net | on | right after a number only: crows / cross / cores → crores, lack / luck / lac → lakh (+ plurals). Not extended: new mistakes become regression tests |
| `boost` | **false** | loan-word boosting adds false loan words and doubles latency (`experiments/loan_fixes_2026-11-13.md`) |
| Back-translit `protection` (`configs/backtranslit.yaml`) | **auto** | data-driven Kannada lexicon; see below |
| endpointer `min_silence` / `max_utterance` | 0.4 s / 8 s | streaming finals |
| endpointer `end_vad` / `long_pause_s` | silero / 0.7 s (2026-11-18) | end of speech on phone / loudspeaker audio: Silero confirms the end (start stays energy), long pauses end the turn; live max-length turns 18 -> 2 (docs/NOISE_FRONTEND.md) |
| `partial_interval` / `join_window` | 0.3 s / 1.0 s | partial results; joined finals for split turns |

## Front end

These are the final settings, in `configs/service.yaml` under `frontend:`. Evidence is in `docs/NOISE_FRONTEND.md` (gate on 8 kHz bench runs, 1,324 clean clips), and the client contract is in `docs/STT_API.md`.

| Setting | Value | State | Why |
|---|---|---|---|
| `loudness_gate_db` + `loudness_gate_mode` | **10**, **adaptive** | **on** (owner, 2026-11-17) | The caller's level is the median of their last 5 accepted turns, with a 6 dB wider margin until 3 are known. A turn more than 10 dB below that level is dropped as background, and the client shows it greyed, with the reason. The earlier first-turn gate dropped 4 of the owner's 5 live sentences after a loud first turn; the adaptive gate kept all 5. Bench: 0.07% of clean caller turns dropped (limit 0.3%), text on background-speech-only clips 73% → 38%, fake turns 3.93 → 2.33 per minute, clean WER 9.57% (off: 9.57%). `gate_keep_conf` stays 0 (off). See `docs/NOISE_FRONTEND.md`. |
| `resume_s` | **5** | **on** | The session and the turn in progress are kept for 5 s after a dropped connection. The client reconnects with `&resume=<token>`. Bench: 0 of 30 reconnects lost a sentence. |
| `echo` | `none` | **AEC ready, off until the orchestrator sends the playback** | The orchestrator opens the socket with `ref=1` and sends stereo frames (caller mic, agent playback), then switches to `echo: aec`. WebRTC AEC3 runs at 8 kHz inside the session, ~0.2 ms CPU per 20 ms, no added delay. Bench (live service path): barge-in WER 55.7 / 45.9% → 31.3 / 31.9% (direct / delayed echo). If the playback samples are not available, the fallback is `echo: gate` with the `agent_speaking` flag, which is weaker (52.9 / 43.5%). |
| Voice lock | off | not used | It does less than the gate (33% background text) and costs TV WER (+1.3 pt) and STT p90 (+6 ms). |
| Denoisers (RNNoise, DeepFilterNet3, DTLN, WebRTC NS), VAD swaps | off | not used | None improved noisy WER without hurting clean WER (`docs/NOISE_FRONTEND.md`). |

With these settings (bench run 28, sv1_D): clean WER 9.63%, noisy WER 35.96%, background-speech WER (TV / chatter / cafe) 54.4%, STT p90 129 ms on one real-time stream.

**Voice tool** (`scripts/run/mytest_server.py`, http://127.0.0.1:8090): it loads the main model and the alternative side by side. It has a "Boost loan words" checkbox (off by default), an input-level meter, recording playback and a silence warning.

## Back-transliteration change (2026-11-13)

No hand-written word lists are used any more (`experiments/bt_lexicon_2026-11-13.md`):
- **Auto Kannada lexicon** (`scripts/data/build_kannada_lexicon.py`; regenerate when data changes). It is built from IndicVoices train, our training labels and the role-play scripts, minus every dev and test reference. For each word it counts Kannada uses and English uses, where English comes from IndicVoices' own English tags. A word is never converted when it has ≥ 2 Kannada uses and is tagged English in < 50% of its uses. A clipped form (final ್) uses its full form only when it has no evidence of its own.
- **Suffix-aware:** stem + Kannada case suffix converts when the stem is mostly English and the whole word is rare as Kannada (ಲೋನ್ಗೆ → loanಗೆ; ಬಾಡಿಗೆ "rent" stays).
- **Product vocabulary** (`configs/product_vocab.yaml`), generated by `scripts/data/build_product_vocab.py` from the coverage spec: English number words one–ninety-nine, hundred, thousand; lakh / lakhs / crore / crores; and the English terms of LOAN_QUESTIONNAIRES. These words are always matchable, strong, win ties (ಲಾಕ್ಸ್ → lakhs) and use the labels' casing (WhatsApp, CIBIL).
- **Effect** (same raw outputs, old vs new):
  - **Natural Kannada (dev_natural_kn):** real wrong conversions 18 → 10 (sv1_D) and 18 → 9 (sv1_E2).
  - **Test sets:** English in Latin and Kannada kept unchanged (±0.1 pt).
  - **sv1_D on test:** real wrong conversions 4 → 2.
- **Rule from now on:** no rule is written for a single observed mistake. Each mistake becomes a regression test and is fixed through data.

## Gate

Gate v2: 8 kHz telephone copies, whole pipeline, fp32, boosting off (`experiments/gate_report_2026-11-13.md`). These runs used the back-translit before the auto lexicon, which leaves the test sets unchanged (see above).

| | **sv1_D (v1)** | sv1_E2 (alternative) | sv1_E3 |
|---|---|---|---|
| Gate verdict | **FAIL** | FAIL | FAIL |
| Failed checks | amount target; Kathbath ×3, FLEURS ×2 | amount target; English in Latin vs sv1_D (about −0.7 pt) | amount target; 5 paired checks on new speakers; regression |
| Amounts: test_v2_meta (target 98%) / new speakers | 88.5% / 93.2% | 92.3% / 96.0% | 92.3% / 97.3% |
| Want / don't want (new speakers / meta / script) | 99.5 / 100 / 100% | 99.5 / 100 / 100% | 99.5 / 100 / 100% |
| test_new_speakers MER / CER | 8.5% / 4.0% | 8.2% / 4.1% | 9.6% / 4.6% |
| test_new_speakers English in Latin | **97.0%** | 96.3% | 95.7% |
| test_v2_meta / test_v2_script MER | 13.8% / 12.5% | 9.2% / 8.2% | 10.2% / 9.2% |
| Places: new speakers / meta / script | 93.0 / 95.5 / 100% | 95.8 / 95.5 / 100% | 91.5 / 86.4 / 92.3% |
| Natural Kannada (dev_natural_kn) word accuracy / MER | 54.4% / 49.3% | 58.6% / 44.8% | 58.5% / 44.9% |
| Kathbath known 16k / 8k (untouched 27.07 / 27.04) | 29.43 / 29.83 ✗ | 27.52 / 27.83 ✓ | 26.37 / 26.60 ✓ |
| Kathbath unknown 16k / 8k (untouched 25.88 / 26.62) | 28.14 ✗ / 28.47 ✓ | 25.94 / 26.52 ✓ | 24.97 / 25.55 ✓ |
| FLEURS 16k / 8k (untouched 26.38 / 27.69) | 30.40 / 31.36 ✗ | 28.11 / 28.78 ✓ | 26.93 / 28.05 ✓ |
| Vaani English, model only, 150 clips (info) | **15.8%** | 24.1% | 21.0% |
| Hallucination (silence / noise / hold music) | 0% | 0% | 0% |
| Latency p90, 2 streams warm | 56.1 ms | 56.9 ms | 56.2 ms |

## Regression list (`tests/regression/real_mistakes.yaml`)

Real audio through the gate pipeline with the current settings. rm004 was checked on the gate's saved raw output for that clip.

| Case | What | **sv1_D** | sv1_E2 |
|---|---|---|---|
| rm001 | "ಎರಡು ಕೋಟಿ two crores" | **pass** (model "two cross" → safety net) | FAIL (model "two clos") |
| rm002 | "turnover around ಒಂದು crore" | FAIL | FAIL |
| rm003 | ನಂಗೆ / ನಂದು stay Kannada | FAIL (model spells ನನ್ದು; nothing converted) | pass |
| rm004 | ಹೇಳಿದ್ದೀರಿ must not become "delivery" | **pass** | FAIL (back-translit) |

None of these gets its own rule. rm001 and rm002 need English crore / turnover speech in the training data; rm003 needs more natural-speech data; rm004 is tracked.

## Known limits

1. **English "crore" and "turnover" have never been seen.** No training label contains "crore" (crore amounts are written ಕೋಟಿ, and the role-play scripts have no crore line), and "turnover" is rare. The safety net only covers crows / cross / cores after a number. The fix is the crore and turnover lines from `docs/AMOUNT_RECORDING_SHEET.md` and real calls.
2. **Pure English is weaker in the E models and sv1_F** (Vaani English: sv1_E2 24.1%, sv1_E3 21.0%, sv1_F 21.5%, against sv1_D 15.8%). Longer fine-tuning forgets general English (`docs/STT_LESSONS.md`). sv1_D is the best of these.
3. **Casual (natural) Kannada is weak:** sv1_D reaches 54.4% Kannada word accuracy and 49.3% MER on dev_natural_kn (the E models about 58.6%).
4. **Amount target not met:** test_v2_meta amounts are 88.5% for sv1_D against the 98% target, which is meant for after confirmation in the call flow.
5. **Public Kannada benchmarks:** sv1_D is 2–4 points behind the untouched model on Kathbath and FLEURS (the E models are not).
6. **Real calls are untested:** every test set so far is role-play recordings. Next step: `docs/REAL_CALL_TEST.md`.
7. **Speech in the background is the weakest condition:** 54.4% WER with TV / chatter / cafe behind the caller, against 24.9% for non-speech noise. The gate only stops background-only turns. sv1_F's synthetic background data gained only 2 pt and failed English and clean WER, so the fix is real noisy calls.
8. **Turn end costs most of the reply time:** in fake calls the final arrives 0.7–0.9 s (p50) after the caller stops; the candidate (about 0.34 s) is already used for a speculative brain reply.
9. **Leakage guard list is empty until E: is connected** (`data/work/locks/heldout_speaker_hashes.txt`, data loss 2026-11-19): the leakage-guard test stays red and no retraining is possible until it is rebuilt.

## Notes kept for later

- **Forgetting curves** (Vaani English, model only):

  | Run | Epoch 0 | Epoch 1 | Epoch 2 | Epoch 3 | Epoch 4 | Epoch 5 |
  |---|---|---|---|---|---|---|
  | sv1_E2 | 14.0% | 27.9% | 24.0% | 24.1% | – | – |
  | sv1_E3 | **10.7%** | **12.4%** | 15.5% | 18.0% | 20.6% | 21.0% |

  sv1_E3's epoch 0 and 1 checkpoints are kept: `experiments/2026-11-13_sv1_E3/checkpoints/every_epoch/`, 13 GB on D:, not deleted. The sv1_E2 checkpoints (8.8 GB) are kept too.
- **Loan-word boosting:** available (`boost: true`, `boost_alpha: 1.0`) but off.

## Plan: v2

1. **Real-call test** with v1 (`docs/REAL_CALL_TEST.md`): consented calls only, auto-flagged turns reviewed, a locked real_calls test set held out.
2. **Fine-tune v2** on reviewed real-call turns plus the amount recordings (crore and turnover lines first), with the same leakage guard.
3. **English mix:** general English speech (source and licence approved first) against the forgetting seen in E / E2 / E3.
4. **English dev set for model selection** (not a benchmark), next to the scripted and natural-Kannada devs.
5. **Retrain rules:** follow `docs/STT_LESSONS.md`. Checkpoints are also selected on English (Vaani English ≤ 18%), Kannada voices are used only as background, English lines are added, and real-call data comes first.
6. **Gate:** v2 must pass gate v2 against v1, including the regression list and the real_calls test set, before promotion.
