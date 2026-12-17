# Loan conversations: boosting, amount-unit safety net, regression list (2026-11-13)

Model: sv1_D (main). Everything goes through the gate's pipeline: 8 kHz telephone copies, streaming endpointer, place names, back-translit. No training and no model change. Numbers: `experiments/2026-11-13_loan_boost/sv1_D.json` and `sv1_D_test_a1.json`.

## 1. Loan-word boosting (decode time)

**Support:** our NeMo 3.0.0 has a GPU phrase-boosting tree for greedy TDT decoding (`greedy.boosting_tree`). It was already wired into `SraVaani1Nemo.set_boosting` and tried on sv1_A on 2026-11-05, with no gain. There's no Triton on Windows, so it runs its PyTorch path.

**Phrases:** a new `loan_vocab` set in `configs/boost_phrases.yaml`, taken from the "Domain vocabulary" section of LOAN_QUESTIONNAIRES.md and your list. The set uses the labels' casing: EMI, GST, PAN, WhatsApp, Runamarga, Aadhaar. It's combined with the existing `numbers` and `loan_words` sets, 67 phrases in all. Places are not included. Nothing comes from test references; "two crores" was taken back out because it is the regression case.

**Finding:** "crore" and "crores" appear **0 times** in the sv1_D / sv1_E training labels, because crore amounts are written ಕೋಟಿ. That is why the models guess "crows" or "cross".

**Weight tuned on dev only** (dev_script 156 clips, dev_natural_kn 584 clips). The rule, fixed before running: no new false insertions, then the lowest mean dev MER, with ties going to the smaller weight.

| Weight | dev_script MER | dev_natural_kn MER | False loan words (both devs) | Model+pipeline ms p50 / p90 (dev_script) |
|---|---|---|---|---|
| **0 (chosen)** | **3.84%** | **49.28%** | 2 | 51 / 63 |
| 0.5 | 3.95% | 49.33% | 2 | 110 / 153 |
| 1.0 | 3.84% | 49.38% | 2 | 110 / 155 |
| 2.0 | 4.72% | 49.62% | 12 | 112 / 160 |
| 3.0 | 7.14% | 50.26% | 56 | 112 / 158 |

**Test, report only** (weight 1.0 is the largest with no new dev false insertions):

| sv1_D | Boosting off | Weight 1.0 |
|---|---|---|
| test_v2_meta MER | 13.76% | 13.83% |
| test_v2_meta amount slot | 88.5% (23/26) | 88.5% |
| test_v2_meta false loan words | 4 | 5 |
| test_new_speakers MER | 8.53% | 9.14% |
| test_new_speakers amount slot | 91.9% (68/74) | **94.6%** (70/74) |
| test_new_speakers English in Latin | 97.0% | 96.5% |
| test_new_speakers false loan words | 44 | **69** |
| Vaani English WER (150 clips, model only) | 15.8% | 17.2% |
| Vaani English false loan words | 0 | **10** |
| Latency p50 / p90 per clip | 52 / 66 ms | **117 / 172 ms** |

**Decision: boosting stays OFF.** It gains two amounts on new speakers but adds false loan words, raises MER and slows decoding about 2×. The boosting tree runs without the CUDA-graph decoder, so the gate's 100 ms p90 latency target would fail.
- **On/off switch:** `configs/service.yaml` now has `boost: false`, `boost_alpha: 1.0` (the weight used when on) and `boost_sets`.
- **Voice tool:** has a "Boost loan words" checkbox, off by default.
- **Gate:** `scripts/eval_gate.py --boost-alpha A` saves its results as `<model>_boost<A>`.

(The gate's 2026-11-11 run showed sv1_D amounts on new speakers at 93.2%. The 91.9% here comes from the amount extractor fixes committed on 2026-11-12; the model is the same.)

## 2. Amount-unit safety net (`src/kanglish_stt/unitfix.py`)

- **What it does:** a near-miss is changed only right after a number: digits, an English or Kannada number word, a clipped Kannada number (ಐದ್), or "half". crows / cross / cores → crores, crow → crore, lack / luck / lac → lakh, lacks / lucks / lacs → lakhs. A Kannada suffix and punctuation are kept.
- **Where it runs:** applied in the service post-processor (and so in the gate) and in the voice tool's fine-tuned cards. The gate applies it to the main model's cached texts as well, so paired checks stay fair.
- **Tests:** 34 unit tests in `tests/unit/test_unitfix.py`: every rule, every number form, and 14 cases that must **not** change ("the crows", "good luck sir", "cross check", "lack of documents", "a crow", "lakh crore" ...). All unit tests pass.
- **Before / after on test (sv1_D):** **0 clips changed** on test_v2_meta and test_new_speakers. Those sets don't contain this error, so their metrics are identical. It only fixes the real mistakes:

| Regression clip rm001 (gate pipeline, 8 kHz) | Model output | Final text |
|---|---|---|
| sv1_D, boosting off | two cross | **two crores** ✓ |
| sv1_D, weight 1.0 | two cross | **two crores** ✓ |
| sv1_D, weight 2.0 | two crore | two crore (✗ strict: "two crores") |
| sv1_E2, boosting off | two **clos** | two clos ✗ (not in the near-miss list) |
| sv1_E2, weight 1.0 | two cross | **two crores** ✓ |

In the voice tool (its own segmentation) both models wrote "two crows"; that is also covered now.

## 3. Regression list

- **The list:** `tests/regression/real_mistakes.yaml`. Case rm001 is your 2026-11-13 recording, "ಎರಡು ಕೋಟಿ two crores": must contain "two crores", must not contain "crows". It points to the clip in `data/my_tests/` (git-ignored, never trained on).
- **Code:** `src/kanglish_stt/regression.py` (load and check) and `scripts/run_regression.py <model> [--boost-alpha A]`.
- **In the gate:** "regression real_mistakes" is a **deciding** check. A case whose audio is missing is reported as pending, not as a pass.
- **Current results:** sv1_D passes 1/1 (through the safety net). sv1_E2 fails 1/1 with boosting off ("two clos").
- **Adding a mistake:** append a case to the yaml with the clip from `data/my_tests/`.

## 4. Unit words in the labels (count only, nothing changed)

**STYLE_GUIDE §7** already has the right rule: `lakh` / `crore` stay in Latin when spoken in English, and become ಲಕ್ಷ / ಕೋಟಿ only when spoken *laksha* / *koti*. Example: `ondu crore` → `ಒಂದು crore`.

`scripts/count_unit_labels.py` checked every auto_v6 training clip (one per id) against what the models heard on that clip. It used transcripts already saved, with no new GPU run. The untouched IndicConformer writes by sound (English "lakh" → ಲಾಕ್ / ಲ್ಯಾಖ್), and sv1_D / sv1_A write English in Latin.

| | Clips | Model heard the Kannada word | Model heard the English word |
|---|---|---|---|
| Label has **ಲಕ್ಷ** | 146 (137 with a transcript) | 137 | **0** |
| — of these, IndicConformer only | 122 | 122 | **0** |
| Label has Latin **lakh** | 512 (all with a transcript) | – | 512 (shows the check works) |
| Label has **crore** or **ಕೋಟಿ** | **0** | – | – |

- **Lakh: no converted labels found.** All 146 ಲಕ್ಷ labels match Kannada speech (9 IndicVoices clips have no transcript; those are human transcriptions of natural Kannada).
- **Crore: absent from the data, not converted.** No training label has crore in either script, and the role-play scripts (`data/work/transcripts/lines.jsonl`) have no crore line at all. The models have never been trained on the word, so the fix is new data: the crore lines in your amount recording sheet (AT, 20 crore lines).

By source (Latin / Kannada lakh): pseudo 248 / 59, Q4 unlocked 179 / 15, Q4 verified 73 / 0, Q1–Q3 script 12 / 63, IndicVoices 0 / 9. Counts are in `experiments/2026-11-13_unit_labels.json`; the candidate list (empty) is in `data/work/diag/`.

## Not committed

`configs/{service,boost_phrases}.yaml`, `src/kanglish_stt/{unitfix,regression}.py`, `src/kanglish_stt/service/{pipeline,recognizers,app}.py`, `src/kanglish_stt/models/sravaani1_nemo.py`, `scripts/{eval_gate,paired_compare,mytest_server,eval_loan_boost,run_regression}.py`, `tests/unit/test_unitfix.py`, `tests/regression/real_mistakes.yaml`.
