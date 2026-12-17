# Evaluation gate report, 2026-11-13

Gate version 2; main model **sv1_D**; reference **sravaani1** (untouched SraVaani-1.0). Whole pipeline: streaming endpointer (cut at 8 s) -> model -> place names -> back-translit. WER in percent. Missing runs (or other gate version): none

## Runs

| Model | Version | Device | Date | Minutes | Training data (hours by source) |
|---|---|---|---|---|---|
| sravaani1 | a7254684e699-fp16 | cuda | 2026-11-10T22:34:36 | 3.7 | {"base model": 0.0} |
| sv1_D | 4813b92da686-fp32 | cuda | 2026-11-11T15:29:57 | 43.1 | {"indicvoices_kn": 0.47, "matched_transcript": 0.2, "noise_empty": 0.05, "q4_verified": 0.96, "script+draft": 0.24} |
| sv1_E2 | 18bfce4df1c4-fp32 | cuda | 2026-11-13T00:28:25 | 42.6 | {"indicvoices_kn": 1.92, "noise_empty": 0.21, "pseudo": 2.0, "q4_unlocked": 2.29, "q4_verified": 1.11, "script_q1q3": 0.59} |
| sv1_E3 | e480ff136dea-fp32 | cuda | 2026-11-13T14:53:24 | 42.3 | {"indicvoices_kn": 1.92, "noise_empty": 0.21, "pseudo": 1.94, "q4_unlocked": 2.23, "q4_verified": 1.08, "script_q1q3": 0.58} |
| sv1_E3_boost1 | e480ff136dea-fp32 | cuda | 2026-11-13T16:04:31 | 70.6 | {"indicvoices_kn": 1.92, "noise_empty": 0.21, "pseudo": 1.94, "q4_unlocked": 2.23, "q4_verified": 1.08, "script_q1q3": 0.58} |

## 1. Scorer validation: untouched SraVaani-1.0, raw model, 16 kHz vs the model card

| Benchmark | Clips | Our WER | Official | Diff | Within 2.0? |
|---|---|---|---|---|---|
| kathbath_test_known | 2199 | 17.50 | 16.6 | 0.90 | yes |
| kathbath_test_unknown | 1388 | 16.27 | 16.6 | -0.33 | yes |
| fleurs | 838 | 20.18 | 21.4 | -1.22 | yes |
| indictts_vistaar | 100 | 16.82 | 17.4 | -0.58 | yes |
| indictts_subset_1h (not the official split) | 419 | 18.74 | 17.4 | 1.34 | yes |
| vaani_kannada (subset) | 2000 | 36.68 | 54.1 | -17.42 | **no** |
| vaani_english (subset) | 1000 | 10.21 | 14.8 | -4.59 | **no** |
| respin | – | pending - source offline | 27.4 | – | – |

## 2. Pass / fail

| Check | sravaani1 | sv1_D | sv1_E2 | sv1_E3 | sv1_E3_boost1 |
|---|---|---|---|---|---|
| **Verdict** | **FAIL** | **FAIL** | **FAIL** | **FAIL** | **FAIL** |
| target slot_amount | 0.73 **FAIL** | 0.88 **FAIL** | 0.92 **FAIL** | 0.92 **FAIL** | 0.92 **FAIL** |
| target slot_want | 0.95 **FAIL** | 1.00 PASS | 1.00 PASS | 1.00 PASS | 1.00 PASS |
| target english_latin | 0.83 **FAIL** | 0.98 PASS | 0.96 PASS | 0.95 PASS | 0.96 PASS |
| target cer_natural | – **FAIL** | 0.04 PASS | 0.04 PASS | 0.05 PASS | 0.05 PASS |
| target kannada_kept | 0.92 **FAIL** | 0.99 PASS | 0.98 PASS | 0.98 PASS | 0.98 PASS |
| target latency_p90_ms | 677.90 **FAIL** | 56.60 PASS | 57.80 PASS | 57.70 PASS | 151.00 **FAIL** |
| target hallucination_rate | 0.07 **FAIL** | 0.00 PASS | 0.00 PASS | 0.00 PASS | 0.00 PASS |
| benchmark kathbath_test_known 16k pipeline vs untouched pipeline | 27.07 PASS | 29.43 **FAIL** | 27.52 PASS | 26.37 PASS | 26.49 PASS |
| benchmark kathbath_test_known 8k pipeline vs untouched pipeline | 27.04 PASS | 29.83 **FAIL** | 27.83 PASS | 26.60 PASS | 26.68 PASS |
| benchmark kathbath_test_unknown 16k pipeline vs untouched pipeline | 25.88 PASS | 28.14 **FAIL** | 25.94 PASS | 24.97 PASS | 25.08 PASS |
| benchmark kathbath_test_unknown 8k pipeline vs untouched pipeline | 26.62 PASS | 28.47 PASS | 26.52 PASS | 25.55 PASS | 25.72 PASS |
| benchmark fleurs 16k pipeline vs untouched pipeline | 26.38 PASS | 30.40 **FAIL** | 28.11 PASS | 26.93 PASS | 27.09 PASS |
| benchmark fleurs 8k pipeline vs untouched pipeline | 27.69 PASS | 31.36 **FAIL** | 28.78 PASS | 28.05 PASS | 28.27 PASS |
| benchmark indictts_vistaar 16k pipeline vs untouched pipeline | 23.74 PASS | 21.47 PASS | 20.64 PASS | 20.64 PASS | 20.43 PASS |
| benchmark indictts_vistaar 8k pipeline vs untouched pipeline | 23.43 PASS | 21.88 PASS | 21.16 PASS | 19.92 PASS | 19.61 PASS |
| benchmark indictts_subset_1h 16k pipeline vs untouched pipeline | 26.09 PASS | 24.95 PASS | 23.99 PASS | 23.27 PASS | 23.27 PASS |
| benchmark indictts_subset_1h 8k pipeline vs untouched pipeline | 25.31 PASS | 24.90 PASS | 24.16 PASS | 23.25 PASS | 23.20 PASS |
| benchmark vaani_kannada 16k pipeline vs untouched pipeline (Latin-English ref) | 46.13 PASS (info only) | 49.58 **FAIL** (info only) | 49.91 **FAIL** (info only) | 49.67 **FAIL** (info only) | 49.55 **FAIL** (info only) |
| benchmark vaani_kannada 8k pipeline vs untouched pipeline (Latin-English ref) | 46.47 PASS (info only) | 49.86 **FAIL** (info only) | 50.20 **FAIL** (info only) | 49.99 **FAIL** (info only) | 49.86 **FAIL** (info only) |
| benchmark vaani_english 16k pipeline vs untouched pipeline (Latin-English ref) | 11.05 PASS (info only) | 18.78 **FAIL** (info only) | 25.80 **FAIL** (info only) | 22.05 **FAIL** (info only) | 22.28 **FAIL** (info only) |
| benchmark vaani_english 8k pipeline vs untouched pipeline (Latin-English ref) | 12.38 PASS (info only) | 21.18 **FAIL** (info only) | 27.03 **FAIL** (info only) | 23.14 **FAIL** (info only) | 23.55 **FAIL** (info only) |
| test_v2_meta cer_names_either vs sv1_A | [0.1556, 0.2384] **FAIL** | [-0.0158, 0.0006] PASS | – | – | – |
| test_v2_meta english_latin vs sv1_A | [-0.3317, -0.2249] **FAIL** | [-0.0016, 0.0123] PASS | – | – | – |
| test_v2_meta kannada_kept vs sv1_A | [-0.1069, -0.0465] **FAIL** | [-0.0109, 0.0044] PASS | – | – | – |
| test_v2_meta kannada_word_accuracy vs sv1_A | [-0.2078, -0.1449] **FAIL** | [-0.0124, 0.0181] PASS | – | – | – |
| test_v2_meta slot_amount vs sv1_A | [-0.25, 0.0] PASS | [-0.087, 0.1739] PASS | – | – | – |
| test_v2_meta slot_want vs sv1_A | [-0.1053, 0.0] PASS | [0.0, 0.0] PASS | – | – | – |
| test_v2_meta slot_loan_type vs sv1_A | [-0.25, 0.0] PASS | [0.0, 0.0] PASS | – | – | – |
| test_v2_meta slot_loan_purpose vs sv1_A | [-0.4889, -0.1515] **FAIL** | [0.0, 0.0] PASS | – | – | – |
| test_v2_meta slot_yes_no vs sv1_A | [-1.0, -0.7143] **FAIL** | [0.0, 0.0] PASS | – | – | – |
| test_v2_meta mer vs sv1_A | [0.3216, 0.4786] **FAIL** | [-0.032, -0.0071] PASS | – | – | – |
| test_v2_script cer_names_either vs sv1_A | [0.1384, 0.233] **FAIL** | [-0.0111, 0.0044] PASS | – | – | – |
| test_v2_script english_latin vs sv1_A | [-0.336, -0.2075] **FAIL** | [-0.005, 0.0181] PASS | – | – | – |
| test_v2_script kannada_kept vs sv1_A | [-0.0664, -0.0153] **FAIL** | [-0.0214, 0.0152] PASS | – | – | – |
| test_v2_script kannada_word_accuracy vs sv1_A | [-0.1864, -0.116] **FAIL** | [-0.0282, 0.0231] PASS | – | – | – |
| test_v2_script slot_amount vs sv1_A | [-0.3636, 0.0] PASS | [0.0, 0.0] PASS | – | – | – |
| test_v2_script slot_want vs sv1_A | [0.0, 0.0] PASS | [0.0, 0.0] PASS | – | – | – |
| test_v2_script slot_loan_type vs sv1_A | [-0.2308, 0.0] PASS | [0.0, 0.0] PASS | – | – | – |
| test_v2_script slot_loan_purpose vs sv1_A | [-0.4706, -0.1154] **FAIL** | [0.0, 0.0] PASS | – | – | – |
| test_v2_script slot_yes_no vs sv1_A | [-1.0, -0.3333] **FAIL** | [0.0, 0.0] PASS | – | – | – |
| test_v2_script mer vs sv1_A | [0.2936, 0.5149] **FAIL** | [-0.0219, 0.0028] PASS | – | – | – |
| test_new_speakers cer_names_either vs sv1_A | [0.2384, 0.2729] **FAIL** | [-0.0276, -0.0178] PASS | – | – | – |
| test_new_speakers english_latin vs sv1_A | [-0.3535, -0.311] **FAIL** | [0.0119, 0.028] PASS | – | – | – |
| test_new_speakers kannada_kept vs sv1_A | [-0.1907, -0.1295] **FAIL** | [0.0049, 0.0244] PASS | – | – | – |
| test_new_speakers kannada_word_accuracy vs sv1_A | [-0.2856, -0.2149] **FAIL** | [0.0589, 0.0913] PASS | – | – | – |
| test_new_speakers slot_amount vs sv1_A | [-0.5484, -0.2308] **FAIL** | [0.0822, 0.25] PASS | – | – | – |
| test_new_speakers slot_want vs sv1_A | [-0.2376, -0.1271] **FAIL** | [0.0255, 0.0856] PASS | – | – | – |
| test_new_speakers slot_loan_type vs sv1_A | [-0.2661, -0.1176] **FAIL** | [0.0, 0.0] PASS | – | – | – |
| test_new_speakers slot_loan_purpose vs sv1_A | [-0.4, -0.1929] **FAIL** | [0.0, 0.0806] PASS | – | – | – |
| test_new_speakers slot_yes_no vs sv1_A | [-0.7344, -0.4909] **FAIL** | [0.0, 0.0] PASS | – | – | – |
| test_new_speakers mer vs sv1_A | [0.4815, 0.5703] **FAIL** | [-0.0754, -0.0582] PASS | – | – | – |
| dev_natural_kn cer_names_either vs sv1_A | [-0.0208, 0.0005] PASS | [-0.1107, -0.0887] PASS | – | – | – |
| dev_natural_kn kannada_kept vs sv1_A | [-0.0255, 0.0073] PASS | [0.0836, 0.1158] PASS | – | – | – |
| dev_natural_kn kannada_word_accuracy vs sv1_A | [0.0091, 0.0443] PASS | [0.1503, 0.1915] PASS | – | – | – |
| dev_natural_kn slot_amount vs sv1_A | [-1.0, 0.0] PASS | [-1.0, 0.0] PASS | – | – | – |
| dev_natural_kn slot_want vs sv1_A | [0.0, 0.1212] PASS | [0.0, 0.0] PASS | – | – | – |
| dev_natural_kn slot_loan_purpose vs sv1_A | [0.0, 0.0] PASS | [0.0, 0.0] PASS | – | – | – |
| dev_natural_kn slot_yes_no vs sv1_A | [-0.3913, -0.0714] **FAIL** | [-0.1154, 0.2105] PASS | – | – | – |
| dev_natural_kn mer vs sv1_A | [-0.0007, 0.0572] PASS | [-0.2075, -0.163] PASS | – | – | – |
| test_v2_meta cer_names_either vs sv1_D | – | – | [-0.006, 0.0044] PASS | [-0.0027, 0.0095] PASS | [0.0002, 0.0131] **FAIL** |
| test_v2_meta english_latin vs sv1_D | – | – | [-0.018, -0.0014] **FAIL** | [-0.0279, 0.0015] PASS | [-0.0272, 0.0016] PASS |
| test_v2_meta kannada_kept vs sv1_D | – | – | [-0.0096, 0.0044] PASS | [-0.0197, -0.0032] **FAIL** | [-0.0197, -0.0032] **FAIL** |
| test_v2_meta kannada_word_accuracy vs sv1_D | – | – | [0.0122, 0.0612] PASS | [0.0023, 0.0476] PASS | [0.0023, 0.0476] PASS |
| test_v2_meta slot_amount vs sv1_D | – | – | [0.0, 0.1333] PASS | [0.0, 0.1333] PASS | [0.0, 0.1333] PASS |
| test_v2_meta slot_want vs sv1_D | – | – | [0.0, 0.0] PASS | [0.0, 0.0] PASS | [0.0, 0.0] PASS |
| test_v2_meta slot_loan_type vs sv1_D | – | – | [0.0, 0.0] PASS | [0.0, 0.0] PASS | [0.0, 0.0] PASS |
| test_v2_meta slot_loan_purpose vs sv1_D | – | – | [-0.0588, 0.0612] PASS | [-0.0811, 0.0769] PASS | [-0.0455, 0.0909] PASS |
| test_v2_meta slot_yes_no vs sv1_D | – | – | [0.0, 0.0] PASS | [0.0, 0.0] PASS | [0.0, 0.0] PASS |
| test_v2_meta mer vs sv1_D | – | – | [-0.0614, -0.0285] PASS | [-0.0542, -0.0146] PASS | [-0.0489, -0.0135] PASS |
| test_v2_script cer_names_either vs sv1_D | – | – | [-0.0061, 0.0021] PASS | [-0.0045, 0.0055] PASS | [-0.0014, 0.0074] PASS |
| test_v2_script english_latin vs sv1_D | – | – | [-0.02, 0.0072] PASS | [-0.0306, 0.0085] PASS | [-0.0318, 0.0038] PASS |
| test_v2_script kannada_kept vs sv1_D | – | – | [-0.013, 0.0058] PASS | [-0.0093, 0.0] PASS | [-0.0218, 0.0] PASS |
| test_v2_script kannada_word_accuracy vs sv1_D | – | – | [0.0029, 0.0467] PASS | [-0.0098, 0.0324] PASS | [-0.0191, 0.0294] PASS |
| test_v2_script slot_amount vs sv1_D | – | – | [0.0, 0.0] PASS | [0.0, 0.0] PASS | [0.0, 0.0] PASS |
| test_v2_script slot_want vs sv1_D | – | – | [0.0, 0.0] PASS | [0.0, 0.0] PASS | [0.0, 0.0] PASS |
| test_v2_script slot_loan_type vs sv1_D | – | – | [0.0, 0.0] PASS | [0.0, 0.0] PASS | [0.0, 0.0] PASS |
| test_v2_script slot_loan_purpose vs sv1_D | – | – | [-0.2, 0.0] PASS | [-0.2, 0.0] PASS | [-0.2, 0.0] PASS |
| test_v2_script slot_yes_no vs sv1_D | – | – | [0.0, 0.0] PASS | [0.0, 0.0] PASS | [0.0, 0.0] PASS |
| test_v2_script mer vs sv1_D | – | – | [-0.0639, -0.0234] PASS | [-0.0586, -0.0107] PASS | [-0.0546, -0.0083] PASS |
| test_new_speakers cer_names_either vs sv1_D | – | – | [-0.0033, 0.0035] PASS | [0.0021, 0.0093] **FAIL** | [0.0069, 0.015] **FAIL** |
| test_new_speakers english_latin vs sv1_D | – | – | [-0.0118, -0.0015] **FAIL** | [-0.02, -0.0058] **FAIL** | [-0.0228, -0.0091] **FAIL** |
| test_new_speakers kannada_kept vs sv1_D | – | – | [-0.0088, 0.0016] PASS | [-0.0191, -0.0051] **FAIL** | [-0.0246, -0.009] **FAIL** |
| test_new_speakers kannada_word_accuracy vs sv1_D | – | – | [-0.0045, 0.0138] PASS | [-0.0217, 0.0005] PASS | [-0.0245, -0.001] **FAIL** |
| test_new_speakers slot_amount vs sv1_D | – | – | [-0.0152, 0.0976] PASS | [-0.0119, 0.1169] PASS | [-0.0119, 0.1169] PASS |
| test_new_speakers slot_want vs sv1_D | – | – | [0.0, 0.0] PASS | [0.0, 0.0] PASS | [0.0, 0.0] PASS |
| test_new_speakers slot_loan_type vs sv1_D | – | – | [0.0, 0.0] PASS | [0.0, 0.0] PASS | [0.0, 0.0] PASS |
| test_new_speakers slot_loan_purpose vs sv1_D | – | – | [-0.036, 0.0159] PASS | [-0.073, 0.0] PASS | [-0.0902, -0.0077] **FAIL** |
| test_new_speakers slot_yes_no vs sv1_D | – | – | [0.0, 0.0] PASS | [0.0, 0.0] PASS | [0.0, 0.0] PASS |
| test_new_speakers mer vs sv1_D | – | – | [-0.011, 0.003] PASS | [0.0023, 0.0192] **FAIL** | [0.0124, 0.0298] **FAIL** |
| dev_natural_kn cer_names_either vs sv1_D | – | – | [-0.0248, -0.014] PASS | [-0.0255, -0.0137] PASS | [-0.0235, -0.0119] PASS |
| dev_natural_kn kannada_kept vs sv1_D | – | – | [-0.0037, 0.007] PASS | [-0.002, 0.0088] PASS | [-0.0058, 0.0058] PASS |
| dev_natural_kn kannada_word_accuracy vs sv1_D | – | – | [0.0283, 0.0558] PASS | [0.025, 0.0552] PASS | [0.0243, 0.0544] PASS |
| dev_natural_kn slot_amount vs sv1_D | – | – | [0.0, 0.0] PASS | [0.0, 0.0] PASS | [0.0, 0.0] PASS |
| dev_natural_kn slot_want vs sv1_D | – | – | [0.0, 0.1212] PASS | [0.0, 0.0] PASS | [0.0, 0.0] PASS |
| dev_natural_kn slot_loan_purpose vs sv1_D | – | – | [0.0, 0.0] PASS | [0.0, 0.0] PASS | [0.0, 0.0] PASS |
| dev_natural_kn slot_yes_no vs sv1_D | – | – | [-0.1176, 0.1875] PASS | [-0.1176, 0.1875] PASS | [-0.2857, 0.15] PASS |
| dev_natural_kn mer vs sv1_D | – | – | [-0.0603, -0.0294] PASS | [-0.0608, -0.0278] PASS | [-0.0595, -0.0261] PASS |
| regression real_mistakes | – | – | – | 0/1 **FAIL** | 1/1 PASS |

## 3. Benchmarks (WER %, whole pipeline; Vaani Kannada also vs the Latin-English reference)

| Benchmark | sravaani1 | sv1_D | sv1_E2 | sv1_E3 | sv1_E3_boost1 |
|---|---|---|---|---|---|
| kathbath_test_known 16k | 27.07 | 29.43 | 27.52 | 26.37 | 26.49 |
| kathbath_test_known 8k | 27.04 | 29.83 | 27.83 | 26.60 | 26.68 |
| kathbath_test_known 16k gender female | 21.13 | 23.40 | 20.97 | 20.15 | 20.19 |
| kathbath_test_known 16k gender male | 33.81 | 36.28 | 34.95 | 33.42 | 33.64 |
| kathbath_test_known _8k gender female | 21.57 | 24.05 | 21.40 | 20.53 | 20.57 |
| kathbath_test_known _8k gender male | 33.25 | 36.39 | 35.13 | 33.47 | 33.60 |
| kathbath_test_known 16k per speaker median / worst | 22.22 / 154.55 (2199) | 28.41 / 44.54 (20) | 26.47 / 42.92 (20) | 24.80 / 42.06 (20) | 25.07 / 42.66 (20) |
| kathbath_test_unknown 16k | 25.88 | 28.14 | 25.94 | 24.97 | 25.08 |
| kathbath_test_unknown 8k | 26.62 | 28.47 | 26.52 | 25.55 | 25.72 |
| kathbath_test_unknown 16k gender female | 24.98 | 27.68 | 25.65 | 24.71 | 24.83 |
| kathbath_test_unknown 16k gender male | 26.76 | 28.59 | 26.22 | 25.23 | 25.32 |
| kathbath_test_unknown _8k gender female | 26.20 | 28.50 | 26.62 | 25.68 | 25.91 |
| kathbath_test_unknown _8k gender male | 27.04 | 28.44 | 26.42 | 25.41 | 25.52 |
| kathbath_test_unknown 16k per speaker median / worst | 22.22 / 120.00 (1388) | 25.12 / 46.35 (20) | 22.56 / 45.20 (20) | 21.34 / 42.64 (20) | 21.47 / 42.77 (20) |
| fleurs 16k | 26.38 | 30.40 | 28.11 | 26.93 | 27.09 |
| fleurs 8k | 27.69 | 31.36 | 28.78 | 28.05 | 28.27 |
| fleurs 16k gender female | 26.13 | 29.85 | 27.66 | 26.50 | 26.65 |
| fleurs 16k gender male | 26.96 | 31.67 | 29.13 | 27.93 | 28.08 |
| fleurs _8k gender female | 27.54 | 30.72 | 28.26 | 27.62 | 27.92 |
| fleurs _8k gender male | 28.06 | 32.84 | 30.00 | 29.06 | 29.08 |
| indictts_vistaar 16k | 23.74 | 21.47 | 20.64 | 20.64 | 20.43 |
| indictts_vistaar 8k | 23.43 | 21.88 | 21.16 | 19.92 | 19.61 |
| indictts_vistaar 16k gender female | 25.42 | 23.73 | 23.73 | 21.75 | 21.75 |
| indictts_vistaar 16k gender male | 22.76 | 20.16 | 18.86 | 20.00 | 19.67 |
| indictts_vistaar _8k gender female | 24.29 | 23.73 | 23.73 | 21.19 | 21.19 |
| indictts_vistaar _8k gender male | 22.93 | 20.81 | 19.67 | 19.19 | 18.70 |
| indictts_subset_1h 16k | 26.09 | 24.95 | 23.99 | 23.27 | 23.27 |
| indictts_subset_1h 8k | 25.31 | 24.90 | 24.16 | 23.25 | 23.20 |
| indictts_subset_1h 16k gender female | 31.24 | 31.99 | 31.19 | 30.04 | 30.09 |
| indictts_subset_1h 16k gender male | 21.94 | 19.27 | 18.18 | 17.81 | 17.77 |
| indictts_subset_1h _8k gender female | 30.59 | 31.69 | 31.69 | 30.24 | 30.14 |
| indictts_subset_1h _8k gender male | 21.05 | 19.43 | 18.10 | 17.61 | 17.61 |
| vaani_kannada 16k | 43.69 | 47.43 | 46.40 | 45.98 | 45.89 |
| vaani_kannada 8k | 44.18 | 48.20 | 47.10 | 46.76 | 46.73 |
| vaani_kannada latinref_16k | 46.13 | 49.58 | 49.91 | 49.67 | 49.55 |
| vaani_kannada latinref_8k | 46.47 | 49.86 | 50.20 | 49.99 | 49.86 |
| vaani_kannada 16k gender female | 42.76 | 46.50 | 45.71 | 45.43 | 45.32 |
| vaani_kannada 16k gender male | 45.10 | 48.83 | 47.45 | 46.81 | 46.75 |
| vaani_kannada _8k gender female | 43.32 | 47.52 | 46.48 | 46.41 | 46.33 |
| vaani_kannada _8k gender male | 45.48 | 49.23 | 48.02 | 47.29 | 47.33 |
| vaani_english 16k | 11.09 | 18.82 | 25.85 | 22.10 | 22.33 |
| vaani_english 8k | 12.43 | 21.26 | 27.08 | 23.20 | 23.59 |
| vaani_english latinref_16k | 11.05 | 18.78 | 25.80 | 22.05 | 22.28 |
| vaani_english latinref_8k | 12.38 | 21.18 | 27.03 | 23.14 | 23.55 |
| vaani_english 16k gender female | 10.49 | 18.13 | 24.88 | 21.07 | 21.63 |
| vaani_english 16k gender male | 12.87 | 20.74 | 28.65 | 24.79 | 24.15 |
| vaani_english 16k gender prefer not to say | 7.89 | 21.05 | 25.00 | 31.58 | 28.95 |
| vaani_english _8k gender female | 11.72 | 20.79 | 26.11 | 22.10 | 22.70 |
| vaani_english _8k gender male | 14.61 | 22.59 | 29.93 | 26.21 | 26.10 |
| vaani_english _8k gender prefer not to say | 6.58 | 22.37 | 25.00 | 27.63 | 25.00 |

## 4. Our test sets (8 kHz)

### test_v2_meta

| Metric | sravaani1 | sv1_D | sv1_E2 | sv1_E3 | sv1_E3_boost1 |
|---|---|---|---|---|---|
| all: clips | 203 | 203 | 203 | 203 | 203 |
| all: cer_names_either | 24.1% | 4.0% | 3.9% | 4.3% | 4.6% |
| all: mer | 55.2% | 13.8% | 9.2% | 10.2% | 10.5% |
| all: english_latin | 70.0% | 98.0% | 97.1% | 96.8% | 96.8% |
| all: kannada_kept | 91.6% | 98.6% | 98.4% | 97.5% | 97.5% |
| all: kannada_word_accuracy | 66.7% | 84.2% | 87.9% | 86.7% | 86.7% |
| all: names | 54.1% | 94.7% | 91.7% | 88.0% | 85.7% |
| all: slot_amount | 73.1% | 88.5% | 92.3% | 92.3% | 92.3% |
| all: slot_loan_type | 88.6% | 100.0% | 100.0% | 100.0% | 100.0% |
| all: slot_loan_purpose | 64.6% | 95.8% | 95.8% | 95.8% | 97.9% |
| all: slot_yes_no | 0.0% | 91.7% | 91.7% | 91.7% | 91.7% |
| all: slot_want | 95.2% | 100.0% | 100.0% | 100.0% | 100.0% |
| all: slot_place | 63.6% | 95.5% | 95.5% | 86.4% | 86.4% |
| all: slot_phone | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| never_seen_customer: clips | 45 | 45 | 45 | 45 | 45 |
| never_seen_customer: cer_names_either | 21.2% | 3.1% | 3.2% | 4.4% | 5.1% |
| never_seen_customer: mer | 53.2% | 26.5% | 11.6% | 13.6% | 14.1% |
| never_seen_customer: english_latin | 82.8% | 98.4% | 96.1% | 95.3% | 96.1% |
| never_seen_customer: kannada_kept | 89.1% | 98.1% | 98.1% | 96.8% | 96.8% |
| never_seen_customer: kannada_word_accuracy | 70.5% | 82.0% | 89.1% | 87.2% | 87.2% |
| never_seen_customer: names | 60.7% | 94.6% | 92.9% | 88.4% | 86.6% |
| never_seen_customer: slot_amount | 33.3% | 100.0% | 100.0% | 100.0% | 100.0% |
| never_seen_customer: slot_loan_type | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| never_seen_customer: slot_loan_purpose | 83.3% | 94.4% | 94.4% | 88.9% | 94.4% |
| never_seen_customer: slot_yes_no | 0.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| never_seen_customer: slot_want | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| never_seen_customer: slot_place | 66.7% | 95.2% | 95.2% | 85.7% | 85.7% |
| never_seen_customer: slot_phone | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| never_seen: clips | 48 | 48 | 48 | 48 | 48 |
| never_seen: cer_names_either | 20.6% | 3.2% | 3.3% | 4.4% | 5.1% |
| never_seen: mer | 51.0% | 25.4% | 11.3% | 13.4% | 13.9% |
| never_seen: english_latin | 82.5% | 97.9% | 95.8% | 94.4% | 95.1% |
| never_seen: kannada_kept | 89.9% | 98.2% | 98.2% | 97.0% | 97.0% |
| never_seen: kannada_word_accuracy | 72.0% | 82.7% | 89.9% | 88.1% | 88.1% |
| never_seen: names | 60.7% | 94.6% | 92.9% | 88.4% | 86.6% |
| never_seen: slot_amount | 50.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| never_seen: slot_loan_type | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| never_seen: slot_loan_purpose | 84.2% | 94.7% | 94.7% | 89.5% | 94.7% |
| never_seen: slot_yes_no | 0.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| never_seen: slot_want | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| never_seen: slot_place | 66.7% | 95.2% | 95.2% | 85.7% | 85.7% |
| never_seen: slot_phone | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| seen: clips | 155 | 155 | 155 | 155 | 155 |
| seen: cer_names_either | 25.7% | 4.3% | 4.2% | 4.3% | 4.4% |
| seen: mer | 57.0% | 8.6% | 8.2% | 8.8% | 9.1% |
| seen: english_latin | 66.8% | 98.0% | 97.5% | 97.5% | 97.3% |
| seen: kannada_kept | 92.5% | 98.8% | 98.4% | 97.8% | 97.8% |
| seen: kannada_word_accuracy | 63.9% | 85.0% | 86.9% | 86.0% | 86.0% |
| seen: names | 19.1% | 95.2% | 85.7% | 85.7% | 81.0% |
| seen: slot_amount | 77.3% | 86.4% | 90.9% | 90.9% | 90.9% |
| seen: slot_loan_type | 81.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| seen: slot_loan_purpose | 51.7% | 96.5% | 96.5% | 100.0% | 100.0% |
| seen: slot_yes_no | 0.0% | 90.9% | 90.9% | 90.9% | 90.9% |
| seen: slot_want | 93.2% | 100.0% | 100.0% | 100.0% | 100.0% |
| seen: slot_place | 0.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| type_english: clips | 36 | 36 | 36 | 36 | 36 |
| type_english: cer_names_either | 74.5% | 8.3% | 8.5% | 8.3% | 8.3% |
| type_english: mer | 148.3% | 7.8% | 7.8% | 7.8% | 7.8% |
| type_english: english_latin | 14.7% | 94.8% | 94.8% | 94.8% | 94.8% |
| type_english: kannada_word_accuracy | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| type_english: slot_yes_no | 0.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| type_mixed: clips | 150 | 150 | 150 | 150 | 150 |
| type_mixed: cer_names_either | 19.7% | 3.7% | 3.5% | 3.7% | 3.9% |
| type_mixed: mer | 40.8% | 9.9% | 8.0% | 8.8% | 9.0% |
| type_mixed: english_latin | 81.1% | 98.6% | 97.6% | 97.2% | 97.2% |
| type_mixed: kannada_kept | 93.8% | 98.5% | 98.2% | 97.4% | 97.4% |
| type_mixed: kannada_word_accuracy | 70.3% | 86.6% | 89.0% | 87.5% | 87.5% |
| type_mixed: names | 47.2% | 90.6% | 88.7% | 92.5% | 86.8% |
| type_mixed: slot_amount | 73.1% | 88.5% | 92.3% | 92.3% | 92.3% |
| type_mixed: slot_loan_type | 88.6% | 100.0% | 100.0% | 100.0% | 100.0% |
| type_mixed: slot_loan_purpose | 64.6% | 95.8% | 95.8% | 95.8% | 97.9% |
| type_mixed: slot_yes_no | 0.0% | 50.0% | 50.0% | 50.0% | 50.0% |
| type_mixed: slot_want | 95.2% | 100.0% | 100.0% | 100.0% | 100.0% |
| type_mixed: slot_place | 71.4% | 100.0% | 100.0% | 100.0% | 100.0% |
| type_mixed: slot_phone | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| type_kannada: clips | 17 | 17 | 17 | 17 | 17 |
| type_kannada: cer_names_either | 35.6% | 4.1% | 4.6% | 8.1% | 9.3% |
| type_kannada: mer | 107.9% | 59.7% | 22.8% | 27.2% | 28.9% |
| type_kannada: kannada_kept | 61.8% | 100.0% | 100.0% | 100.0% | 100.0% |
| type_kannada: kannada_word_accuracy | 17.6% | 52.9% | 73.5% | 76.5% | 76.5% |
| type_kannada: names | 58.8% | 97.5% | 93.8% | 85.0% | 85.0% |
| type_kannada: slot_place | 60.0% | 93.3% | 93.3% | 80.0% | 80.0% |

By speaker:

| Speaker | sravaani1 | sv1_D | sv1_E2 | sv1_E3 | sv1_E3_boost1 |
|---|---|---|---|---|---|
| speaker 305_C (n=5) | CER 18.6% · En 75.0% · amount 50.0% · purpose 100.0% | CER 4.3% · En 100.0% · amount 100.0% · purpose 100.0% | CER 0.6% · En 100.0% · amount 100.0% · purpose 100.0% | CER 3.1% · En 81.2% · amount 100.0% · purpose 100.0% | CER 3.1% · En 81.2% · amount 100.0% · purpose 100.0% |
| speaker 316_C (n=3) | CER 21.4% · En 72.7% · amount 0.0% · purpose 100.0% | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% |
| speaker 329_C (n=5) | CER 36.5% · En 41.7% · amount – · purpose 50.0% | CER 0.8% · En 100.0% · amount – · purpose 100.0% | CER 0.8% · En 91.7% · amount – · purpose 50.0% | CER 1.6% · En 83.3% · amount – · purpose 50.0% | CER 0.8% · En 91.7% · amount – · purpose 100.0% |
| speaker 333_C (n=4) | CER 36.0% · En 71.4% · amount 100.0% · purpose – | CER 5.1% · En 100.0% · amount 100.0% · purpose – | CER 5.2% · En 100.0% · amount 100.0% · purpose – | CER 0.0% · En 100.0% · amount 100.0% · purpose – | CER 2.0% · En 100.0% · amount 100.0% · purpose – |
| speaker 336_C (n=4) | CER 70.5% · En 16.7% · amount 100.0% · purpose – | CER 0.0% · En 100.0% · amount 100.0% · purpose – | CER 3.9% · En 100.0% · amount 100.0% · purpose – | CER 0.0% · En 100.0% · amount 100.0% · purpose – | CER 0.0% · En 100.0% · amount 100.0% · purpose – |
| speaker 344_C (n=4) | CER 34.8% · En 37.5% · amount 100.0% · purpose 100.0% | CER 5.5% · En 100.0% · amount 100.0% · purpose 100.0% | CER 7.6% · En 100.0% · amount 100.0% · purpose 100.0% | CER 7.6% · En 100.0% · amount 100.0% · purpose 100.0% | CER 10.8% · En 100.0% · amount 100.0% · purpose 100.0% |
| speaker 346_C (n=5) | CER 16.8% · En 76.9% · amount 100.0% · purpose 100.0% | CER 9.1% · En 100.0% · amount 0.0% · purpose 100.0% | CER 2.5% · En 100.0% · amount 100.0% · purpose 100.0% | CER 3.4% · En 100.0% · amount 100.0% · purpose 100.0% | CER 3.4% · En 100.0% · amount 100.0% · purpose 100.0% |
| speaker 347_C (n=4) | CER 24.3% · En 54.5% · amount 100.0% · purpose 100.0% | CER 2.1% · En 100.0% · amount 100.0% · purpose 100.0% | CER 1.4% · En 100.0% · amount 100.0% · purpose 100.0% | CER 2.0% · En 100.0% · amount 100.0% · purpose 100.0% | CER 2.0% · En 100.0% · amount 100.0% · purpose 100.0% |
| speaker 350_C (n=4) | CER 69.6% · En 30.0% · amount 0.0% · purpose 100.0% | CER 13.9% · En 100.0% · amount 0.0% · purpose 100.0% | CER 15.2% · En 100.0% · amount 0.0% · purpose 100.0% | CER 22.8% · En 100.0% · amount 0.0% · purpose 100.0% | CER 22.8% · En 100.0% · amount 0.0% · purpose 100.0% |
| speaker 362_C (n=3) | CER 10.8% · En 91.7% · amount – · purpose 100.0% | CER 5.2% · En 100.0% · amount – · purpose 100.0% | CER 1.1% · En 100.0% · amount – · purpose 100.0% | CER 1.1% · En 100.0% · amount – · purpose 100.0% | CER 2.3% · En 100.0% · amount – · purpose 100.0% |
| speaker 367_C (n=4) | CER 33.6% · En 41.7% · amount – · purpose 100.0% | CER 0.8% · En 100.0% · amount – · purpose 100.0% | CER 0.8% · En 100.0% · amount – · purpose 100.0% | CER 0.8% · En 100.0% · amount – · purpose 100.0% | CER 0.8% · En 100.0% · amount – · purpose 100.0% |
| speaker 373_C (n=4) | CER 23.6% · En 55.6% · amount 100.0% · purpose 100.0% | CER 5.6% · En 88.9% · amount 100.0% · purpose 100.0% | CER 0.8% · En 88.9% · amount 100.0% · purpose 100.0% | CER 0.8% · En 88.9% · amount 100.0% · purpose 100.0% | CER 2.3% · En 88.9% · amount 100.0% · purpose 100.0% |
| speaker 376_C (n=5) | CER 12.0% · En 92.9% · amount 100.0% · purpose 100.0% | CER 2.8% · En 100.0% · amount 100.0% · purpose 100.0% | CER 4.4% · En 100.0% · amount 100.0% · purpose 100.0% | CER 4.4% · En 100.0% · amount 100.0% · purpose 100.0% | CER 4.4% · En 100.0% · amount 100.0% · purpose 100.0% |
| speaker 378_C (n=4) | CER 27.4% · En 81.8% · amount 100.0% · purpose 100.0% | CER 2.8% · En 100.0% · amount 100.0% · purpose 100.0% | CER 2.4% · En 100.0% · amount 100.0% · purpose 100.0% | CER 1.9% · En 100.0% · amount 100.0% · purpose 100.0% | CER 0.9% · En 100.0% · amount 100.0% · purpose 100.0% |
| speaker 400_C (n=4) | CER 12.4% · En 61.5% · amount 100.0% · purpose – | CER 3.3% · En 100.0% · amount 100.0% · purpose – | CER 1.3% · En 100.0% · amount 100.0% · purpose – | CER 2.6% · En 100.0% · amount 100.0% · purpose – | CER 2.6% · En 100.0% · amount 100.0% · purpose – |
| speaker 401_C (n=3) | CER 20.2% · En 66.7% · amount – · purpose 100.0% | CER 1.2% · En 100.0% · amount – · purpose 100.0% | CER 2.9% · En 100.0% · amount – · purpose 100.0% | CER 2.3% · En 100.0% · amount – · purpose 100.0% | CER 2.3% · En 100.0% · amount – · purpose 100.0% |
| speaker 403_C (n=5) | CER 9.4% · En 82.3% · amount 100.0% · purpose 0.0% | CER 2.9% · En 100.0% · amount 100.0% · purpose 100.0% | CER 1.3% · En 100.0% · amount 100.0% · purpose 100.0% | CER 5.5% · En 100.0% · amount 100.0% · purpose 100.0% | CER 5.5% · En 100.0% · amount 100.0% · purpose 100.0% |
| speaker 407_C (n=4) | CER 40.2% · En 50.0% · amount – · purpose 50.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% |
| speaker 412_C (n=4) | CER 35.2% · En 50.0% · amount – · purpose 0.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% |
| speaker 413_C (n=4) | CER 37.3% · En 45.5% · amount – · purpose 50.0% | CER 0.5% · En 100.0% · amount – · purpose 100.0% | CER 3.7% · En 90.9% · amount – · purpose 100.0% | CER 7.5% · En 90.9% · amount – · purpose 100.0% | CER 9.1% · En 90.9% · amount – · purpose 100.0% |
| speaker 414_C (n=5) | CER 53.8% · En 40.0% · amount – · purpose 0.0% | CER 0.7% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% |
| speaker 415_C (n=3) | CER 26.9% · En 66.7% · amount – · purpose – | CER 0.0% · En 100.0% · amount – · purpose – | CER 0.0% · En 100.0% · amount – · purpose – | CER 0.0% · En 100.0% · amount – · purpose – | CER 0.0% · En 100.0% · amount – · purpose – |
| speaker 420_C (n=3) | CER 19.2% · En 90.0% · amount – · purpose 100.0% | CER 4.6% · En 100.0% · amount – · purpose 100.0% | CER 3.9% · En 100.0% · amount – · purpose 100.0% | CER 3.9% · En 100.0% · amount – · purpose 100.0% | CER 3.9% · En 100.0% · amount – · purpose 100.0% |
| speaker 428_C (n=4) | CER 37.4% · En 50.0% · amount 100.0% · purpose 0.0% | CER 4.3% · En 91.7% · amount 100.0% · purpose 50.0% | CER 6.1% · En 91.7% · amount 100.0% · purpose 50.0% | CER 2.6% · En 100.0% · amount 100.0% · purpose 100.0% | CER 2.6% · En 100.0% · amount 100.0% · purpose 100.0% |
| speaker 431_C (n=3) | CER 36.4% · En 66.7% · amount 0.0% · purpose 0.0% | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% | CER 2.6% · En 88.9% · amount 100.0% · purpose 100.0% | CER 5.8% · En 77.8% · amount 100.0% · purpose 50.0% | CER 9.1% · En 77.8% · amount 100.0% · purpose 50.0% |
| speaker 432_C (n=4) | CER 23.6% · En 61.5% · amount 100.0% · purpose – | CER 0.0% · En 100.0% · amount 100.0% · purpose – | CER 0.0% · En 100.0% · amount 100.0% · purpose – | CER 0.0% · En 100.0% · amount 100.0% · purpose – | CER 0.0% · En 100.0% · amount 100.0% · purpose – |
| speaker 438_C (n=3) | CER 49.5% · En 62.5% · amount – · purpose 0.0% | CER 1.0% · En 100.0% · amount – · purpose 100.0% | CER 1.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% |
| speaker 457_C (n=5) | CER 32.8% · En 38.5% · amount 0.0% · purpose 0.0% | CER 0.5% · En 100.0% · amount 100.0% · purpose 100.0% | CER 3.2% · En 92.3% · amount 100.0% · purpose 100.0% | CER 6.5% · En 92.3% · amount 100.0% · purpose 100.0% | CER 6.5% · En 92.3% · amount 100.0% · purpose 100.0% |
| speaker 461_C (n=5) | CER 19.5% · En 94.1% · amount 0.0% · purpose 100.0% | CER 4.3% · En 100.0% · amount 100.0% · purpose 100.0% | CER 6.0% · En 100.0% · amount 100.0% · purpose 100.0% | CER 6.0% · En 100.0% · amount 100.0% · purpose 100.0% | CER 6.0% · En 100.0% · amount 100.0% · purpose 100.0% |
| speaker 466_C (n=4) | CER 17.5% · En 69.2% · amount – · purpose 100.0% | CER 3.1% · En 100.0% · amount – · purpose 100.0% | CER 2.5% · En 100.0% · amount – · purpose 100.0% | CER 3.0% · En 100.0% · amount – · purpose 100.0% | CER 3.0% · En 100.0% · amount – · purpose 100.0% |
| speaker 469_C (n=3) | CER 31.8% · En 60.0% · amount – · purpose 0.0% | CER 1.6% · En 100.0% · amount – · purpose 100.0% | CER 1.6% · En 100.0% · amount – · purpose 100.0% | CER 0.8% · En 100.0% · amount – · purpose 100.0% | CER 0.8% · En 100.0% · amount – · purpose 100.0% |
| speaker 470_C (n=4) | CER 43.2% · En 50.0% · amount 100.0% · purpose 100.0% | CER 2.3% · En 87.5% · amount 100.0% · purpose 0.0% | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% | CER 1.5% · En 100.0% · amount 100.0% · purpose 100.0% | CER 3.9% · En 100.0% · amount 100.0% · purpose 100.0% |
| speaker 482_C (n=5) | CER 4.4% · En 100.0% · amount – · purpose 100.0% | CER 2.5% · En 100.0% · amount – · purpose 100.0% | CER 3.5% · En 100.0% · amount – · purpose 100.0% | CER 5.3% · En 100.0% · amount – · purpose 100.0% | CER 5.3% · En 100.0% · amount – · purpose 100.0% |
| speaker agent_pool (n=66) | CER 21.4% · En 78.3% · amount 83.3% · purpose 80.0% | CER 5.6% · En 96.2% · amount 83.3% · purpose 100.0% | CER 5.8% · En 95.5% · amount 83.3% · purpose 100.0% | CER 5.6% · En 95.8% · amount 83.3% · purpose 100.0% | CER 5.8% · En 95.5% · amount 83.3% · purpose 100.0% |

By loan type:

| Loan type | sravaani1 | sv1_D | sv1_E2 | sv1_E3 | sv1_E3_boost1 |
|---|---|---|---|---|---|
| loan type business (n=12) | CER 13.9% · En 91.3% · amount – · purpose 42.9% | CER 1.6% · En 100.0% · amount – · purpose 100.0% | CER 1.0% · En 100.0% · amount – · purpose 100.0% | CER 0.7% · En 100.0% · amount – · purpose 100.0% | CER 1.6% · En 100.0% · amount – · purpose 100.0% |
| loan type education (n=3) | CER 31.5% · En 60.0% · amount – · purpose 100.0% | CER 1.7% · En 100.0% · amount – · purpose 100.0% | CER 1.7% · En 100.0% · amount – · purpose 100.0% | CER 0.8% · En 100.0% · amount – · purpose 100.0% | CER 0.8% · En 100.0% · amount – · purpose 100.0% |
| loan type home (n=6) | CER 10.3% · En 94.1% · amount – · purpose 66.7% | CER 3.4% · En 100.0% · amount – · purpose 100.0% | CER 2.0% · En 100.0% · amount – · purpose 100.0% | CER 2.8% · En 100.0% · amount – · purpose 100.0% | CER 2.8% · En 100.0% · amount – · purpose 100.0% |
| loan type personal (n=11) | CER 18.8% · En 84.5% · amount – · purpose 71.4% | CER 0.7% · En 100.0% · amount – · purpose 100.0% | CER 3.2% · En 94.8% · amount – · purpose 100.0% | CER 3.9% · En 93.1% · amount – · purpose 85.7% | CER 4.5% · En 93.1% · amount – · purpose 85.7% |
| loan type vehicle (n=3) | CER 2.4% · En 94.4% · amount – · purpose 100.0% | CER 4.8% · En 94.4% · amount – · purpose 66.7% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% |

By loan purpose:

| Loan purpose | sravaani1 | sv1_D | sv1_E2 | sv1_E3 | sv1_E3_boost1 |
|---|---|---|---|---|---|
| loan purpose business (n=12) | CER 14.9% · En 88.9% · amount – · purpose 75.0% | CER 2.7% · En 100.0% · amount – · purpose 100.0% | CER 2.6% · En 100.0% · amount – · purpose 100.0% | CER 2.8% · En 98.4% · amount – · purpose 100.0% | CER 2.8% · En 98.4% · amount – · purpose 100.0% |
| loan purpose business+renovation (n=5) | CER 29.9% · En 70.8% · amount – · purpose 0.0% | CER 2.2% · En 95.8% · amount – · purpose 80.0% | CER 3.1% · En 95.8% · amount – · purpose 80.0% | CER 1.3% · En 100.0% · amount – · purpose 100.0% | CER 1.3% · En 100.0% · amount – · purpose 100.0% |
| loan purpose debt (n=5) | CER 31.5% · En 63.6% · amount – · purpose 20.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 4.1% · En 86.4% · amount – · purpose 100.0% | CER 6.6% · En 81.8% · amount – · purpose 80.0% | CER 8.0% · En 81.8% · amount – · purpose 80.0% |
| loan purpose education (n=2) | CER 28.0% · En 50.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% |
| loan purpose home (n=7) | CER 12.6% · En 85.0% · amount 100.0% · purpose 71.4% | CER 2.7% · En 100.0% · amount 100.0% · purpose 100.0% | CER 4.4% · En 97.5% · amount 100.0% · purpose 100.0% | CER 3.2% · En 100.0% · amount 100.0% · purpose 100.0% | CER 3.2% · En 100.0% · amount 100.0% · purpose 100.0% |
| loan purpose home+renovation (n=2) | CER 30.1% · En 66.7% · amount – · purpose 0.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% |
| loan purpose medical (n=2) | CER 16.1% · En 88.9% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 2.2% · En 100.0% · amount – · purpose 100.0% | CER 2.2% · En 100.0% · amount – · purpose 100.0% | CER 2.2% · En 100.0% · amount – · purpose 100.0% |
| loan purpose travel (n=5) | CER 16.7% · En 80.8% · amount 100.0% · purpose 80.0% | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% |
| loan purpose vehicle (n=8) | CER 9.2% · En 87.2% · amount 50.0% · purpose 100.0% | CER 4.6% · En 97.4% · amount 50.0% · purpose 87.5% | CER 3.7% · En 97.4% · amount 50.0% · purpose 87.5% | CER 3.0% · En 94.9% · amount 50.0% · purpose 87.5% | CER 2.8% · En 97.4% · amount 50.0% · purpose 100.0% |

### test_v2_script

| Metric | sravaani1 | sv1_D | sv1_E2 | sv1_E3 | sv1_E3_boost1 |
|---|---|---|---|---|---|
| all: clips | 138 | 138 | 138 | 138 | 138 |
| all: cer_names_either | 21.3% | 2.7% | 2.5% | 2.7% | 3.0% |
| all: mer | 53.0% | 12.5% | 8.2% | 9.2% | 9.5% |
| all: english_latin | 70.2% | 98.1% | 97.5% | 97.1% | 96.9% |
| all: kannada_kept | 95.0% | 98.6% | 98.3% | 98.3% | 97.8% |
| all: kannada_word_accuracy | 69.2% | 83.9% | 86.4% | 85.0% | 84.5% |
| all: names | 45.1% | 98.6% | 93.0% | 93.0% | 91.5% |
| all: slot_amount | 88.9% | 100.0% | 100.0% | 100.0% | 100.0% |
| all: slot_loan_type | 93.3% | 100.0% | 100.0% | 100.0% | 100.0% |
| all: slot_loan_purpose | 72.0% | 100.0% | 92.0% | 92.0% | 92.0% |
| all: slot_yes_no | 30.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| all: slot_want | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| all: slot_place | 46.2% | 100.0% | 100.0% | 92.3% | 92.3% |
| all: slot_phone | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| never_seen_customer: clips | 24 | 24 | 24 | 24 | 24 |
| never_seen_customer: cer_names_either | 28.2% | 3.0% | 2.9% | 2.8% | 3.1% |
| never_seen_customer: mer | 83.5% | 35.4% | 12.2% | 13.4% | 14.0% |
| never_seen_customer: english_latin | 84.6% | 97.4% | 97.4% | 97.4% | 97.4% |
| never_seen_customer: kannada_kept | 87.9% | 96.5% | 96.5% | 96.5% | 96.5% |
| never_seen_customer: kannada_word_accuracy | 69.0% | 79.3% | 81.0% | 82.8% | 82.8% |
| never_seen_customer: names | 45.3% | 98.4% | 95.3% | 95.3% | 93.8% |
| never_seen_customer: slot_amount | 50.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| never_seen_customer: slot_loan_type | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| never_seen_customer: slot_loan_purpose | 100.0% | 100.0% | 66.7% | 66.7% | 66.7% |
| never_seen_customer: slot_yes_no | 50.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| never_seen_customer: slot_want | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| never_seen_customer: slot_place | 46.2% | 100.0% | 100.0% | 92.3% | 92.3% |
| never_seen_customer: slot_phone | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| never_seen: clips | 30 | 30 | 30 | 30 | 30 |
| never_seen: cer_names_either | 24.3% | 3.4% | 3.0% | 3.0% | 3.8% |
| never_seen: mer | 66.2% | 28.4% | 10.2% | 11.6% | 12.4% |
| never_seen: english_latin | 82.1% | 94.0% | 97.0% | 95.5% | 94.0% |
| never_seen: kannada_kept | 89.8% | 96.6% | 96.6% | 96.6% | 96.6% |
| never_seen: kannada_word_accuracy | 75.0% | 84.1% | 86.4% | 87.5% | 87.5% |
| never_seen: names | 45.3% | 98.4% | 95.3% | 95.3% | 93.8% |
| never_seen: slot_amount | 75.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| never_seen: slot_loan_type | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| never_seen: slot_loan_purpose | 100.0% | 100.0% | 71.4% | 71.4% | 71.4% |
| never_seen: slot_yes_no | 50.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| never_seen: slot_want | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| never_seen: slot_place | 46.2% | 100.0% | 100.0% | 92.3% | 92.3% |
| never_seen: slot_phone | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| seen: clips | 108 | 108 | 108 | 108 | 108 |
| seen: cer_names_either | 20.2% | 2.4% | 2.3% | 2.6% | 2.7% |
| seen: mer | 48.9% | 7.6% | 7.6% | 8.4% | 8.5% |
| seen: english_latin | 68.3% | 98.8% | 97.6% | 97.4% | 97.4% |
| seen: kannada_kept | 96.7% | 99.3% | 98.9% | 98.9% | 98.2% |
| seen: kannada_word_accuracy | 67.4% | 83.9% | 86.5% | 84.2% | 83.5% |
| seen: names | 42.9% | 100.0% | 71.4% | 71.4% | 71.4% |
| seen: slot_amount | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| seen: slot_loan_type | 91.7% | 100.0% | 100.0% | 100.0% | 100.0% |
| seen: slot_loan_purpose | 61.1% | 100.0% | 100.0% | 100.0% | 100.0% |
| seen: slot_yes_no | 25.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| seen: slot_want | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| type_english: clips | 22 | 22 | 22 | 22 | 22 |
| type_english: cer_names_either | 73.7% | 0.6% | 1.2% | 0.6% | 0.6% |
| type_english: mer | 163.5% | 1.4% | 2.7% | 1.4% | 1.4% |
| type_english: english_latin | 10.8% | 98.7% | 97.3% | 98.7% | 98.7% |
| type_english: kannada_word_accuracy | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| type_english: slot_yes_no | 0.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| type_mixed: clips | 108 | 108 | 108 | 108 | 108 |
| type_mixed: cer_names_either | 17.9% | 2.7% | 2.4% | 2.6% | 2.9% |
| type_mixed: mer | 40.7% | 10.8% | 8.2% | 9.1% | 9.4% |
| type_mixed: english_latin | 81.0% | 98.0% | 97.6% | 96.8% | 96.6% |
| type_mixed: kannada_kept | 95.9% | 99.1% | 98.8% | 98.8% | 98.3% |
| type_mixed: kannada_word_accuracy | 69.9% | 85.2% | 87.2% | 85.5% | 84.9% |
| type_mixed: names | 25.0% | 97.2% | 88.9% | 94.4% | 88.9% |
| type_mixed: slot_amount | 88.9% | 100.0% | 100.0% | 100.0% | 100.0% |
| type_mixed: slot_loan_type | 93.3% | 100.0% | 100.0% | 100.0% | 100.0% |
| type_mixed: slot_loan_purpose | 72.0% | 100.0% | 92.0% | 92.0% | 92.0% |
| type_mixed: slot_yes_no | 75.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| type_mixed: slot_want | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| type_mixed: slot_place | 16.7% | 100.0% | 100.0% | 100.0% | 100.0% |
| type_mixed: slot_phone | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| type_kannada: clips | 8 | 8 | 8 | 8 | 8 |
| type_kannada: cer_names_either | 24.5% | 4.5% | 4.3% | 6.0% | 5.5% |
| type_kannada: mer | 92.2% | 56.9% | 15.7% | 21.6% | 21.6% |
| type_kannada: kannada_kept | 75.0% | 87.5% | 87.5% | 87.5% | 87.5% |
| type_kannada: kannada_word_accuracy | 56.2% | 56.2% | 68.8% | 75.0% | 75.0% |
| type_kannada: names | 65.7% | 100.0% | 97.1% | 91.4% | 94.3% |
| type_kannada: slot_place | 71.4% | 100.0% | 100.0% | 85.7% | 85.7% |

By speaker:

| Speaker | sravaani1 | sv1_D | sv1_E2 | sv1_E3 | sv1_E3_boost1 |
|---|---|---|---|---|---|
| speaker 1_C (n=4) | CER 18.9% · En 50.0% · amount – · purpose – | CER 0.6% · En 91.7% · amount – · purpose – | CER 0.6% · En 91.7% · amount – · purpose – | CER 0.6% · En 91.7% · amount – · purpose – | CER 3.0% · En 91.7% · amount – · purpose – |
| speaker 207_C (n=3) | CER 74.7% · En 16.7% · amount – · purpose – | CER 0.0% · En 100.0% · amount – · purpose – | CER 0.0% · En 100.0% · amount – · purpose – | CER 0.0% · En 100.0% · amount – · purpose – | CER 0.0% · En 100.0% · amount – · purpose – |
| speaker 21_C (n=3) | CER 14.7% · En 69.2% · amount – · purpose 100.0% | CER 1.0% · En 100.0% · amount – · purpose 100.0% | CER 1.0% · En 100.0% · amount – · purpose 100.0% | CER 1.0% · En 100.0% · amount – · purpose 100.0% | CER 1.0% · En 100.0% · amount – · purpose 100.0% |
| speaker 305_C (n=4) | CER 20.7% · En 73.3% · amount 0.0% · purpose 100.0% | CER 4.8% · En 100.0% · amount 100.0% · purpose 100.0% | CER 0.7% · En 100.0% · amount 100.0% · purpose 100.0% | CER 3.5% · En 80.0% · amount 100.0% · purpose 100.0% | CER 3.5% · En 80.0% · amount 100.0% · purpose 100.0% |
| speaker 336_C (n=3) | CER 69.0% · En 25.0% · amount 100.0% · purpose – | CER 0.0% · En 100.0% · amount 100.0% · purpose – | CER 4.2% · En 100.0% · amount 100.0% · purpose – | CER 0.0% · En 100.0% · amount 100.0% · purpose – | CER 0.0% · En 100.0% · amount 100.0% · purpose – |
| speaker 403_C (n=4) | CER 8.1% · En 86.7% · amount – · purpose 0.0% | CER 2.8% · En 100.0% · amount – · purpose 100.0% | CER 1.6% · En 100.0% · amount – · purpose 100.0% | CER 5.2% · En 100.0% · amount – · purpose 100.0% | CER 5.2% · En 100.0% · amount – · purpose 100.0% |
| speaker 407_C (n=3) | CER 70.0% · En 25.0% · amount – · purpose 0.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% |
| speaker 414_C (n=3) | CER 70.4% · En 16.7% · amount – · purpose 0.0% | CER 1.3% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% |
| speaker 461_C (n=4) | CER 8.1% · En 100.0% · amount – · purpose 100.0% | CER 4.9% · En 100.0% · amount – · purpose 100.0% | CER 6.9% · En 100.0% · amount – · purpose 100.0% | CER 6.9% · En 100.0% · amount – · purpose 100.0% | CER 6.9% · En 100.0% · amount – · purpose 100.0% |
| speaker 48_C (n=3) | CER 28.1% · En 38.5% · amount – · purpose 100.0% | CER 4.8% · En 76.9% · amount – · purpose 100.0% | CER 3.4% · En 76.9% · amount – · purpose 100.0% | CER 2.7% · En 84.6% · amount – · purpose 100.0% | CER 2.7% · En 84.6% · amount – · purpose 100.0% |
| speaker agent_pool (n=47) | CER 17.8% · En 79.4% · amount 100.0% · purpose 100.0% | CER 2.9% · En 98.6% · amount 100.0% · purpose 100.0% | CER 2.7% · En 98.6% · amount 100.0% · purpose 100.0% | CER 3.0% · En 97.6% · amount 100.0% · purpose 100.0% | CER 3.3% · En 97.1% · amount 100.0% · purpose 100.0% |

By loan type:

| Loan type | sravaani1 | sv1_D | sv1_E2 | sv1_E3 | sv1_E3_boost1 |
|---|---|---|---|---|---|
| loan type business (n=1) | CER 5.2% · En 100.0% · amount – · purpose 100.0% | CER 1.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% |
| loan type home (n=9) | CER 9.6% · En 95.5% · amount – · purpose 100.0% | CER 3.4% · En 100.0% · amount – · purpose 100.0% | CER 2.5% · En 100.0% · amount – · purpose 100.0% | CER 2.9% · En 100.0% · amount – · purpose 100.0% | CER 3.4% · En 100.0% · amount – · purpose 100.0% |
| loan type personal (n=4) | CER 10.9% · En 94.7% · amount – · purpose 100.0% | CER 0.8% · En 100.0% · amount – · purpose 100.0% | CER 1.9% · En 100.0% · amount – · purpose 100.0% | CER 1.9% · En 100.0% · amount – · purpose 100.0% | CER 1.9% · En 100.0% · amount – · purpose 100.0% |
| loan type vehicle (n=1) | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 12.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% |

By loan purpose:

| Loan purpose | sravaani1 | sv1_D | sv1_E2 | sv1_E3 | sv1_E3_boost1 |
|---|---|---|---|---|---|
| loan purpose business (n=2) | CER 14.5% · En 100.0% · amount – · purpose 100.0% | CER 2.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 1.3% · En 100.0% · amount – · purpose 100.0% | CER 1.3% · En 100.0% · amount – · purpose 100.0% |
| loan purpose business+renovation (n=2) | CER 36.2% · En 66.7% · amount – · purpose 0.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% |
| loan purpose debt (n=2) | CER 31.4% · En 75.0% · amount – · purpose 50.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 2.9% · En 100.0% · amount – · purpose 100.0% | CER 2.9% · En 100.0% · amount – · purpose 100.0% |
| loan purpose education (n=5) | CER 9.5% · En 80.0% · amount 100.0% · purpose 80.0% | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% | CER 0.8% · En 100.0% · amount 100.0% · purpose 60.0% | CER 0.8% · En 100.0% · amount 100.0% · purpose 60.0% | CER 0.8% · En 100.0% · amount 100.0% · purpose 60.0% |
| loan purpose home (n=4) | CER 12.6% · En 90.0% · amount – · purpose 75.0% | CER 5.2% · En 100.0% · amount – · purpose 100.0% | CER 6.3% · En 100.0% · amount – · purpose 100.0% | CER 6.3% · En 100.0% · amount – · purpose 100.0% | CER 6.3% · En 100.0% · amount – · purpose 100.0% |
| loan purpose home+renovation (n=1) | CER 46.9% · En 33.3% · amount – · purpose 0.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% |
| loan purpose medical (n=3) | CER 13.7% · En 91.7% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 1.7% · En 100.0% · amount – · purpose 100.0% | CER 1.7% · En 100.0% · amount – · purpose 100.0% | CER 1.7% · En 100.0% · amount – · purpose 100.0% |
| loan purpose travel (n=2) | CER 55.0% · En 25.0% · amount – · purpose 50.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 2.5% · En 75.0% · amount – · purpose 100.0% | CER 2.5% · En 75.0% · amount – · purpose 100.0% | CER 2.5% · En 75.0% · amount – · purpose 100.0% |
| loan purpose vehicle (n=2) | CER 1.4% · En 88.9% · amount – · purpose 100.0% | CER 8.1% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 1.4% · En 88.9% · amount – · purpose 100.0% | CER 1.4% · En 88.9% · amount – · purpose 100.0% |
| loan purpose wedding (n=2) | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% |

### real_speech

not locked yet

### negation

not locked yet

### test_new_speakers

| Metric | sravaani1 | sv1_D | sv1_E2 | sv1_E3 | sv1_E3_boost1 |
|---|---|---|---|---|---|
| all: clips | 1051 | 1051 | 1051 | 1051 | 1051 |
| all: cer_names_either | 31.9% | 4.0% | 4.1% | 4.6% | 5.1% |
| all: mer | 67.7% | 8.5% | 8.2% | 9.6% | 10.7% |
| all: english_latin | 61.8% | 97.0% | 96.3% | 95.7% | 95.4% |
| all: kannada_kept | 80.0% | 97.4% | 97.0% | 96.2% | 95.7% |
| all: kannada_word_accuracy | 56.4% | 88.9% | 89.4% | 87.9% | 87.7% |
| all: names | 48.7% | 92.3% | 87.8% | 86.2% | 83.7% |
| all: slot_amount | 37.8% | 93.2% | 96.0% | 97.3% | 97.3% |
| all: slot_loan_type | 80.2% | 99.1% | 99.1% | 99.1% | 99.1% |
| all: slot_loan_purpose | 62.1% | 95.5% | 94.7% | 92.4% | 90.9% |
| all: slot_yes_no | 39.3% | 100.0% | 100.0% | 100.0% | 100.0% |
| all: slot_want | 75.8% | 99.5% | 99.5% | 99.5% | 99.5% |
| all: slot_place | 54.9% | 93.0% | 95.8% | 91.5% | 85.9% |
| all: slot_phone | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| never_seen_customer: clips | 86 | 86 | 86 | 86 | 86 |
| never_seen_customer: cer_names_either | 30.8% | 9.9% | 8.2% | 8.5% | 9.5% |
| never_seen_customer: mer | 64.3% | 30.4% | 24.8% | 26.9% | 29.1% |
| never_seen_customer: english_latin | 71.0% | 87.2% | 88.5% | 87.2% | 85.1% |
| never_seen_customer: kannada_kept | 90.7% | 91.9% | 91.5% | 92.3% | 91.9% |
| never_seen_customer: kannada_word_accuracy | 77.3% | 76.9% | 75.7% | 78.1% | 78.1% |
| never_seen_customer: names | 52.8% | 91.5% | 89.8% | 88.1% | 85.2% |
| never_seen_customer: slot_amount | 52.6% | 89.5% | 89.5% | 94.7% | 94.7% |
| never_seen_customer: slot_loan_type | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| never_seen_customer: slot_loan_purpose | 61.5% | 88.5% | 88.5% | 88.5% | 88.5% |
| never_seen_customer: slot_yes_no | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| never_seen_customer: slot_want | 85.2% | 100.0% | 100.0% | 100.0% | 100.0% |
| never_seen_customer: slot_place | 54.8% | 92.9% | 92.9% | 90.5% | 88.1% |
| never_seen_customer: slot_phone | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| never_seen: clips | 101 | 101 | 101 | 101 | 101 |
| never_seen: cer_names_either | 30.4% | 9.2% | 7.6% | 8.0% | 8.9% |
| never_seen: mer | 61.3% | 27.0% | 21.9% | 23.8% | 25.8% |
| never_seen: english_latin | 68.0% | 88.4% | 89.3% | 88.0% | 85.8% |
| never_seen: kannada_kept | 90.3% | 92.3% | 92.0% | 92.6% | 92.3% |
| never_seen: kannada_word_accuracy | 72.7% | 78.1% | 78.1% | 80.1% | 80.1% |
| never_seen: names | 52.0% | 91.1% | 89.4% | 87.7% | 84.9% |
| never_seen: slot_amount | 50.0% | 90.0% | 90.0% | 95.0% | 95.0% |
| never_seen: slot_loan_type | 90.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| never_seen: slot_loan_purpose | 64.5% | 90.3% | 90.3% | 90.3% | 90.3% |
| never_seen: slot_yes_no | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| never_seen: slot_want | 80.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| never_seen: slot_place | 54.8% | 92.9% | 92.9% | 90.5% | 88.1% |
| never_seen: slot_phone | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| seen: clips | 950 | 950 | 950 | 950 | 950 |
| seen: cer_names_either | 32.1% | 3.3% | 3.5% | 4.1% | 4.6% |
| seen: mer | 68.5% | 6.1% | 6.3% | 7.7% | 8.6% |
| seen: english_latin | 61.4% | 97.5% | 96.8% | 96.2% | 96.0% |
| seen: kannada_kept | 78.0% | 98.4% | 98.0% | 96.9% | 96.4% |
| seen: kannada_word_accuracy | 53.3% | 91.0% | 91.6% | 89.4% | 89.1% |
| seen: names | 46.0% | 93.4% | 86.4% | 85.0% | 82.6% |
| seen: slot_amount | 33.3% | 94.4% | 98.2% | 98.2% | 98.2% |
| seen: slot_loan_type | 79.2% | 99.0% | 99.0% | 99.0% | 99.0% |
| seen: slot_loan_purpose | 61.4% | 97.0% | 96.0% | 93.1% | 91.1% |
| seen: slot_yes_no | 38.3% | 100.0% | 100.0% | 100.0% | 100.0% |
| seen: slot_want | 75.0% | 99.4% | 99.4% | 99.4% | 99.4% |
| seen: slot_place | 55.2% | 93.1% | 100.0% | 93.1% | 82.8% |
| seen: slot_phone | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| type_english: clips | 249 | 249 | 249 | 249 | 249 |
| type_english: cer_names_either | 49.6% | 0.8% | 1.6% | 1.9% | 2.0% |
| type_english: mer | 98.3% | 1.0% | 3.1% | 3.5% | 3.5% |
| type_english: english_latin | 35.9% | 99.0% | 96.9% | 96.5% | 96.5% |
| type_english: kannada_word_accuracy | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| type_english: slot_yes_no | 29.4% | 100.0% | 100.0% | 100.0% | 100.0% |
| type_mixed: clips | 778 | 778 | 778 | 778 | 778 |
| type_mixed: cer_names_either | 30.3% | 4.2% | 4.1% | 4.7% | 5.1% |
| type_mixed: mer | 62.7% | 8.7% | 8.2% | 9.8% | 10.9% |
| type_mixed: english_latin | 68.7% | 96.5% | 96.2% | 95.5% | 95.1% |
| type_mixed: kannada_kept | 80.2% | 98.0% | 97.8% | 97.0% | 96.6% |
| type_mixed: kannada_word_accuracy | 56.1% | 89.3% | 90.0% | 88.5% | 88.3% |
| type_mixed: names | 46.7% | 92.8% | 88.2% | 85.5% | 83.9% |
| type_mixed: slot_amount | 37.8% | 93.2% | 96.0% | 97.3% | 97.3% |
| type_mixed: slot_loan_type | 80.2% | 99.1% | 99.1% | 99.1% | 99.1% |
| type_mixed: slot_loan_purpose | 62.1% | 95.5% | 94.7% | 92.4% | 90.9% |
| type_mixed: slot_yes_no | 90.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| type_mixed: slot_want | 75.8% | 99.5% | 99.5% | 99.5% | 99.5% |
| type_mixed: slot_place | 56.6% | 94.3% | 94.3% | 90.6% | 84.9% |
| type_mixed: slot_phone | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| type_kannada: clips | 24 | 24 | 24 | 24 | 24 |
| type_kannada: cer_names_either | 32.2% | 10.4% | 11.8% | 11.9% | 15.9% |
| type_kannada: mer | 89.5% | 43.4% | 33.6% | 37.8% | 40.6% |
| type_kannada: kannada_kept | 74.6% | 78.2% | 72.7% | 70.9% | 67.3% |
| type_kannada: kannada_word_accuracy | 69.1% | 74.6% | 67.3% | 65.5% | 65.5% |
| type_kannada: names | 55.7% | 90.9% | 86.4% | 88.6% | 83.0% |
| type_kannada: slot_place | 50.0% | 88.9% | 100.0% | 94.4% | 88.9% |

By speaker:

| Speaker | sravaani1 | sv1_D | sv1_E2 | sv1_E3 | sv1_E3_boost1 |
|---|---|---|---|---|---|
| speaker spk03 (n=50) | CER 67.5% · En 46.6% · amount 0.0% · purpose – | CER 29.7% · En 89.2% · amount 0.0% · purpose – | CER 29.7% · En 87.4% · amount 0.0% · purpose – | CER 30.8% · En 87.0% · amount 0.0% · purpose – | CER 32.1% · En 85.2% · amount 0.0% · purpose – |
| speaker spk04 (n=1001) | CER 30.2% · En 62.7% · amount 38.4% · purpose 62.1% | CER 2.9% · En 97.5% · amount 94.5% · purpose 95.5% | CER 2.9% · En 96.9% · amount 97.3% · purpose 94.7% | CER 3.4% · En 96.3% · amount 98.6% · purpose 92.4% | CER 3.9% · En 96.0% · amount 98.6% · purpose 90.9% |

By gender:

| Gender | sravaani1 | sv1_D | sv1_E2 | sv1_E3 | sv1_E3_boost1 |
|---|---|---|---|---|---|
| gender F (n=50) | CER 67.5% · En 46.6% · amount 0.0% · purpose – | CER 29.7% · En 89.2% · amount 0.0% · purpose – | CER 29.7% · En 87.4% · amount 0.0% · purpose – | CER 30.8% · En 87.0% · amount 0.0% · purpose – | CER 32.1% · En 85.2% · amount 0.0% · purpose – |
| gender M (n=1001) | CER 30.2% · En 62.7% · amount 38.4% · purpose 62.1% | CER 2.9% · En 97.5% · amount 94.5% · purpose 95.5% | CER 2.9% · En 96.9% · amount 97.3% · purpose 94.7% | CER 3.4% · En 96.3% · amount 98.6% · purpose 92.4% | CER 3.9% · En 96.0% · amount 98.6% · purpose 90.9% |

By loan type:

| Loan type | sravaani1 | sv1_D | sv1_E2 | sv1_E3 | sv1_E3_boost1 |
|---|---|---|---|---|---|
| loan type business (n=23) | CER 19.0% · En 87.3% · amount – · purpose 42.9% | CER 2.2% · En 99.2% · amount – · purpose 85.7% | CER 2.2% · En 99.2% · amount – · purpose 85.7% | CER 2.5% · En 98.3% · amount – · purpose 85.7% | CER 3.1% · En 98.3% · amount – · purpose 85.7% |
| loan type education (n=9) | CER 31.6% · En 51.2% · amount – · purpose 80.0% | CER 3.4% · En 97.6% · amount – · purpose 100.0% | CER 3.9% · En 97.6% · amount – · purpose 100.0% | CER 4.8% · En 95.1% · amount – · purpose 80.0% | CER 7.3% · En 90.2% · amount – · purpose 80.0% |
| loan type home (n=28) | CER 16.0% · En 85.5% · amount – · purpose 66.7% | CER 2.4% · En 99.2% · amount – · purpose 100.0% | CER 3.6% · En 96.2% · amount – · purpose 100.0% | CER 4.2% · En 97.0% · amount – · purpose 100.0% | CER 4.3% · En 95.4% · amount – · purpose 100.0% |
| loan type personal (n=21) | CER 20.4% · En 91.5% · amount – · purpose 75.0% | CER 1.8% · En 98.9% · amount – · purpose 100.0% | CER 1.6% · En 98.9% · amount – · purpose 100.0% | CER 3.4% · En 100.0% · amount – · purpose 100.0% | CER 3.8% · En 98.9% · amount – · purpose 100.0% |
| loan type vehicle (n=25) | CER 15.5% · En 90.2% · amount – · purpose 88.9% | CER 1.4% · En 99.2% · amount – · purpose 100.0% | CER 1.4% · En 100.0% · amount – · purpose 100.0% | CER 1.8% · En 99.2% · amount – · purpose 88.9% | CER 2.1% · En 100.0% · amount – · purpose 100.0% |

By loan purpose:

| Loan purpose | sravaani1 | sv1_D | sv1_E2 | sv1_E3 | sv1_E3_boost1 |
|---|---|---|---|---|---|
| loan purpose business (n=23) | CER 30.2% · En 79.7% · amount 40.0% · purpose 60.9% | CER 3.3% · En 98.7% · amount 100.0% · purpose 95.7% | CER 4.3% · En 98.7% · amount 100.0% · purpose 95.7% | CER 4.0% · En 97.3% · amount 100.0% · purpose 95.7% | CER 4.2% · En 97.3% · amount 100.0% · purpose 95.7% |
| loan purpose business+renovation (n=5) | CER 27.4% · En 79.0% · amount – · purpose 0.0% | CER 5.0% · En 94.7% · amount – · purpose 80.0% | CER 7.0% · En 94.7% · amount – · purpose 80.0% | CER 7.0% · En 94.7% · amount – · purpose 80.0% | CER 9.4% · En 94.7% · amount – · purpose 80.0% |
| loan purpose debt (n=10) | CER 37.0% · En 78.6% · amount 0.0% · purpose 10.0% | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% | CER 3.9% · En 96.4% · amount 100.0% · purpose 100.0% | CER 3.7% · En 96.4% · amount 100.0% · purpose 100.0% | CER 4.8% · En 96.4% · amount 100.0% · purpose 80.0% |
| loan purpose education (n=20) | CER 28.1% · En 61.1% · amount 42.9% · purpose 60.0% | CER 0.1% · En 100.0% · amount 100.0% · purpose 100.0% | CER 0.7% · En 97.2% · amount 100.0% · purpose 100.0% | CER 1.6% · En 94.4% · amount 100.0% · purpose 90.0% | CER 1.9% · En 93.1% · amount 100.0% · purpose 90.0% |
| loan purpose education+home (n=1) | CER 34.4% · En 50.0% · amount – · purpose 0.0% | CER 26.9% · En 50.0% · amount – · purpose 0.0% | CER 19.4% · En 60.0% · amount – · purpose 0.0% | CER 14.4% · En 70.0% · amount – · purpose 0.0% | CER 18.8% · En 60.0% · amount – · purpose 0.0% |
| loan purpose home (n=20) | CER 13.5% · En 86.3% · amount 20.0% · purpose 90.0% | CER 3.0% · En 97.3% · amount 100.0% · purpose 95.0% | CER 5.3% · En 93.2% · amount 100.0% · purpose 90.0% | CER 3.4% · En 95.9% · amount 100.0% · purpose 95.0% | CER 3.6% · En 94.5% · amount 100.0% · purpose 90.0% |
| loan purpose home+renovation (n=9) | CER 25.3% · En 62.9% · amount 100.0% · purpose 11.1% | CER 4.5% · En 97.1% · amount 100.0% · purpose 88.9% | CER 3.0% · En 100.0% · amount 100.0% · purpose 100.0% | CER 3.2% · En 100.0% · amount 100.0% · purpose 100.0% | CER 3.2% · En 100.0% · amount 100.0% · purpose 100.0% |
| loan purpose medical (n=6) | CER 27.5% · En 70.0% · amount 0.0% · purpose 100.0% | CER 2.6% · En 96.7% · amount 100.0% · purpose 100.0% | CER 1.3% · En 96.7% · amount 100.0% · purpose 100.0% | CER 2.4% · En 93.3% · amount 100.0% · purpose 100.0% | CER 2.4% · En 93.3% · amount 100.0% · purpose 100.0% |
| loan purpose travel (n=10) | CER 16.1% · En 79.2% · amount 0.0% · purpose 60.0% | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% | CER 1.8% · En 91.7% · amount 100.0% · purpose 90.0% | CER 1.8% · En 95.8% · amount 100.0% · purpose 90.0% |
| loan purpose vehicle (n=24) | CER 11.8% · En 87.2% · amount – · purpose 87.5% | CER 2.5% · En 98.0% · amount – · purpose 95.8% | CER 2.6% · En 97.1% · amount – · purpose 91.7% | CER 3.8% · En 95.1% · amount – · purpose 87.5% | CER 4.7% · En 97.1% · amount – · purpose 91.7% |
| loan purpose wedding (n=4) | CER 5.3% · En 100.0% · amount 100.0% · purpose 75.0% | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% |

### dev_natural_kn (possibly seen by the base model: SraVaani-1.0 trained on IndicVoices)

| Metric | sravaani1 | sv1_D | sv1_E2 | sv1_E3 | sv1_E3_boost1 |
|---|---|---|---|---|---|
| all: clips | 584 | 584 | 584 | 584 | 584 |
| all: cer_names_either | 24.3% | 15.4% | 13.5% | 13.5% | 13.7% |
| all: mer | 70.4% | 49.3% | 44.8% | 44.9% | 45.0% |
| all: kannada_kept | 83.2% | 94.0% | 94.1% | 94.3% | 94.0% |
| all: kannada_word_accuracy | 40.1% | 54.4% | 58.6% | 58.5% | 58.4% |
| all: slot_amount | 50.0% | 50.0% | 100.0% | 100.0% | 100.0% |
| all: slot_loan_purpose | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| all: slot_yes_no | 63.6% | 90.9% | 95.5% | 95.5% | 86.4% |
| all: slot_want | 88.9% | 85.2% | 88.9% | 85.2% | 85.2% |
| all: slot_place | 71.4% | 71.4% | 85.7% | 85.7% | 85.7% |
| all: slot_phone | 0.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| never_seen_customer: clips | 447 | 447 | 447 | 447 | 447 |
| never_seen_customer: cer_names_either | 23.0% | 15.3% | 13.4% | 13.4% | 13.6% |
| never_seen_customer: mer | 69.3% | 50.3% | 46.0% | 46.0% | 46.1% |
| never_seen_customer: kannada_kept | 86.2% | 94.1% | 94.2% | 94.4% | 94.1% |
| never_seen_customer: kannada_word_accuracy | 41.2% | 53.5% | 57.6% | 57.4% | 57.3% |
| never_seen_customer: slot_amount | 50.0% | 50.0% | 100.0% | 100.0% | 100.0% |
| never_seen_customer: slot_loan_purpose | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| never_seen_customer: slot_yes_no | 75.0% | 91.7% | 100.0% | 100.0% | 91.7% |
| never_seen_customer: slot_want | 88.9% | 85.2% | 88.9% | 85.2% | 85.2% |
| never_seen_customer: slot_place | 71.4% | 71.4% | 85.7% | 85.7% | 85.7% |
| never_seen_customer: slot_phone | 0.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| never_seen: clips | 447 | 447 | 447 | 447 | 447 |
| never_seen: cer_names_either | 23.0% | 15.3% | 13.4% | 13.4% | 13.6% |
| never_seen: mer | 69.3% | 50.3% | 46.0% | 46.0% | 46.1% |
| never_seen: kannada_kept | 86.2% | 94.1% | 94.2% | 94.4% | 94.1% |
| never_seen: kannada_word_accuracy | 41.2% | 53.5% | 57.6% | 57.4% | 57.3% |
| never_seen: slot_amount | 50.0% | 50.0% | 100.0% | 100.0% | 100.0% |
| never_seen: slot_loan_purpose | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| never_seen: slot_yes_no | 75.0% | 91.7% | 100.0% | 100.0% | 91.7% |
| never_seen: slot_want | 88.9% | 85.2% | 88.9% | 85.2% | 85.2% |
| never_seen: slot_place | 71.4% | 71.4% | 85.7% | 85.7% | 85.7% |
| never_seen: slot_phone | 0.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| seen: clips | 137 | 137 | 137 | 137 | 137 |
| seen: cer_names_either | 80.4% | 19.6% | 15.3% | 16.6% | 17.6% |
| seen: mer | 96.1% | 25.8% | 19.7% | 19.7% | 20.8% |
| seen: kannada_kept | 19.1% | 91.6% | 92.1% | 91.6% | 91.6% |
| seen: kannada_word_accuracy | 15.7% | 76.4% | 82.0% | 83.2% | 82.0% |
| seen: slot_yes_no | 50.0% | 90.0% | 90.0% | 90.0% | 80.0% |
| type_english: clips | 0 | 0 | 0 | 0 | 0 |
| type_mixed: clips | 0 | 0 | 0 | 0 | 0 |
| type_kannada: clips | 584 | 584 | 584 | 584 | 584 |
| type_kannada: cer_names_either | 24.3% | 15.4% | 13.5% | 13.5% | 13.7% |
| type_kannada: mer | 70.4% | 49.3% | 44.8% | 44.9% | 45.0% |
| type_kannada: kannada_kept | 83.2% | 94.0% | 94.1% | 94.3% | 94.0% |
| type_kannada: kannada_word_accuracy | 40.1% | 54.4% | 58.6% | 58.5% | 58.4% |
| type_kannada: slot_amount | 50.0% | 50.0% | 100.0% | 100.0% | 100.0% |
| type_kannada: slot_loan_purpose | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| type_kannada: slot_yes_no | 63.6% | 90.9% | 95.5% | 95.5% | 86.4% |
| type_kannada: slot_want | 88.9% | 85.2% | 88.9% | 85.2% | 85.2% |
| type_kannada: slot_place | 71.4% | 71.4% | 85.7% | 85.7% | 85.7% |
| type_kannada: slot_phone | 0.0% | 100.0% | 100.0% | 100.0% | 100.0% |

By speaker:

| Speaker | sravaani1 | sv1_D | sv1_E2 | sv1_E3 | sv1_E3_boost1 |
|---|---|---|---|---|---|
| speaker ivkn_S4256600300336950 (n=5) | CER 12.0% · En – · amount – · purpose – | CER 5.9% · En – · amount – · purpose – | CER 5.3% · En – · amount – · purpose – | CER 5.7% · En – · amount – · purpose – | CER 5.9% · En – · amount – · purpose – |
| speaker ivkn_S4256603800333026 (n=3) | CER 14.6% · En – · amount – · purpose 100.0% | CER 8.0% · En – · amount – · purpose 100.0% | CER 5.6% · En – · amount – · purpose 100.0% | CER 4.5% · En – · amount – · purpose 100.0% | CER 4.5% · En – · amount – · purpose 100.0% |
| speaker ivkn_S4256622000332942 (n=5) | CER 24.7% · En – · amount – · purpose – | CER 11.7% · En – · amount – · purpose – | CER 6.2% · En – · amount – · purpose – | CER 8.0% · En – · amount – · purpose – | CER 9.3% · En – · amount – · purpose – |
| speaker ivkn_S4256629600332250 (n=5) | CER 80.7% · En – · amount – · purpose – | CER 19.4% · En – · amount – · purpose – | CER 19.4% · En – · amount – · purpose – | CER 19.4% · En – · amount – · purpose – | CER 19.4% · En – · amount – · purpose – |
| speaker ivkn_S4256633200334302 (n=5) | CER 23.3% · En – · amount – · purpose – | CER 13.3% · En – · amount – · purpose – | CER 11.7% · En – · amount – · purpose – | CER 11.7% · En – · amount – · purpose – | CER 11.7% · En – · amount – · purpose – |
| speaker ivkn_S4256637400333990 (n=5) | CER 15.4% · En – · amount – · purpose – | CER 12.0% · En – · amount – · purpose – | CER 10.4% · En – · amount – · purpose – | CER 10.0% · En – · amount – · purpose – | CER 9.7% · En – · amount – · purpose – |
| speaker ivkn_S4256637900333284 (n=5) | CER 24.7% · En – · amount – · purpose – | CER 25.9% · En – · amount – · purpose – | CER 24.1% · En – · amount – · purpose – | CER 26.6% · En – · amount – · purpose – | CER 26.6% · En – · amount – · purpose – |
| speaker ivkn_S4256676900332115 (n=5) | CER 25.2% · En – · amount – · purpose – | CER 23.8% · En – · amount – · purpose – | CER 21.0% · En – · amount – · purpose – | CER 22.4% · En – · amount – · purpose – | CER 22.4% · En – · amount – · purpose – |
| speaker ivkn_S4257129200341329 (n=5) | CER 20.3% · En – · amount – · purpose – | CER 22.8% · En – · amount – · purpose – | CER 17.8% · En – · amount – · purpose – | CER 17.8% · En – · amount – · purpose – | CER 16.8% · En – · amount – · purpose – |
| speaker ivkn_S4257136000309998 (n=5) | CER 12.3% · En – · amount – · purpose – | CER 3.5% · En – · amount – · purpose – | CER 3.5% · En – · amount – · purpose – | CER 5.3% · En – · amount – · purpose – | CER 5.3% · En – · amount – · purpose – |
| speaker ivkn_S4257145400309821 (n=5) | CER 44.9% · En – · amount – · purpose – | CER 2.0% · En – · amount – · purpose – | CER 8.2% · En – · amount – · purpose – | CER 8.2% · En – · amount – · purpose – | CER 8.2% · En – · amount – · purpose – |
| speaker ivkn_S4257148100309290 (n=5) | CER 44.9% · En – · amount – · purpose – | CER 39.7% · En – · amount – · purpose – | CER 35.3% · En – · amount – · purpose – | CER 38.5% · En – · amount – · purpose – | CER 38.5% · En – · amount – · purpose – |
| speaker ivkn_S4257172100341298 (n=5) | CER 22.8% · En – · amount – · purpose – | CER 11.9% · En – · amount – · purpose – | CER 14.4% · En – · amount – · purpose – | CER 13.0% · En – · amount – · purpose – | CER 13.0% · En – · amount – · purpose – |
| speaker ivkn_S4257209900306872 (n=5) | CER 23.4% · En – · amount – · purpose – | CER 14.8% · En – · amount – · purpose – | CER 11.4% · En – · amount – · purpose – | CER 11.1% · En – · amount – · purpose – | CER 11.1% · En – · amount – · purpose – |
| speaker ivkn_S4257213400302218 (n=5) | CER 25.1% · En – · amount – · purpose – | CER 18.9% · En – · amount – · purpose – | CER 16.2% · En – · amount – · purpose – | CER 16.7% · En – · amount – · purpose – | CER 16.7% · En – · amount – · purpose – |
| speaker ivkn_S4257283400302379 (n=5) | CER 29.4% · En – · amount – · purpose – | CER 18.8% · En – · amount – · purpose – | CER 13.1% · En – · amount – · purpose – | CER 13.5% · En – · amount – · purpose – | CER 13.5% · En – · amount – · purpose – |
| speaker ivkn_S4257409300339416 (n=5) | CER 16.5% · En – · amount – · purpose – | CER 13.5% · En – · amount – · purpose – | CER 11.1% · En – · amount – · purpose – | CER 10.4% · En – · amount – · purpose – | CER 10.4% · En – · amount – · purpose – |
| speaker ivkn_S4257450900339486 (n=4) | CER 26.8% · En – · amount – · purpose – | CER 16.0% · En – · amount – · purpose – | CER 12.0% · En – · amount – · purpose – | CER 10.8% · En – · amount – · purpose – | CER 10.8% · En – · amount – · purpose – |
| speaker ivkn_S4257609100370919 (n=5) | CER 44.5% · En – · amount – · purpose – | CER 20.8% · En – · amount – · purpose – | CER 14.8% · En – · amount – · purpose – | CER 12.9% · En – · amount – · purpose – | CER 12.9% · En – · amount – · purpose – |
| speaker ivkn_S4257620200370371 (n=5) | CER 25.7% · En – · amount – · purpose – | CER 18.4% · En – · amount – · purpose – | CER 24.6% · En – · amount – · purpose – | CER 21.2% · En – · amount – · purpose – | CER 21.2% · En – · amount – · purpose – |
| speaker ivkn_S4257682900370662 (n=5) | CER 100.0% · En – · amount – · purpose – | CER 66.7% · En – · amount – · purpose – | CER 52.4% · En – · amount – · purpose – | CER 66.7% · En – · amount – · purpose – | CER 66.7% · En – · amount – · purpose – |
| speaker ivkn_S4257719400395699 (n=5) | CER 16.1% · En – · amount – · purpose – | CER 10.8% · En – · amount – · purpose – | CER 7.3% · En – · amount – · purpose – | CER 7.9% · En – · amount – · purpose – | CER 7.9% · En – · amount – · purpose – |
| speaker ivkn_S4257726700395404 (n=5) | CER 18.8% · En – · amount – · purpose – | CER 7.8% · En – · amount – · purpose – | CER 5.5% · En – · amount – · purpose – | CER 6.2% · En – · amount – · purpose – | CER 6.2% · En – · amount – · purpose – |
| speaker ivkn_S4257754500395112 (n=5) | CER 28.0% · En – · amount – · purpose – | CER 15.7% · En – · amount – · purpose – | CER 14.9% · En – · amount – · purpose – | CER 15.1% · En – · amount – · purpose – | CER 14.3% · En – · amount – · purpose – |
| speaker ivkn_S4257760600366514 (n=5) | CER 14.6% · En – · amount – · purpose – | CER 5.8% · En – · amount – · purpose – | CER 6.4% · En – · amount – · purpose – | CER 5.6% · En – · amount – · purpose – | CER 5.6% · En – · amount – · purpose – |
| speaker ivkn_S4257772500366070 (n=5) | CER 53.5% · En – · amount – · purpose – | CER 50.7% · En – · amount – · purpose – | CER 38.9% · En – · amount – · purpose – | CER 40.3% · En – · amount – · purpose – | CER 40.3% · En – · amount – · purpose – |
| speaker ivkn_S4257798500366809 (n=5) | CER 51.6% · En – · amount – · purpose – | CER 36.3% · En – · amount – · purpose – | CER 35.5% · En – · amount – · purpose – | CER 31.4% · En – · amount – · purpose – | CER 31.4% · En – · amount – · purpose – |
| speaker ivkn_S4257849700343268 (n=5) | CER 63.3% · En – · amount – · purpose – | CER 24.5% · En – · amount – · purpose – | CER 24.5% · En – · amount – · purpose – | CER 26.5% · En – · amount – · purpose – | CER 26.5% · En – · amount – · purpose – |
| speaker ivkn_S4257856600343965 (n=5) | CER 17.6% · En – · amount – · purpose – | CER 8.9% · En – · amount – · purpose – | CER 7.7% · En – · amount – · purpose – | CER 6.5% · En – · amount – · purpose – | CER 6.5% · En – · amount – · purpose – |
| speaker ivkn_S4257924700389845 (n=5) | CER 18.9% · En – · amount – · purpose – | CER 10.0% · En – · amount – · purpose – | CER 9.3% · En – · amount – · purpose – | CER 9.6% · En – · amount – · purpose – | CER 9.6% · En – · amount – · purpose – |
| speaker ivkn_S4257929200300396 (n=5) | CER 39.7% · En – · amount – · purpose – | CER 21.7% · En – · amount – · purpose – | CER 19.6% · En – · amount – · purpose – | CER 21.7% · En – · amount – · purpose – | CER 23.9% · En – · amount – · purpose – |
| speaker ivkn_S4257959700375048 (n=5) | CER 53.6% · En – · amount – · purpose – | CER 35.7% · En – · amount – · purpose – | CER 17.9% · En – · amount – · purpose – | CER 32.1% · En – · amount – · purpose – | CER 32.1% · En – · amount – · purpose – |
| speaker ivkn_S4257963100389615 (n=5) | CER 27.1% · En – · amount – · purpose – | CER 12.7% · En – · amount – · purpose – | CER 11.6% · En – · amount – · purpose – | CER 12.2% · En – · amount – · purpose – | CER 12.2% · En – · amount – · purpose – |
| speaker ivkn_S4258024900315409 (n=4) | CER 14.9% · En – · amount – · purpose – | CER 15.0% · En – · amount – · purpose – | CER 12.8% · En – · amount – · purpose – | CER 11.7% · En – · amount – · purpose – | CER 11.7% · En – · amount – · purpose – |
| speaker ivkn_S4258084700394498 (n=5) | CER 61.7% · En – · amount – · purpose – | CER 33.3% · En – · amount – · purpose – | CER 25.0% · En – · amount – · purpose – | CER 31.7% · En – · amount – · purpose – | CER 31.7% · En – · amount – · purpose – |
| speaker ivkn_S4258106300327915 (n=5) | CER 18.1% · En – · amount – · purpose – | CER 10.3% · En – · amount – · purpose – | CER 7.5% · En – · amount – · purpose – | CER 7.8% · En – · amount – · purpose – | CER 8.2% · En – · amount – · purpose – |
| speaker ivkn_S4258125600368074 (n=3) | CER 14.8% · En – · amount – · purpose – | CER 20.4% · En – · amount – · purpose – | CER 5.6% · En – · amount – · purpose – | CER 3.7% · En – · amount – · purpose – | CER 3.7% · En – · amount – · purpose – |
| speaker ivkn_S4258342600341524 (n=5) | CER 17.0% · En – · amount – · purpose – | CER 11.6% · En – · amount – · purpose – | CER 9.4% · En – · amount – · purpose – | CER 9.7% · En – · amount – · purpose – | CER 10.1% · En – · amount – · purpose – |
| speaker ivkn_S4258374000341621 (n=5) | CER 29.6% · En – · amount – · purpose – | CER 21.3% · En – · amount – · purpose – | CER 19.6% · En – · amount – · purpose – | CER 21.1% · En – · amount – · purpose – | CER 21.1% · En – · amount – · purpose – |
| speaker ivkn_S4258547300391243 (n=5) | CER 37.1% · En – · amount – · purpose – | CER 28.2% · En – · amount – · purpose – | CER 25.0% · En – · amount – · purpose – | CER 25.8% · En – · amount – · purpose – | CER 31.1% · En – · amount – · purpose – |
| speaker ivkn_S4258555800391319 (n=5) | CER 55.6% · En – · amount – · purpose – | CER 32.2% · En – · amount – · purpose – | CER 32.2% · En – · amount – · purpose – | CER 27.8% · En – · amount – · purpose – | CER 31.1% · En – · amount – · purpose – |
| speaker ivkn_S4258606200387058 (n=5) | CER 16.4% · En – · amount – · purpose – | CER 13.3% · En – · amount – · purpose – | CER 11.4% · En – · amount – · purpose – | CER 11.2% · En – · amount – · purpose – | CER 11.2% · En – · amount – · purpose – |
| speaker ivkn_S4258621200387400 (n=5) | CER 26.6% · En – · amount – · purpose – | CER 20.6% · En – · amount – · purpose – | CER 16.9% · En – · amount – · purpose – | CER 19.6% · En – · amount – · purpose – | CER 19.6% · En – · amount – · purpose – |
| speaker ivkn_S4258647400381122 (n=5) | CER 92.9% · En – · amount – · purpose – | CER 14.3% · En – · amount – · purpose – | CER 14.3% · En – · amount – · purpose – | CER 14.3% · En – · amount – · purpose – | CER 14.3% · En – · amount – · purpose – |
| speaker ivkn_S4258650100381198 (n=5) | CER 40.6% · En – · amount – · purpose – | CER 27.6% · En – · amount – · purpose – | CER 20.3% · En – · amount – · purpose – | CER 22.9% · En – · amount – · purpose – | CER 22.9% · En – · amount – · purpose – |
| speaker ivkn_S4258661200381336 (n=5) | CER 52.5% · En – · amount – · purpose – | CER 17.5% · En – · amount – · purpose – | CER 15.0% · En – · amount – · purpose – | CER 15.0% · En – · amount – · purpose – | CER 15.0% · En – · amount – · purpose – |
| speaker ivkn_S4258698700372224 (n=5) | CER 23.2% · En – · amount – · purpose – | CER 25.8% · En – · amount – · purpose – | CER 17.9% · En – · amount – · purpose – | CER 17.4% · En – · amount – · purpose – | CER 17.4% · En – · amount – · purpose – |
| speaker ivkn_S4258793000391923 (n=5) | CER 12.8% · En – · amount – · purpose – | CER 8.8% · En – · amount – · purpose – | CER 9.3% · En – · amount – · purpose – | CER 8.8% · En – · amount – · purpose – | CER 8.8% · En – · amount – · purpose – |
| speaker ivkn_S4258836000308705 (n=5) | CER 14.6% · En – · amount – · purpose – | CER 9.2% · En – · amount – · purpose – | CER 7.0% · En – · amount – · purpose – | CER 7.6% · En – · amount – · purpose – | CER 7.6% · En – · amount – · purpose – |
| speaker ivkn_S4258886000308733 (n=5) | CER 32.8% · En – · amount – · purpose – | CER 10.8% · En – · amount – · purpose – | CER 11.8% · En – · amount – · purpose – | CER 10.2% · En – · amount – · purpose – | CER 10.2% · En – · amount – · purpose – |
| speaker ivkn_S4258900500317291 (n=5) | CER 26.0% · En – · amount – · purpose – | CER 17.5% · En – · amount – · purpose – | CER 15.5% · En – · amount – · purpose – | CER 14.1% · En – · amount – · purpose – | CER 14.1% · En – · amount – · purpose – |
| speaker ivkn_S4258902900326756 (n=5) | CER 62.0% · En – · amount – · purpose – | CER 33.7% · En – · amount – · purpose – | CER 34.8% · En – · amount – · purpose – | CER 35.9% · En – · amount – · purpose – | CER 32.6% · En – · amount – · purpose – |
| speaker ivkn_S4258947700317480 (n=5) | CER 37.2% · En – · amount – · purpose – | CER 25.6% · En – · amount – · purpose – | CER 20.7% · En – · amount – · purpose – | CER 20.7% · En – · amount – · purpose – | CER 21.9% · En – · amount – · purpose – |
| speaker ivkn_S4258956900317775 (n=5) | CER 78.6% · En – · amount – · purpose – | CER 28.6% · En – · amount – · purpose – | CER 28.6% · En – · amount – · purpose – | CER 28.6% · En – · amount – · purpose – | CER 14.3% · En – · amount – · purpose – |
| speaker ivkn_S4259018500391227 (n=5) | CER 34.7% · En – · amount – · purpose – | CER 23.1% · En – · amount – · purpose – | CER 18.1% · En – · amount – · purpose – | CER 17.3% · En – · amount – · purpose – | CER 17.3% · En – · amount – · purpose – |
| speaker ivkn_S4259032600390668 (n=5) | CER 87.7% · En – · amount – · purpose – | CER 41.1% · En – · amount – · purpose – | CER 34.2% · En – · amount – · purpose – | CER 37.0% · En – · amount – · purpose – | CER 37.0% · En – · amount – · purpose – |
| speaker ivkn_S4259033100318085 (n=5) | CER 20.3% · En – · amount – · purpose 100.0% | CER 12.8% · En – · amount – · purpose 100.0% | CER 11.5% · En – · amount – · purpose 100.0% | CER 14.5% · En – · amount – · purpose 100.0% | CER 14.5% · En – · amount – · purpose 100.0% |
| speaker ivkn_S4259041600391495 (n=5) | CER 41.9% · En – · amount – · purpose – | CER 17.7% · En – · amount – · purpose – | CER 11.3% · En – · amount – · purpose – | CER 12.9% · En – · amount – · purpose – | CER 16.1% · En – · amount – · purpose – |
| speaker ivkn_S4259047000308813 (n=4) | CER 20.1% · En – · amount – · purpose – | CER 11.4% · En – · amount – · purpose – | CER 8.2% · En – · amount – · purpose – | CER 9.1% · En – · amount – · purpose – | CER 9.1% · En – · amount – · purpose – |
| speaker ivkn_S4259049000391974 (n=5) | CER 39.4% · En – · amount – · purpose – | CER 9.1% · En – · amount – · purpose – | CER 9.1% · En – · amount – · purpose – | CER 9.1% · En – · amount – · purpose – | CER 9.1% · En – · amount – · purpose – |
| speaker ivkn_S4259049100391450 (n=5) | CER 12.9% · En – · amount – · purpose – | CER 8.4% · En – · amount – · purpose – | CER 5.9% · En – · amount – · purpose – | CER 6.1% · En – · amount – · purpose – | CER 6.1% · En – · amount – · purpose – |
| speaker ivkn_S4259052800392395 (n=4) | CER 56.7% · En – · amount – · purpose – | CER 23.9% · En – · amount – · purpose – | CER 20.9% · En – · amount – · purpose – | CER 25.4% · En – · amount – · purpose – | CER 25.4% · En – · amount – · purpose – |
| speaker ivkn_S4259061900318735 (n=5) | CER 42.4% · En – · amount – · purpose – | CER 33.0% · En – · amount – · purpose – | CER 35.4% · En – · amount – · purpose – | CER 34.9% · En – · amount – · purpose – | CER 34.9% · En – · amount – · purpose – |
| speaker ivkn_S4259090500326318 (n=5) | CER 20.0% · En – · amount – · purpose – | CER 8.9% · En – · amount – · purpose – | CER 11.8% · En – · amount – · purpose – | CER 12.0% · En – · amount – · purpose – | CER 12.0% · En – · amount – · purpose – |
| speaker ivkn_S4259115700361112 (n=5) | CER 95.7% · En – · amount – · purpose – | CER 8.7% · En – · amount – · purpose – | CER 0.0% · En – · amount – · purpose – | CER 0.0% · En – · amount – · purpose – | CER 0.0% · En – · amount – · purpose – |
| speaker ivkn_S4259129600313892 (n=5) | CER 16.0% · En – · amount – · purpose – | CER 9.4% · En – · amount – · purpose – | CER 7.5% · En – · amount – · purpose – | CER 8.0% · En – · amount – · purpose – | CER 8.0% · En – · amount – · purpose – |
| speaker ivkn_S4259155600396635 (n=5) | CER 44.6% · En – · amount – · purpose – | CER 12.3% · En – · amount – · purpose – | CER 7.7% · En – · amount – · purpose – | CER 12.3% · En – · amount – · purpose – | CER 12.3% · En – · amount – · purpose – |
| speaker ivkn_S4259247400360802 (n=5) | CER 89.5% · En – · amount – · purpose – | CER 23.7% · En – · amount – · purpose – | CER 23.7% · En – · amount – · purpose – | CER 15.8% · En – · amount – · purpose – | CER 15.8% · En – · amount – · purpose – |
| speaker ivkn_S4259338500371363 (n=5) | CER 63.9% · En – · amount – · purpose – | CER 36.1% · En – · amount – · purpose – | CER 33.3% · En – · amount – · purpose – | CER 41.7% · En – · amount – · purpose – | CER 36.1% · En – · amount – · purpose – |
| speaker ivkn_S4259361300355202 (n=3) | CER 62.5% · En – · amount – · purpose – | CER 25.0% · En – · amount – · purpose – | CER 0.0% · En – · amount – · purpose – | CER 0.0% · En – · amount – · purpose – | CER 0.0% · En – · amount – · purpose – |
| speaker ivkn_S4259371000305551 (n=5) | CER 44.7% · En – · amount – · purpose – | CER 18.4% · En – · amount – · purpose – | CER 16.5% · En – · amount – · purpose – | CER 18.4% · En – · amount – · purpose – | CER 18.4% · En – · amount – · purpose – |
| speaker ivkn_S4259371500305228 (n=5) | CER 14.6% · En – · amount – · purpose – | CER 7.1% · En – · amount – · purpose – | CER 6.4% · En – · amount – · purpose – | CER 5.3% · En – · amount – · purpose – | CER 5.3% · En – · amount – · purpose – |
| speaker ivkn_S4259381000358077 (n=5) | CER 81.2% · En – · amount – · purpose – | CER 25.0% · En – · amount – · purpose – | CER 25.0% · En – · amount – · purpose – | CER 25.0% · En – · amount – · purpose – | CER 37.5% · En – · amount – · purpose – |
| speaker ivkn_S4259400200370392 (n=5) | CER 14.1% · En – · amount – · purpose – | CER 5.9% · En – · amount – · purpose – | CER 5.9% · En – · amount – · purpose – | CER 5.9% · En – · amount – · purpose – | CER 5.9% · En – · amount – · purpose – |
| speaker ivkn_S4259400700385599 (n=5) | CER 15.5% · En – · amount – · purpose – | CER 8.4% · En – · amount – · purpose – | CER 8.1% · En – · amount – · purpose – | CER 9.0% · En – · amount – · purpose – | CER 9.0% · En – · amount – · purpose – |
| speaker ivkn_S4259415300385436 (n=5) | CER 89.7% · En – · amount – · purpose – | CER 3.5% · En – · amount – · purpose – | CER 0.0% · En – · amount – · purpose – | CER 0.0% · En – · amount – · purpose – | CER 0.0% · En – · amount – · purpose – |
| speaker ivkn_S4259424900384679 (n=5) | CER 34.6% · En – · amount – · purpose – | CER 17.3% · En – · amount – · purpose – | CER 17.3% · En – · amount – · purpose – | CER 17.3% · En – · amount – · purpose – | CER 17.3% · En – · amount – · purpose – |
| speaker ivkn_S4259426600318779 (n=5) | CER 24.1% · En – · amount – · purpose 100.0% | CER 13.2% · En – · amount – · purpose 100.0% | CER 12.0% · En – · amount – · purpose 100.0% | CER 12.7% · En – · amount – · purpose 100.0% | CER 12.7% · En – · amount – · purpose 100.0% |
| speaker ivkn_S4259439100337230 (n=5) | CER 21.0% · En – · amount – · purpose – | CER 13.5% · En – · amount – · purpose – | CER 14.4% · En – · amount – · purpose – | CER 15.7% · En – · amount – · purpose – | CER 15.7% · En – · amount – · purpose – |
| speaker ivkn_S4259441400371404 (n=5) | CER 36.1% · En – · amount – · purpose – | CER 27.8% · En – · amount – · purpose – | CER 20.7% · En – · amount – · purpose – | CER 18.9% · En – · amount – · purpose – | CER 24.9% · En – · amount – · purpose – |
| speaker ivkn_S4259441800349910 (n=5) | CER 21.3% · En – · amount – · purpose – | CER 10.9% · En – · amount – · purpose – | CER 9.8% · En – · amount – · purpose – | CER 10.0% · En – · amount – · purpose – | CER 10.0% · En – · amount – · purpose – |
| speaker ivkn_S4259454400318370 (n=5) | CER 69.2% · En – · amount – · purpose – | CER 15.4% · En – · amount – · purpose – | CER 10.3% · En – · amount – · purpose – | CER 10.3% · En – · amount – · purpose – | CER 10.3% · En – · amount – · purpose – |
| speaker ivkn_S4259458300348186 (n=5) | CER 31.0% · En – · amount – · purpose – | CER 28.4% · En – · amount – · purpose – | CER 25.5% · En – · amount – · purpose – | CER 24.7% · En – · amount – · purpose – | CER 24.7% · En – · amount – · purpose – |
| speaker ivkn_S4259466800384382 (n=5) | CER 29.7% · En – · amount – · purpose – | CER 14.4% · En – · amount – · purpose – | CER 7.6% · En – · amount – · purpose – | CER 5.9% · En – · amount – · purpose – | CER 5.9% · En – · amount – · purpose – |
| speaker ivkn_S4259467300348744 (n=5) | CER 51.0% · En – · amount – · purpose – | CER 34.1% · En – · amount – · purpose – | CER 37.5% · En – · amount – · purpose – | CER 38.5% · En – · amount – · purpose – | CER 38.5% · En – · amount – · purpose – |
| speaker ivkn_S4259468100384598 (n=5) | CER 12.4% · En – · amount – · purpose – | CER 13.0% · En – · amount – · purpose – | CER 12.7% · En – · amount – · purpose – | CER 12.1% · En – · amount – · purpose – | CER 12.1% · En – · amount – · purpose – |
| speaker ivkn_S4259477500384498 (n=5) | CER 100.0% · En – · amount – · purpose – | CER 81.2% · En – · amount – · purpose – | CER 106.2% · En – · amount – · purpose – | CER 106.2% · En – · amount – · purpose – | CER 106.2% · En – · amount – · purpose – |
| speaker ivkn_S4259489200373394 (n=5) | CER 45.6% · En – · amount – · purpose – | CER 53.3% · En – · amount – · purpose – | CER 19.6% · En – · amount – · purpose – | CER 18.5% · En – · amount – · purpose – | CER 19.6% · En – · amount – · purpose – |
| speaker ivkn_S4259494300384044 (n=5) | CER 21.5% · En – · amount – · purpose – | CER 10.4% · En – · amount – · purpose – | CER 12.3% · En – · amount – · purpose – | CER 12.3% · En – · amount – · purpose – | CER 13.5% · En – · amount – · purpose – |
| speaker ivkn_S4259540300333649 (n=5) | CER 81.5% · En – · amount – · purpose – | CER 25.9% · En – · amount – · purpose – | CER 25.9% · En – · amount – · purpose – | CER 25.9% · En – · amount – · purpose – | CER 25.9% · En – · amount – · purpose – |
| speaker ivkn_S4259611600394516 (n=5) | CER 68.7% · En – · amount 100.0% · purpose – | CER 35.8% · En – · amount 0.0% · purpose – | CER 17.9% · En – · amount 100.0% · purpose – | CER 17.9% · En – · amount 100.0% · purpose – | CER 17.9% · En – · amount 100.0% · purpose – |
| speaker ivkn_S4259664500314775 (n=5) | CER 59.7% · En – · amount – · purpose – | CER 42.3% · En – · amount – · purpose – | CER 48.8% · En – · amount – · purpose – | CER 47.8% · En – · amount – · purpose – | CER 49.8% · En – · amount – · purpose – |
| speaker ivkn_S4259765600392883 (n=3) | CER 41.3% · En – · amount – · purpose – | CER 41.3% · En – · amount – · purpose – | CER 23.9% · En – · amount – · purpose – | CER 22.8% · En – · amount – · purpose – | CER 22.8% · En – · amount – · purpose – |
| speaker ivkn_S4259792300392538 (n=5) | CER 32.1% · En – · amount – · purpose – | CER 19.4% · En – · amount – · purpose – | CER 12.8% · En – · amount – · purpose – | CER 15.2% · En – · amount – · purpose – | CER 15.2% · En – · amount – · purpose – |
| speaker ivkn_S4259816200396591 (n=5) | CER 55.2% · En – · amount – · purpose – | CER 55.2% · En – · amount – · purpose – | CER 47.6% · En – · amount – · purpose – | CER 52.4% · En – · amount – · purpose – | CER 53.3% · En – · amount – · purpose – |
| speaker ivkn_S4259832200390832 (n=5) | CER 63.5% · En – · amount – · purpose – | CER 40.5% · En – · amount – · purpose – | CER 33.8% · En – · amount – · purpose – | CER 25.7% · En – · amount – · purpose – | CER 44.6% · En – · amount – · purpose – |
| speaker ivkn_S4259849600330691 (n=4) | CER 25.0% · En – · amount – · purpose – | CER 22.1% · En – · amount – · purpose – | CER 19.2% · En – · amount – · purpose – | CER 15.9% · En – · amount – · purpose – | CER 15.9% · En – · amount – · purpose – |
| speaker ivkn_S4259855400343074 (n=5) | CER 41.2% · En – · amount – · purpose – | CER 28.2% · En – · amount – · purpose – | CER 18.3% · En – · amount – · purpose – | CER 18.3% · En – · amount – · purpose – | CER 18.3% · En – · amount – · purpose – |
| speaker ivkn_S4259861500340756 (n=4) | CER 21.8% · En – · amount – · purpose – | CER 18.1% · En – · amount – · purpose – | CER 19.6% · En – · amount – · purpose – | CER 18.1% · En – · amount – · purpose – | CER 18.1% · En – · amount – · purpose – |
| speaker ivkn_S4259868600366186 (n=5) | CER 13.3% · En – · amount – · purpose 100.0% | CER 11.0% · En – · amount – · purpose 100.0% | CER 8.2% · En – · amount – · purpose 100.0% | CER 10.5% · En – · amount – · purpose 100.0% | CER 11.5% · En – · amount – · purpose 100.0% |
| speaker ivkn_S4259870200330284 (n=3) | CER 17.5% · En – · amount – · purpose – | CER 4.8% · En – · amount – · purpose – | CER 9.5% · En – · amount – · purpose – | CER 6.3% · En – · amount – · purpose – | CER 6.3% · En – · amount – · purpose – |
| speaker ivkn_S4259880200390753 (n=5) | CER 14.0% · En – · amount – · purpose – | CER 9.9% · En – · amount – · purpose – | CER 11.8% · En – · amount – · purpose – | CER 11.8% · En – · amount – · purpose – | CER 11.8% · En – · amount – · purpose – |
| speaker ivkn_S4259882900330644 (n=5) | CER 46.5% · En – · amount – · purpose – | CER 27.3% · En – · amount – · purpose – | CER 24.2% · En – · amount – · purpose – | CER 18.2% · En – · amount – · purpose – | CER 16.2% · En – · amount – · purpose – |
| speaker ivkn_S4259887400380329 (n=5) | CER 15.4% · En – · amount – · purpose – | CER 11.8% · En – · amount – · purpose – | CER 11.8% · En – · amount – · purpose – | CER 10.3% · En – · amount – · purpose – | CER 10.3% · En – · amount – · purpose – |
| speaker ivkn_S4259922800351471 (n=5) | CER 15.2% · En – · amount – · purpose – | CER 13.2% · En – · amount – · purpose – | CER 11.9% · En – · amount – · purpose – | CER 9.8% · En – · amount – · purpose – | CER 9.8% · En – · amount – · purpose – |
| speaker ivkn_S4259945800351941 (n=5) | CER 3.7% · En – · amount – · purpose – | CER 3.4% · En – · amount – · purpose – | CER 3.1% · En – · amount – · purpose – | CER 1.8% · En – · amount – · purpose – | CER 1.8% · En – · amount – · purpose – |

By loan purpose:

| Loan purpose | sravaani1 | sv1_D | sv1_E2 | sv1_E3 | sv1_E3_boost1 |
|---|---|---|---|---|---|
| loan purpose education (n=1) | CER 10.6% · En – · amount – · purpose 100.0% | CER 15.3% · En – · amount – · purpose 100.0% | CER 7.1% · En – · amount – · purpose 100.0% | CER 7.1% · En – · amount – · purpose 100.0% | CER 7.1% · En – · amount – · purpose 100.0% |
| loan purpose medical (n=1) | CER 18.4% · En – · amount – · purpose 100.0% | CER 13.8% · En – · amount – · purpose 100.0% | CER 9.2% · En – · amount – · purpose 100.0% | CER 14.7% · En – · amount – · purpose 100.0% | CER 14.7% · En – · amount – · purpose 100.0% |
| loan purpose travel (n=1) | CER 10.6% · En – · amount – · purpose 100.0% | CER 7.7% · En – · amount – · purpose 100.0% | CER 6.7% · En – · amount – · purpose 100.0% | CER 6.7% · En – · amount – · purpose 100.0% | CER 6.7% · En – · amount – · purpose 100.0% |
| loan purpose vehicle (n=1) | CER 13.4% · En – · amount – · purpose 100.0% | CER 12.5% · En – · amount – · purpose 100.0% | CER 11.6% · En – · amount – · purpose 100.0% | CER 13.4% · En – · amount – · purpose 100.0% | CER 13.4% · En – · amount – · purpose 100.0% |

## 5. Robustness and latency

| Metric | sravaani1 | sv1_D | sv1_E2 | sv1_E3 | sv1_E3_boost1 |
|---|---|---|---|---|---|
| hallucination rate | 6.7% | 0.0% | 0.0% | 0.0% | 0.0% |
| hallucination: silence | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| hallucination: noise | 5.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| hallucination: hold_music | 15.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| pink 10 dB cer_names_either | 35.5% | 6.2% | 6.8% | 7.3% | 7.3% |
| pink 10 dB english_latin | 58.6% | 97.2% | 94.4% | 92.4% | 93.2% |
| pink 10 dB slot_amount | 46.7% | 73.3% | 66.7% | 66.7% | 66.7% |
| pink 10 dB slot_want | 84.6% | 100.0% | 100.0% | 96.2% | 96.2% |
| babble 10 dB cer_names_either | 31.8% | 7.4% | 9.3% | 9.3% | 9.8% |
| babble 10 dB english_latin | 61.4% | 96.8% | 93.2% | 92.8% | 93.6% |
| babble 10 dB slot_amount | 40.0% | 73.3% | 73.3% | 73.3% | 73.3% |
| babble 10 dB slot_want | 92.3% | 100.0% | 100.0% | 100.0% | 100.0% |
| pink 5 dB cer_names_either | 40.9% | 8.8% | 9.2% | 11.2% | 12.7% |
| pink 5 dB english_latin | 51.8% | 93.6% | 92.4% | 93.2% | 90.4% |
| pink 5 dB slot_amount | 46.7% | 66.7% | 66.7% | 60.0% | 60.0% |
| pink 5 dB slot_want | 80.8% | 100.0% | 100.0% | 96.2% | 96.2% |
| babble 5 dB cer_names_either | 39.8% | 16.1% | 16.1% | 15.9% | 16.8% |
| babble 5 dB english_latin | 49.4% | 87.2% | 87.6% | 87.2% | 86.1% |
| babble 5 dB slot_amount | 26.7% | 40.0% | 40.0% | 40.0% | 40.0% |
| babble 5 dB slot_want | 73.1% | 92.3% | 100.0% | 96.2% | 100.0% |
| calibration ece | 0.61 | 0.18 | 0.13 | 0.13 | 0.13 |
| calibration accuracy_conf_below_0.6 | 0.06 | 0.00 | 0.00 | 0.00 | 0.00 |
| calibration accuracy_conf_at_least_0.6 | 0.24 | 0.80 | 0.85 | 0.84 | 0.84 |
| calibration share_below_0.6 | 0.16 | 0.00 | 0.01 | 0.01 | 0.01 |
| latency 1 stream(s) first p50_ms | 437.40 | 50.00 | 51.00 | 51.20 | 106.30 |
| latency 1 stream(s) first p90_ms | 662.60 | 56.60 | 57.80 | 57.40 | 136.40 |
| latency 1 stream(s) first p99_ms | 675.00 | 65.90 | 65.90 | 65.80 | 160.90 |
| latency 1 stream(s) warm p50_ms | 440.10 | 50.20 | 50.70 | 51.00 | 115.90 |
| latency 1 stream(s) warm p90_ms | 653.40 | 53.30 | 54.20 | 54.10 | 122.80 |
| latency 1 stream(s) warm p99_ms | 677.40 | 59.10 | 59.30 | 60.10 | 161.30 |
| latency 2 stream(s) first p50_ms | 440.40 | 50.10 | 50.50 | 51.10 | 109.20 |
| latency 2 stream(s) first p90_ms | 671.30 | 55.60 | 54.30 | 57.70 | 151.00 |
| latency 2 stream(s) first p99_ms | 1004.20 | 66.20 | 66.20 | 89.80 | 175.50 |
| latency 2 stream(s) warm p50_ms | 440.50 | 50.30 | 50.90 | 50.90 | 113.20 |
| latency 2 stream(s) warm p90_ms | 677.90 | 56.10 | 56.90 | 56.20 | 132.20 |
| latency 2 stream(s) warm p99_ms | 844.20 | 65.50 | 66.80 | 65.30 | 162.40 |

## Credits

FLEURS (Google; CC BY 4.0) · Kathbath (AI4Bharat, IndicSUPERB) · IndicTTS (IIT Madras TTS Consortium; AI4Bharat
Vistaar split) · Vaani (ARTPARK / IISc, Project Vaani; CC BY 4.0) · IndicVoices (AI4Bharat; CC BY 4.0; dev_natural_kn) ·
RESPIN-S1.0 (IISc SPIRE; pending - source offline). Licences and citations: docs/BENCHMARK_LICENCES.md.
