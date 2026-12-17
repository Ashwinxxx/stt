# Evaluation gate report, 2026-11-10

Gate version 2; main model **sv1_A**; reference **sravaani1** (untouched SraVaani-1.0). Whole pipeline: streaming endpointer (cut at 8 s) -> model -> place names -> back-translit. WER in percent. Missing runs (or other gate version): none

## Runs

| Model | Version | Device | Date | Minutes | Training data (hours by source) |
|---|---|---|---|---|---|
| sravaani1 | a7254684e699-fp16 | cuda | 2026-11-10T22:34:36 | 3.7 | {"base model": 0.0} |
| sv1_A | e24208a195b6-fp32 | cuda | 2026-11-10T21:21:59 | 53.6 | {"matched_transcript": 0.45, "script+draft": 0.28} |
| sv1_D | 4813b92da686-fp32 | cuda | 2026-11-10T22:29:13 | 61.7 | {"indicvoices_kn": 0.47, "matched_transcript": 0.2, "noise_empty": 0.05, "q4_verified": 0.96, "script+draft": 0.24} |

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

| Check | sravaani1 | sv1_A | sv1_D |
|---|---|---|---|
| **Verdict** | **FAIL** | **FAIL** | **FAIL** |
| target slot_amount | 0.73 **FAIL** | 0.85 **FAIL** | 0.88 **FAIL** |
| target slot_want | 0.95 **FAIL** | 1.00 PASS | 1.00 PASS |
| target english_latin | 0.83 **FAIL** | 0.97 PASS | 0.98 PASS |
| target cer_natural | – **FAIL** | – **FAIL** | – **FAIL** |
| target kannada_kept | 0.92 **FAIL** | 0.99 PASS | 0.99 PASS |
| target latency_p90_ms | 677.90 **FAIL** | 59.10 PASS | 100.40 **FAIL** |
| target hallucination_rate | 0.07 **FAIL** | 0.17 **FAIL** | 0.00 PASS |
| benchmark kathbath_test_known 16k pipeline vs untouched pipeline | 27.07 PASS | 30.94 **FAIL** | 29.43 **FAIL** |
| benchmark kathbath_test_known 8k pipeline vs untouched pipeline | 27.04 PASS | 31.44 **FAIL** | 29.83 **FAIL** |
| benchmark kathbath_test_unknown 16k pipeline vs untouched pipeline | 25.88 PASS | 29.54 **FAIL** | 28.14 **FAIL** |
| benchmark kathbath_test_unknown 8k pipeline vs untouched pipeline | 26.62 PASS | 30.07 **FAIL** | 28.47 PASS |
| benchmark fleurs 16k pipeline vs untouched pipeline | 26.38 PASS | 31.13 **FAIL** | 30.40 **FAIL** |
| benchmark fleurs 8k pipeline vs untouched pipeline | 27.69 PASS | 32.56 **FAIL** | 31.36 **FAIL** |
| benchmark indictts_vistaar 16k pipeline vs untouched pipeline | 23.74 PASS | 23.01 PASS | 21.47 PASS |
| benchmark indictts_vistaar 8k pipeline vs untouched pipeline | 23.43 PASS | 23.12 PASS | 21.88 PASS |
| benchmark indictts_subset_1h 16k pipeline vs untouched pipeline | 26.09 PASS | 25.82 PASS | 24.95 PASS |
| benchmark indictts_subset_1h 8k pipeline vs untouched pipeline | 25.31 PASS | 25.60 PASS | 24.90 PASS |
| benchmark vaani_kannada 16k pipeline vs untouched pipeline (Latin-English ref) | 46.13 PASS (info only) | 48.19 **FAIL** (info only) | 49.58 **FAIL** (info only) |
| benchmark vaani_kannada 8k pipeline vs untouched pipeline (Latin-English ref) | 46.47 PASS (info only) | 48.99 **FAIL** (info only) | 49.86 **FAIL** (info only) |
| benchmark vaani_english 16k pipeline vs untouched pipeline (Latin-English ref) | 11.05 PASS (info only) | 15.28 **FAIL** (info only) | 18.78 **FAIL** (info only) |
| benchmark vaani_english 8k pipeline vs untouched pipeline (Latin-English ref) | 12.38 PASS (info only) | 17.19 **FAIL** (info only) | 21.18 **FAIL** (info only) |
| test_v2_meta cer_names_either vs sv1_A | [0.1556, 0.2384] **FAIL** | – | [-0.0158, 0.0006] PASS |
| test_v2_meta english_latin vs sv1_A | [-0.3317, -0.2249] **FAIL** | – | [-0.0016, 0.0123] PASS |
| test_v2_meta kannada_kept vs sv1_A | [-0.1069, -0.0465] **FAIL** | – | [-0.0109, 0.0044] PASS |
| test_v2_meta kannada_word_accuracy vs sv1_A | [-0.2078, -0.1449] **FAIL** | – | [-0.0124, 0.0181] PASS |
| test_v2_meta slot_amount vs sv1_A | [-0.25, 0.0] PASS | – | [-0.087, 0.1739] PASS |
| test_v2_meta slot_want vs sv1_A | [-0.1053, 0.0] PASS | – | [0.0, 0.0] PASS |
| test_v2_meta slot_loan_type vs sv1_A | [-0.25, 0.0] PASS | – | [0.0, 0.0] PASS |
| test_v2_meta slot_loan_purpose vs sv1_A | [-0.4889, -0.1515] **FAIL** | – | [0.0, 0.0] PASS |
| test_v2_meta slot_yes_no vs sv1_A | [-1.0, -0.7143] **FAIL** | – | [0.0, 0.0] PASS |
| test_v2_meta mer vs sv1_A | [0.3216, 0.4786] **FAIL** | – | [-0.032, -0.0071] PASS |
| test_v2_script cer_names_either vs sv1_A | [0.1384, 0.233] **FAIL** | – | [-0.0111, 0.0044] PASS |
| test_v2_script english_latin vs sv1_A | [-0.336, -0.2075] **FAIL** | – | [-0.005, 0.0181] PASS |
| test_v2_script kannada_kept vs sv1_A | [-0.0664, -0.0153] **FAIL** | – | [-0.0214, 0.0152] PASS |
| test_v2_script kannada_word_accuracy vs sv1_A | [-0.1864, -0.116] **FAIL** | – | [-0.0282, 0.0231] PASS |
| test_v2_script slot_amount vs sv1_A | [-0.3636, 0.0] PASS | – | [0.0, 0.0] PASS |
| test_v2_script slot_want vs sv1_A | [0.0, 0.0] PASS | – | [0.0, 0.0] PASS |
| test_v2_script slot_loan_type vs sv1_A | [-0.2308, 0.0] PASS | – | [0.0, 0.0] PASS |
| test_v2_script slot_loan_purpose vs sv1_A | [-0.4706, -0.1154] **FAIL** | – | [0.0, 0.0] PASS |
| test_v2_script slot_yes_no vs sv1_A | [-1.0, -0.3333] **FAIL** | – | [0.0, 0.0] PASS |
| test_v2_script mer vs sv1_A | [0.2936, 0.5149] **FAIL** | – | [-0.0219, 0.0028] PASS |
| test_new_speakers cer_names_either vs sv1_A | [0.2384, 0.2729] **FAIL** | – | [-0.0276, -0.0178] PASS |
| test_new_speakers english_latin vs sv1_A | [-0.3535, -0.311] **FAIL** | – | [0.0119, 0.028] PASS |
| test_new_speakers kannada_kept vs sv1_A | [-0.1907, -0.1295] **FAIL** | – | [0.0049, 0.0244] PASS |
| test_new_speakers kannada_word_accuracy vs sv1_A | [-0.2856, -0.2149] **FAIL** | – | [0.0589, 0.0913] PASS |
| test_new_speakers slot_amount vs sv1_A | [-0.5484, -0.2308] **FAIL** | – | [0.0822, 0.25] PASS |
| test_new_speakers slot_want vs sv1_A | [-0.2376, -0.1271] **FAIL** | – | [0.0255, 0.0856] PASS |
| test_new_speakers slot_loan_type vs sv1_A | [-0.2661, -0.1176] **FAIL** | – | [0.0, 0.0] PASS |
| test_new_speakers slot_loan_purpose vs sv1_A | [-0.4, -0.1929] **FAIL** | – | [0.0, 0.0806] PASS |
| test_new_speakers slot_yes_no vs sv1_A | [-0.7344, -0.4909] **FAIL** | – | [0.0, 0.0] PASS |
| test_new_speakers mer vs sv1_A | [0.4815, 0.5703] **FAIL** | – | [-0.0754, -0.0582] PASS |
| dev_natural_kn cer_names_either vs sv1_A | [-0.0208, 0.0005] PASS | – | [-0.1107, -0.0887] PASS |
| dev_natural_kn kannada_kept vs sv1_A | [-0.0255, 0.0073] PASS | – | [0.0836, 0.1158] PASS |
| dev_natural_kn kannada_word_accuracy vs sv1_A | [0.0091, 0.0443] PASS | – | [0.1503, 0.1915] PASS |
| dev_natural_kn slot_amount vs sv1_A | [-1.0, 0.0] PASS | – | [-1.0, 0.0] PASS |
| dev_natural_kn slot_want vs sv1_A | [0.0, 0.1212] PASS | – | [0.0, 0.0] PASS |
| dev_natural_kn slot_loan_purpose vs sv1_A | [0.0, 0.0] PASS | – | [0.0, 0.0] PASS |
| dev_natural_kn slot_yes_no vs sv1_A | [-0.3913, -0.0714] **FAIL** | – | [-0.1154, 0.2105] PASS |
| dev_natural_kn mer vs sv1_A | [-0.0007, 0.0572] PASS | – | [-0.2075, -0.163] PASS |

## 3. Benchmarks (WER %, whole pipeline; Vaani Kannada also vs the Latin-English reference)

| Benchmark | sravaani1 | sv1_A | sv1_D |
|---|---|---|---|
| kathbath_test_known 16k | 27.07 | 30.94 | 29.43 |
| kathbath_test_known 8k | 27.04 | 31.44 | 29.83 |
| kathbath_test_known 16k gender female | 21.13 | 25.58 | 23.40 |
| kathbath_test_known 16k gender male | 33.81 | 37.02 | 36.28 |
| kathbath_test_known _8k gender female | 21.57 | 26.29 | 24.05 |
| kathbath_test_known _8k gender male | 33.25 | 37.28 | 36.39 |
| kathbath_test_known 16k per speaker median / worst | 22.22 / 154.55 (2199) | 29.99 / 45.37 (20) | 28.41 / 44.54 (20) |
| kathbath_test_unknown 16k | 25.88 | 29.54 | 28.14 |
| kathbath_test_unknown 8k | 26.62 | 30.07 | 28.47 |
| kathbath_test_unknown 16k gender female | 24.98 | 29.35 | 27.68 |
| kathbath_test_unknown 16k gender male | 26.76 | 29.74 | 28.59 |
| kathbath_test_unknown _8k gender female | 26.20 | 30.20 | 28.50 |
| kathbath_test_unknown _8k gender male | 27.04 | 29.94 | 28.44 |
| kathbath_test_unknown 16k per speaker median / worst | 22.22 / 120.00 (1388) | 27.61 / 46.22 (20) | 25.12 / 46.35 (20) |
| fleurs 16k | 26.38 | 31.13 | 30.40 |
| fleurs 8k | 27.69 | 32.56 | 31.36 |
| fleurs 16k gender female | 26.13 | 30.48 | 29.85 |
| fleurs 16k gender male | 26.96 | 32.64 | 31.67 |
| fleurs _8k gender female | 27.54 | 32.18 | 30.72 |
| fleurs _8k gender male | 28.06 | 33.44 | 32.84 |
| indictts_vistaar 16k | 23.74 | 23.01 | 21.47 |
| indictts_vistaar 8k | 23.43 | 23.12 | 21.88 |
| indictts_vistaar 16k gender female | 25.42 | 24.01 | 23.73 |
| indictts_vistaar 16k gender male | 22.76 | 22.44 | 20.16 |
| indictts_vistaar _8k gender female | 24.29 | 24.86 | 23.73 |
| indictts_vistaar _8k gender male | 22.93 | 22.11 | 20.81 |
| indictts_subset_1h 16k | 26.09 | 25.82 | 24.95 |
| indictts_subset_1h 8k | 25.31 | 25.60 | 24.90 |
| indictts_subset_1h 16k gender female | 31.24 | 32.65 | 31.99 |
| indictts_subset_1h 16k gender male | 21.94 | 20.32 | 19.27 |
| indictts_subset_1h _8k gender female | 30.59 | 33.35 | 31.69 |
| indictts_subset_1h _8k gender male | 21.05 | 19.35 | 19.43 |
| vaani_kannada 16k | 43.69 | 51.21 | 47.43 |
| vaani_kannada 8k | 44.18 | 52.25 | 48.20 |
| vaani_kannada latinref_16k | 46.13 | 48.19 | 49.58 |
| vaani_kannada latinref_8k | 46.47 | 48.99 | 49.86 |
| vaani_kannada 16k gender female | 42.76 | 50.59 | 46.50 |
| vaani_kannada 16k gender male | 45.10 | 52.15 | 48.83 |
| vaani_kannada _8k gender female | 43.32 | 51.88 | 47.52 |
| vaani_kannada _8k gender male | 45.48 | 52.80 | 49.23 |
| vaani_english 16k | 11.09 | 15.35 | 18.82 |
| vaani_english 8k | 12.43 | 17.25 | 21.26 |
| vaani_english latinref_16k | 11.05 | 15.28 | 18.78 |
| vaani_english latinref_8k | 12.38 | 17.19 | 21.18 |
| vaani_english 16k gender female | 10.49 | 14.50 | 18.13 |
| vaani_english 16k gender male | 12.87 | 17.98 | 20.74 |
| vaani_english 16k gender prefer not to say | 7.89 | 7.89 | 21.05 |
| vaani_english _8k gender female | 11.72 | 16.63 | 20.79 |
| vaani_english _8k gender male | 14.61 | 19.22 | 22.59 |
| vaani_english _8k gender prefer not to say | 6.58 | 9.21 | 22.37 |

## 4. Our test sets (8 kHz)

### test_v2_meta

| Metric | sravaani1 | sv1_A | sv1_D |
|---|---|---|---|
| all: clips | 203 | 203 | 203 |
| all: cer_names_either | 24.1% | 4.7% | 4.0% |
| all: mer | 55.2% | 15.7% | 13.8% |
| all: english_latin | 70.0% | 97.5% | 98.0% |
| all: kannada_kept | 91.6% | 99.0% | 98.6% |
| all: kannada_word_accuracy | 66.7% | 84.0% | 84.2% |
| all: names | 54.1% | 85.7% | 94.7% |
| all: slot_amount | 73.1% | 84.6% | 88.5% |
| all: slot_loan_type | 88.6% | 100.0% | 100.0% |
| all: slot_loan_purpose | 64.6% | 95.8% | 95.8% |
| all: slot_yes_no | 0.0% | 91.7% | 91.7% |
| all: slot_want | 95.2% | 100.0% | 100.0% |
| all: slot_place | 63.6% | 90.9% | 95.5% |
| all: slot_phone | 0.0% | 0.0% | 0.0% |
| never_seen_customer: clips | 45 | 45 | 45 |
| never_seen_customer: cer_names_either | 21.2% | 6.3% | 3.1% |
| never_seen_customer: mer | 53.2% | 32.4% | 26.5% |
| never_seen_customer: english_latin | 82.8% | 96.9% | 98.4% |
| never_seen_customer: kannada_kept | 89.1% | 97.4% | 98.1% |
| never_seen_customer: kannada_word_accuracy | 70.5% | 79.5% | 82.0% |
| never_seen_customer: names | 60.7% | 85.7% | 94.6% |
| never_seen_customer: slot_amount | 33.3% | 66.7% | 100.0% |
| never_seen_customer: slot_loan_type | 100.0% | 100.0% | 100.0% |
| never_seen_customer: slot_loan_purpose | 83.3% | 94.4% | 94.4% |
| never_seen_customer: slot_yes_no | 0.0% | 100.0% | 100.0% |
| never_seen_customer: slot_want | 100.0% | 100.0% | 100.0% |
| never_seen_customer: slot_place | 66.7% | 90.5% | 95.2% |
| never_seen_customer: slot_phone | 0.0% | 0.0% | 0.0% |
| never_seen: clips | 48 | 48 | 48 |
| never_seen: cer_names_either | 20.6% | 6.1% | 3.2% |
| never_seen: mer | 51.0% | 30.9% | 25.4% |
| never_seen: english_latin | 82.5% | 96.5% | 97.9% |
| never_seen: kannada_kept | 89.9% | 97.6% | 98.2% |
| never_seen: kannada_word_accuracy | 72.0% | 80.4% | 82.7% |
| never_seen: names | 60.7% | 85.7% | 94.6% |
| never_seen: slot_amount | 50.0% | 75.0% | 100.0% |
| never_seen: slot_loan_type | 100.0% | 100.0% | 100.0% |
| never_seen: slot_loan_purpose | 84.2% | 94.7% | 94.7% |
| never_seen: slot_yes_no | 0.0% | 100.0% | 100.0% |
| never_seen: slot_want | 100.0% | 100.0% | 100.0% |
| never_seen: slot_place | 66.7% | 90.5% | 95.2% |
| never_seen: slot_phone | 0.0% | 0.0% | 0.0% |
| seen: clips | 155 | 155 | 155 |
| seen: cer_names_either | 25.7% | 4.0% | 4.3% |
| seen: mer | 57.0% | 8.9% | 8.6% |
| seen: english_latin | 66.8% | 97.8% | 98.0% |
| seen: kannada_kept | 92.5% | 99.7% | 98.8% |
| seen: kannada_word_accuracy | 63.9% | 86.0% | 85.0% |
| seen: names | 19.1% | 85.7% | 95.2% |
| seen: slot_amount | 77.3% | 86.4% | 86.4% |
| seen: slot_loan_type | 81.0% | 100.0% | 100.0% |
| seen: slot_loan_purpose | 51.7% | 96.5% | 96.5% |
| seen: slot_yes_no | 0.0% | 90.9% | 90.9% |
| seen: slot_want | 93.2% | 100.0% | 100.0% |
| seen: slot_place | 0.0% | 100.0% | 100.0% |
| type_english: clips | 36 | 36 | 36 |
| type_english: cer_names_either | 74.5% | 8.3% | 8.3% |
| type_english: mer | 148.3% | 7.8% | 7.8% |
| type_english: english_latin | 14.7% | 94.8% | 94.8% |
| type_english: kannada_word_accuracy | 0.0% | 0.0% | 0.0% |
| type_english: slot_yes_no | 0.0% | 100.0% | 100.0% |
| type_mixed: clips | 150 | 150 | 150 |
| type_mixed: cer_names_either | 19.7% | 3.9% | 3.7% |
| type_mixed: mer | 40.8% | 10.9% | 9.9% |
| type_mixed: english_latin | 81.1% | 98.1% | 98.6% |
| type_mixed: kannada_kept | 93.8% | 98.9% | 98.5% |
| type_mixed: kannada_word_accuracy | 70.3% | 86.6% | 86.6% |
| type_mixed: names | 47.2% | 81.1% | 90.6% |
| type_mixed: slot_amount | 73.1% | 84.6% | 88.5% |
| type_mixed: slot_loan_type | 88.6% | 100.0% | 100.0% |
| type_mixed: slot_loan_purpose | 64.6% | 95.8% | 95.8% |
| type_mixed: slot_yes_no | 0.0% | 50.0% | 50.0% |
| type_mixed: slot_want | 95.2% | 100.0% | 100.0% |
| type_mixed: slot_place | 71.4% | 100.0% | 100.0% |
| type_mixed: slot_phone | 0.0% | 0.0% | 0.0% |
| type_kannada: clips | 17 | 17 | 17 |
| type_kannada: cer_names_either | 35.6% | 10.5% | 4.1% |
| type_kannada: mer | 107.9% | 72.8% | 59.7% |
| type_kannada: kannada_kept | 61.8% | 100.0% | 100.0% |
| type_kannada: kannada_word_accuracy | 17.6% | 50.0% | 52.9% |
| type_kannada: names | 58.8% | 88.8% | 97.5% |
| type_kannada: slot_place | 60.0% | 86.7% | 93.3% |

By speaker:

| Speaker | sravaani1 | sv1_A | sv1_D |
|---|---|---|---|
| speaker 305_C (n=5) | CER 18.6% · En 75.0% · amount 50.0% · purpose 100.0% | CER 1.9% · En 87.5% · amount 100.0% · purpose 100.0% | CER 4.3% · En 100.0% · amount 100.0% · purpose 100.0% |
| speaker 316_C (n=3) | CER 21.4% · En 72.7% · amount 0.0% · purpose 100.0% | CER 6.1% · En 100.0% · amount 0.0% · purpose 100.0% | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% |
| speaker 329_C (n=5) | CER 36.5% · En 41.7% · amount – · purpose 50.0% | CER 0.8% · En 100.0% · amount – · purpose 100.0% | CER 0.8% · En 100.0% · amount – · purpose 100.0% |
| speaker 333_C (n=4) | CER 36.0% · En 71.4% · amount 100.0% · purpose – | CER 8.3% · En 100.0% · amount 100.0% · purpose – | CER 5.1% · En 100.0% · amount 100.0% · purpose – |
| speaker 336_C (n=4) | CER 70.5% · En 16.7% · amount 100.0% · purpose – | CER 0.0% · En 100.0% · amount 100.0% · purpose – | CER 0.0% · En 100.0% · amount 100.0% · purpose – |
| speaker 344_C (n=4) | CER 34.8% · En 37.5% · amount 100.0% · purpose 100.0% | CER 5.5% · En 100.0% · amount 100.0% · purpose 100.0% | CER 5.5% · En 100.0% · amount 100.0% · purpose 100.0% |
| speaker 346_C (n=5) | CER 16.8% · En 76.9% · amount 100.0% · purpose 100.0% | CER 2.6% · En 100.0% · amount 100.0% · purpose 100.0% | CER 9.1% · En 100.0% · amount 0.0% · purpose 100.0% |
| speaker 347_C (n=4) | CER 24.3% · En 54.5% · amount 100.0% · purpose 100.0% | CER 5.5% · En 100.0% · amount 100.0% · purpose 100.0% | CER 2.1% · En 100.0% · amount 100.0% · purpose 100.0% |
| speaker 350_C (n=4) | CER 69.6% · En 30.0% · amount 0.0% · purpose 100.0% | CER 13.9% · En 100.0% · amount 0.0% · purpose 100.0% | CER 13.9% · En 100.0% · amount 0.0% · purpose 100.0% |
| speaker 362_C (n=3) | CER 10.8% · En 91.7% · amount – · purpose 100.0% | CER 4.6% · En 100.0% · amount – · purpose 100.0% | CER 5.2% · En 100.0% · amount – · purpose 100.0% |
| speaker 367_C (n=4) | CER 33.6% · En 41.7% · amount – · purpose 100.0% | CER 3.2% · En 100.0% · amount – · purpose 100.0% | CER 0.8% · En 100.0% · amount – · purpose 100.0% |
| speaker 373_C (n=4) | CER 23.6% · En 55.6% · amount 100.0% · purpose 100.0% | CER 15.0% · En 88.9% · amount 100.0% · purpose 100.0% | CER 5.6% · En 88.9% · amount 100.0% · purpose 100.0% |
| speaker 376_C (n=5) | CER 12.0% · En 92.9% · amount 100.0% · purpose 100.0% | CER 2.8% · En 100.0% · amount 100.0% · purpose 100.0% | CER 2.8% · En 100.0% · amount 100.0% · purpose 100.0% |
| speaker 378_C (n=4) | CER 27.4% · En 81.8% · amount 100.0% · purpose 100.0% | CER 1.4% · En 100.0% · amount 100.0% · purpose 100.0% | CER 2.8% · En 100.0% · amount 100.0% · purpose 100.0% |
| speaker 400_C (n=4) | CER 12.4% · En 61.5% · amount 100.0% · purpose – | CER 1.3% · En 100.0% · amount 100.0% · purpose – | CER 3.3% · En 100.0% · amount 100.0% · purpose – |
| speaker 401_C (n=3) | CER 20.2% · En 66.7% · amount – · purpose 100.0% | CER 2.9% · En 93.3% · amount – · purpose 100.0% | CER 1.2% · En 100.0% · amount – · purpose 100.0% |
| speaker 403_C (n=5) | CER 9.4% · En 82.3% · amount 100.0% · purpose 0.0% | CER 3.5% · En 94.1% · amount 100.0% · purpose 100.0% | CER 2.9% · En 100.0% · amount 100.0% · purpose 100.0% |
| speaker 407_C (n=4) | CER 40.2% · En 50.0% · amount – · purpose 50.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% |
| speaker 412_C (n=4) | CER 35.2% · En 50.0% · amount – · purpose 0.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% |
| speaker 413_C (n=4) | CER 37.3% · En 45.5% · amount – · purpose 50.0% | CER 5.4% · En 100.0% · amount – · purpose 100.0% | CER 0.5% · En 100.0% · amount – · purpose 100.0% |
| speaker 414_C (n=5) | CER 53.8% · En 40.0% · amount – · purpose 0.0% | CER 0.7% · En 100.0% · amount – · purpose 100.0% | CER 0.7% · En 100.0% · amount – · purpose 100.0% |
| speaker 415_C (n=3) | CER 26.9% · En 66.7% · amount – · purpose – | CER 0.0% · En 100.0% · amount – · purpose – | CER 0.0% · En 100.0% · amount – · purpose – |
| speaker 420_C (n=3) | CER 19.2% · En 90.0% · amount – · purpose 100.0% | CER 6.5% · En 100.0% · amount – · purpose 100.0% | CER 4.6% · En 100.0% · amount – · purpose 100.0% |
| speaker 428_C (n=4) | CER 37.4% · En 50.0% · amount 100.0% · purpose 0.0% | CER 0.9% · En 91.7% · amount 100.0% · purpose 50.0% | CER 4.3% · En 91.7% · amount 100.0% · purpose 50.0% |
| speaker 431_C (n=3) | CER 36.4% · En 66.7% · amount 0.0% · purpose 0.0% | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% |
| speaker 432_C (n=4) | CER 23.6% · En 61.5% · amount 100.0% · purpose – | CER 0.0% · En 100.0% · amount 100.0% · purpose – | CER 0.0% · En 100.0% · amount 100.0% · purpose – |
| speaker 438_C (n=3) | CER 49.5% · En 62.5% · amount – · purpose 0.0% | CER 1.0% · En 100.0% · amount – · purpose 100.0% | CER 1.0% · En 100.0% · amount – · purpose 100.0% |
| speaker 457_C (n=5) | CER 32.8% · En 38.5% · amount 0.0% · purpose 0.0% | CER 3.3% · En 100.0% · amount 100.0% · purpose 100.0% | CER 0.5% · En 100.0% · amount 100.0% · purpose 100.0% |
| speaker 461_C (n=5) | CER 19.5% · En 94.1% · amount 0.0% · purpose 100.0% | CER 13.6% · En 100.0% · amount 0.0% · purpose 100.0% | CER 4.3% · En 100.0% · amount 100.0% · purpose 100.0% |
| speaker 466_C (n=4) | CER 17.5% · En 69.2% · amount – · purpose 100.0% | CER 3.1% · En 100.0% · amount – · purpose 100.0% | CER 3.1% · En 100.0% · amount – · purpose 100.0% |
| speaker 469_C (n=3) | CER 31.8% · En 60.0% · amount – · purpose 0.0% | CER 1.6% · En 100.0% · amount – · purpose 100.0% | CER 1.6% · En 100.0% · amount – · purpose 100.0% |
| speaker 470_C (n=4) | CER 43.2% · En 50.0% · amount 100.0% · purpose 100.0% | CER 6.2% · En 87.5% · amount 100.0% · purpose 0.0% | CER 2.3% · En 87.5% · amount 100.0% · purpose 0.0% |
| speaker 482_C (n=5) | CER 4.4% · En 100.0% · amount – · purpose 100.0% | CER 3.9% · En 100.0% · amount – · purpose 100.0% | CER 2.5% · En 100.0% · amount – · purpose 100.0% |
| speaker agent_pool (n=66) | CER 21.4% · En 78.3% · amount 83.3% · purpose 80.0% | CER 5.4% · En 96.5% · amount 83.3% · purpose 100.0% | CER 5.6% · En 96.2% · amount 83.3% · purpose 100.0% |

By loan type:

| Loan type | sravaani1 | sv1_A | sv1_D |
|---|---|---|---|
| loan type business (n=12) | CER 13.9% · En 91.3% · amount – · purpose 42.9% | CER 1.2% · En 100.0% · amount – · purpose 100.0% | CER 1.6% · En 100.0% · amount – · purpose 100.0% |
| loan type education (n=3) | CER 31.5% · En 60.0% · amount – · purpose 100.0% | CER 2.5% · En 100.0% · amount – · purpose 100.0% | CER 1.7% · En 100.0% · amount – · purpose 100.0% |
| loan type home (n=6) | CER 10.3% · En 94.1% · amount – · purpose 66.7% | CER 1.6% · En 100.0% · amount – · purpose 100.0% | CER 3.4% · En 100.0% · amount – · purpose 100.0% |
| loan type personal (n=11) | CER 18.8% · En 84.5% · amount – · purpose 71.4% | CER 2.8% · En 98.3% · amount – · purpose 100.0% | CER 0.7% · En 100.0% · amount – · purpose 100.0% |
| loan type vehicle (n=3) | CER 2.4% · En 94.4% · amount – · purpose 100.0% | CER 1.2% · En 94.4% · amount – · purpose 66.7% | CER 4.8% · En 94.4% · amount – · purpose 66.7% |

By loan purpose:

| Loan purpose | sravaani1 | sv1_A | sv1_D |
|---|---|---|---|
| loan purpose business (n=12) | CER 14.9% · En 88.9% · amount – · purpose 75.0% | CER 2.2% · En 100.0% · amount – · purpose 100.0% | CER 2.7% · En 100.0% · amount – · purpose 100.0% |
| loan purpose business+renovation (n=5) | CER 29.9% · En 70.8% · amount – · purpose 0.0% | CER 0.4% · En 95.8% · amount – · purpose 80.0% | CER 2.2% · En 95.8% · amount – · purpose 80.0% |
| loan purpose debt (n=5) | CER 31.5% · En 63.6% · amount – · purpose 20.0% | CER 1.9% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% |
| loan purpose education (n=2) | CER 28.0% · En 50.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% |
| loan purpose home (n=7) | CER 12.6% · En 85.0% · amount 100.0% · purpose 71.4% | CER 1.5% · En 100.0% · amount 100.0% · purpose 100.0% | CER 2.7% · En 100.0% · amount 100.0% · purpose 100.0% |
| loan purpose home+renovation (n=2) | CER 30.1% · En 66.7% · amount – · purpose 0.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% |
| loan purpose medical (n=2) | CER 16.1% · En 88.9% · amount – · purpose 100.0% | CER 2.9% · En 88.9% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% |
| loan purpose travel (n=5) | CER 16.7% · En 80.8% · amount 100.0% · purpose 80.0% | CER 1.1% · En 100.0% · amount 100.0% · purpose 100.0% | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% |
| loan purpose vehicle (n=8) | CER 9.2% · En 87.2% · amount 50.0% · purpose 100.0% | CER 3.2% · En 97.4% · amount 50.0% · purpose 87.5% | CER 4.6% · En 97.4% · amount 50.0% · purpose 87.5% |

### test_v2_script

| Metric | sravaani1 | sv1_A | sv1_D |
|---|---|---|---|
| all: clips | 138 | 138 | 138 |
| all: cer_names_either | 21.3% | 3.0% | 2.7% |
| all: mer | 53.0% | 13.5% | 12.5% |
| all: english_latin | 70.2% | 97.5% | 98.1% |
| all: kannada_kept | 95.0% | 98.9% | 98.6% |
| all: kannada_word_accuracy | 69.2% | 84.2% | 83.9% |
| all: names | 45.1% | 91.5% | 98.6% |
| all: slot_amount | 88.9% | 100.0% | 100.0% |
| all: slot_loan_type | 93.3% | 100.0% | 100.0% |
| all: slot_loan_purpose | 72.0% | 100.0% | 100.0% |
| all: slot_yes_no | 30.0% | 100.0% | 100.0% |
| all: slot_want | 100.0% | 100.0% | 100.0% |
| all: slot_place | 46.2% | 100.0% | 100.0% |
| all: slot_phone | 0.0% | 0.0% | 0.0% |
| never_seen_customer: clips | 24 | 24 | 24 |
| never_seen_customer: cer_names_either | 28.2% | 5.1% | 3.0% |
| never_seen_customer: mer | 83.5% | 39.0% | 35.4% |
| never_seen_customer: english_latin | 84.6% | 94.9% | 97.4% |
| never_seen_customer: kannada_kept | 87.9% | 100.0% | 96.5% |
| never_seen_customer: kannada_word_accuracy | 69.0% | 81.0% | 79.3% |
| never_seen_customer: names | 45.3% | 93.8% | 98.4% |
| never_seen_customer: slot_amount | 50.0% | 100.0% | 100.0% |
| never_seen_customer: slot_loan_type | 100.0% | 100.0% | 100.0% |
| never_seen_customer: slot_loan_purpose | 100.0% | 100.0% | 100.0% |
| never_seen_customer: slot_yes_no | 50.0% | 100.0% | 100.0% |
| never_seen_customer: slot_want | 100.0% | 100.0% | 100.0% |
| never_seen_customer: slot_place | 46.2% | 100.0% | 100.0% |
| never_seen_customer: slot_phone | 0.0% | 0.0% | 0.0% |
| never_seen: clips | 30 | 30 | 30 |
| never_seen: cer_names_either | 24.3% | 5.5% | 3.4% |
| never_seen: mer | 66.2% | 32.9% | 28.4% |
| never_seen: english_latin | 82.1% | 91.0% | 94.0% |
| never_seen: kannada_kept | 89.8% | 96.6% | 96.6% |
| never_seen: kannada_word_accuracy | 75.0% | 81.8% | 84.1% |
| never_seen: names | 45.3% | 93.8% | 98.4% |
| never_seen: slot_amount | 75.0% | 100.0% | 100.0% |
| never_seen: slot_loan_type | 100.0% | 100.0% | 100.0% |
| never_seen: slot_loan_purpose | 100.0% | 100.0% | 100.0% |
| never_seen: slot_yes_no | 50.0% | 100.0% | 100.0% |
| never_seen: slot_want | 100.0% | 100.0% | 100.0% |
| never_seen: slot_place | 46.2% | 100.0% | 100.0% |
| never_seen: slot_phone | 0.0% | 0.0% | 0.0% |
| seen: clips | 108 | 108 | 108 |
| seen: cer_names_either | 20.2% | 2.2% | 2.4% |
| seen: mer | 48.9% | 7.4% | 7.6% |
| seen: english_latin | 68.3% | 98.6% | 98.8% |
| seen: kannada_kept | 96.7% | 99.6% | 99.3% |
| seen: kannada_word_accuracy | 67.4% | 85.0% | 83.9% |
| seen: names | 42.9% | 71.4% | 100.0% |
| seen: slot_amount | 100.0% | 100.0% | 100.0% |
| seen: slot_loan_type | 91.7% | 100.0% | 100.0% |
| seen: slot_loan_purpose | 61.1% | 100.0% | 100.0% |
| seen: slot_yes_no | 25.0% | 100.0% | 100.0% |
| seen: slot_want | 100.0% | 100.0% | 100.0% |
| type_english: clips | 22 | 22 | 22 |
| type_english: cer_names_either | 73.7% | 0.0% | 0.6% |
| type_english: mer | 163.5% | 0.0% | 1.4% |
| type_english: english_latin | 10.8% | 100.0% | 98.7% |
| type_english: kannada_word_accuracy | 0.0% | 0.0% | 0.0% |
| type_english: slot_yes_no | 0.0% | 100.0% | 100.0% |
| type_mixed: clips | 108 | 108 | 108 |
| type_mixed: cer_names_either | 17.9% | 3.1% | 2.7% |
| type_mixed: mer | 40.7% | 11.4% | 10.8% |
| type_mixed: english_latin | 81.0% | 97.1% | 98.0% |
| type_mixed: kannada_kept | 95.9% | 98.8% | 99.1% |
| type_mixed: kannada_word_accuracy | 69.9% | 84.9% | 85.2% |
| type_mixed: names | 25.0% | 86.1% | 97.2% |
| type_mixed: slot_amount | 88.9% | 100.0% | 100.0% |
| type_mixed: slot_loan_type | 93.3% | 100.0% | 100.0% |
| type_mixed: slot_loan_purpose | 72.0% | 100.0% | 100.0% |
| type_mixed: slot_yes_no | 75.0% | 100.0% | 100.0% |
| type_mixed: slot_want | 100.0% | 100.0% | 100.0% |
| type_mixed: slot_place | 16.7% | 100.0% | 100.0% |
| type_mixed: slot_phone | 0.0% | 0.0% | 0.0% |
| type_kannada: clips | 8 | 8 | 8 |
| type_kannada: cer_names_either | 24.5% | 4.6% | 4.5% |
| type_kannada: mer | 92.2% | 66.7% | 56.9% |
| type_kannada: kannada_kept | 75.0% | 100.0% | 87.5% |
| type_kannada: kannada_word_accuracy | 56.2% | 68.8% | 56.2% |
| type_kannada: names | 65.7% | 97.1% | 100.0% |
| type_kannada: slot_place | 71.4% | 100.0% | 100.0% |

By speaker:

| Speaker | sravaani1 | sv1_A | sv1_D |
|---|---|---|---|
| speaker 1_C (n=4) | CER 18.9% · En 50.0% · amount – · purpose – | CER 1.8% · En 91.7% · amount – · purpose – | CER 0.6% · En 91.7% · amount – · purpose – |
| speaker 207_C (n=3) | CER 74.7% · En 16.7% · amount – · purpose – | CER 9.8% · En 100.0% · amount – · purpose – | CER 0.0% · En 100.0% · amount – · purpose – |
| speaker 21_C (n=3) | CER 14.7% · En 69.2% · amount – · purpose 100.0% | CER 1.0% · En 100.0% · amount – · purpose 100.0% | CER 1.0% · En 100.0% · amount – · purpose 100.0% |
| speaker 305_C (n=4) | CER 20.7% · En 73.3% · amount 0.0% · purpose 100.0% | CER 2.1% · En 86.7% · amount 100.0% · purpose 100.0% | CER 4.8% · En 100.0% · amount 100.0% · purpose 100.0% |
| speaker 336_C (n=3) | CER 69.0% · En 25.0% · amount 100.0% · purpose – | CER 0.0% · En 100.0% · amount 100.0% · purpose – | CER 0.0% · En 100.0% · amount 100.0% · purpose – |
| speaker 403_C (n=4) | CER 8.1% · En 86.7% · amount – · purpose 0.0% | CER 1.6% · En 100.0% · amount – · purpose 100.0% | CER 2.8% · En 100.0% · amount – · purpose 100.0% |
| speaker 407_C (n=3) | CER 70.0% · En 25.0% · amount – · purpose 0.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% |
| speaker 414_C (n=3) | CER 70.4% · En 16.7% · amount – · purpose 0.0% | CER 1.2% · En 100.0% · amount – · purpose 100.0% | CER 1.3% · En 100.0% · amount – · purpose 100.0% |
| speaker 461_C (n=4) | CER 8.1% · En 100.0% · amount – · purpose 100.0% | CER 8.2% · En 100.0% · amount – · purpose 100.0% | CER 4.9% · En 100.0% · amount – · purpose 100.0% |
| speaker 48_C (n=3) | CER 28.1% · En 38.5% · amount – · purpose 100.0% | CER 2.7% · En 84.6% · amount – · purpose 100.0% | CER 4.8% · En 76.9% · amount – · purpose 100.0% |
| speaker agent_pool (n=47) | CER 17.8% · En 79.4% · amount 100.0% · purpose 100.0% | CER 3.4% · En 97.6% · amount 100.0% · purpose 100.0% | CER 2.9% · En 98.6% · amount 100.0% · purpose 100.0% |

By loan type:

| Loan type | sravaani1 | sv1_A | sv1_D |
|---|---|---|---|
| loan type business (n=1) | CER 5.2% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 1.0% · En 100.0% · amount – · purpose 100.0% |
| loan type home (n=9) | CER 9.6% · En 95.5% · amount – · purpose 100.0% | CER 2.9% · En 100.0% · amount – · purpose 100.0% | CER 3.4% · En 100.0% · amount – · purpose 100.0% |
| loan type personal (n=4) | CER 10.9% · En 94.7% · amount – · purpose 100.0% | CER 2.3% · En 94.7% · amount – · purpose 100.0% | CER 0.8% · En 100.0% · amount – · purpose 100.0% |
| loan type vehicle (n=1) | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 12.0% · En 100.0% · amount – · purpose 100.0% |

By loan purpose:

| Loan purpose | sravaani1 | sv1_A | sv1_D |
|---|---|---|---|
| loan purpose business (n=2) | CER 14.5% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 2.0% · En 100.0% · amount – · purpose 100.0% |
| loan purpose business+renovation (n=2) | CER 36.2% · En 66.7% · amount – · purpose 0.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% |
| loan purpose debt (n=2) | CER 31.4% · En 75.0% · amount – · purpose 50.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% |
| loan purpose education (n=5) | CER 9.5% · En 80.0% · amount 100.0% · purpose 80.0% | CER 0.4% · En 100.0% · amount 100.0% · purpose 100.0% | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% |
| loan purpose home (n=4) | CER 12.6% · En 90.0% · amount – · purpose 75.0% | CER 2.9% · En 100.0% · amount – · purpose 100.0% | CER 5.2% · En 100.0% · amount – · purpose 100.0% |
| loan purpose home+renovation (n=1) | CER 46.9% · En 33.3% · amount – · purpose 0.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% |
| loan purpose medical (n=3) | CER 13.7% · En 91.7% · amount – · purpose 100.0% | CER 2.2% · En 91.7% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% |
| loan purpose travel (n=2) | CER 55.0% · En 25.0% · amount – · purpose 50.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% |
| loan purpose vehicle (n=2) | CER 1.4% · En 88.9% · amount – · purpose 100.0% | CER 0.0% · En 100.0% · amount – · purpose 100.0% | CER 8.1% · En 100.0% · amount – · purpose 100.0% |
| loan purpose wedding (n=2) | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% |

### real_speech

not locked yet

### negation

not locked yet

### test_new_speakers

| Metric | sravaani1 | sv1_A | sv1_D |
|---|---|---|---|
| all: clips | 1051 | 1051 | 1051 |
| all: cer_names_either | 31.9% | 6.3% | 4.0% |
| all: mer | 67.7% | 15.2% | 8.5% |
| all: english_latin | 61.8% | 95.0% | 97.0% |
| all: kannada_kept | 80.0% | 96.0% | 97.4% |
| all: kannada_word_accuracy | 56.4% | 81.4% | 88.9% |
| all: names | 48.7% | 81.4% | 92.3% |
| all: slot_amount | 37.8% | 77.0% | 93.2% |
| all: slot_loan_type | 80.2% | 99.1% | 99.1% |
| all: slot_loan_purpose | 62.1% | 91.7% | 95.5% |
| all: slot_yes_no | 39.3% | 100.0% | 100.0% |
| all: slot_want | 75.8% | 94.1% | 99.5% |
| all: slot_place | 54.9% | 84.5% | 93.0% |
| all: slot_phone | 0.0% | 0.0% | 0.0% |
| never_seen_customer: clips | 86 | 86 | 86 |
| never_seen_customer: cer_names_either | 30.8% | 13.7% | 9.9% |
| never_seen_customer: mer | 64.3% | 45.3% | 30.4% |
| never_seen_customer: english_latin | 71.0% | 81.8% | 87.2% |
| never_seen_customer: kannada_kept | 90.7% | 91.1% | 91.9% |
| never_seen_customer: kannada_word_accuracy | 77.3% | 76.1% | 76.9% |
| never_seen_customer: names | 52.8% | 85.2% | 91.5% |
| never_seen_customer: slot_amount | 52.6% | 57.9% | 89.5% |
| never_seen_customer: slot_loan_type | 100.0% | 100.0% | 100.0% |
| never_seen_customer: slot_loan_purpose | 61.5% | 76.9% | 88.5% |
| never_seen_customer: slot_yes_no | 100.0% | 100.0% | 100.0% |
| never_seen_customer: slot_want | 85.2% | 96.3% | 100.0% |
| never_seen_customer: slot_place | 54.8% | 83.3% | 92.9% |
| never_seen_customer: slot_phone | 0.0% | 0.0% | 0.0% |
| never_seen: clips | 101 | 101 | 101 |
| never_seen: cer_names_either | 30.4% | 12.8% | 9.2% |
| never_seen: mer | 61.3% | 40.2% | 27.0% |
| never_seen: english_latin | 68.0% | 83.1% | 88.4% |
| never_seen: kannada_kept | 90.3% | 90.7% | 92.3% |
| never_seen: kannada_word_accuracy | 72.7% | 75.9% | 78.1% |
| never_seen: names | 52.0% | 84.9% | 91.1% |
| never_seen: slot_amount | 50.0% | 60.0% | 90.0% |
| never_seen: slot_loan_type | 90.0% | 100.0% | 100.0% |
| never_seen: slot_loan_purpose | 64.5% | 80.7% | 90.3% |
| never_seen: slot_yes_no | 100.0% | 100.0% | 100.0% |
| never_seen: slot_want | 80.0% | 93.3% | 100.0% |
| never_seen: slot_place | 54.8% | 83.3% | 92.9% |
| never_seen: slot_phone | 0.0% | 0.0% | 0.0% |
| seen: clips | 950 | 950 | 950 |
| seen: cer_names_either | 32.1% | 5.4% | 3.3% |
| seen: mer | 68.5% | 11.8% | 6.1% |
| seen: english_latin | 61.4% | 95.7% | 97.5% |
| seen: kannada_kept | 78.0% | 97.0% | 98.4% |
| seen: kannada_word_accuracy | 53.3% | 82.5% | 91.0% |
| seen: names | 46.0% | 78.4% | 93.4% |
| seen: slot_amount | 33.3% | 83.3% | 94.4% |
| seen: slot_loan_type | 79.2% | 99.0% | 99.0% |
| seen: slot_loan_purpose | 61.4% | 95.0% | 97.0% |
| seen: slot_yes_no | 38.3% | 100.0% | 100.0% |
| seen: slot_want | 75.0% | 94.2% | 99.4% |
| seen: slot_place | 55.2% | 86.2% | 93.1% |
| seen: slot_phone | 0.0% | 0.0% | 0.0% |
| type_english: clips | 249 | 249 | 249 |
| type_english: cer_names_either | 49.6% | 2.9% | 0.8% |
| type_english: mer | 98.3% | 4.1% | 1.0% |
| type_english: english_latin | 35.9% | 96.0% | 99.0% |
| type_english: kannada_word_accuracy | 0.0% | 0.0% | 0.0% |
| type_english: slot_yes_no | 29.4% | 100.0% | 100.0% |
| type_mixed: clips | 778 | 778 | 778 |
| type_mixed: cer_names_either | 30.3% | 6.5% | 4.2% |
| type_mixed: mer | 62.7% | 15.8% | 8.7% |
| type_mixed: english_latin | 68.7% | 94.7% | 96.5% |
| type_mixed: kannada_kept | 80.2% | 95.9% | 98.0% |
| type_mixed: kannada_word_accuracy | 56.1% | 81.2% | 89.3% |
| type_mixed: names | 46.7% | 80.9% | 92.8% |
| type_mixed: slot_amount | 37.8% | 77.0% | 93.2% |
| type_mixed: slot_loan_type | 80.2% | 99.1% | 99.1% |
| type_mixed: slot_loan_purpose | 62.1% | 91.7% | 95.5% |
| type_mixed: slot_yes_no | 90.0% | 100.0% | 100.0% |
| type_mixed: slot_want | 75.8% | 94.1% | 99.5% |
| type_mixed: slot_place | 56.6% | 83.0% | 94.3% |
| type_mixed: slot_phone | 0.0% | 0.0% | 0.0% |
| type_kannada: clips | 24 | 24 | 24 |
| type_kannada: cer_names_either | 32.2% | 13.5% | 10.4% |
| type_kannada: mer | 89.5% | 54.5% | 43.4% |
| type_kannada: kannada_kept | 74.6% | 96.4% | 78.2% |
| type_kannada: kannada_word_accuracy | 69.1% | 89.1% | 74.6% |
| type_kannada: names | 55.7% | 83.0% | 90.9% |
| type_kannada: slot_place | 50.0% | 88.9% | 88.9% |

By speaker:

| Speaker | sravaani1 | sv1_A | sv1_D |
|---|---|---|---|
| speaker spk03 (n=50) | CER 67.5% · En 46.6% · amount 0.0% · purpose – | CER 25.1% · En 87.4% · amount 0.0% · purpose – | CER 29.7% · En 89.2% · amount 0.0% · purpose – |
| speaker spk04 (n=1001) | CER 30.2% · En 62.7% · amount 38.4% · purpose 62.1% | CER 5.5% · En 95.5% · amount 78.1% · purpose 91.7% | CER 2.9% · En 97.5% · amount 94.5% · purpose 95.5% |

By gender:

| Gender | sravaani1 | sv1_A | sv1_D |
|---|---|---|---|
| gender F (n=50) | CER 67.5% · En 46.6% · amount 0.0% · purpose – | CER 25.1% · En 87.4% · amount 0.0% · purpose – | CER 29.7% · En 89.2% · amount 0.0% · purpose – |
| gender M (n=1001) | CER 30.2% · En 62.7% · amount 38.4% · purpose 62.1% | CER 5.5% · En 95.5% · amount 78.1% · purpose 91.7% | CER 2.9% · En 97.5% · amount 94.5% · purpose 95.5% |

By loan type:

| Loan type | sravaani1 | sv1_A | sv1_D |
|---|---|---|---|
| loan type business (n=23) | CER 19.0% · En 87.3% · amount – · purpose 42.9% | CER 7.5% · En 94.1% · amount – · purpose 85.7% | CER 2.2% · En 99.2% · amount – · purpose 85.7% |
| loan type education (n=9) | CER 31.6% · En 51.2% · amount – · purpose 80.0% | CER 6.4% · En 92.7% · amount – · purpose 100.0% | CER 3.4% · En 97.6% · amount – · purpose 100.0% |
| loan type home (n=28) | CER 16.0% · En 85.5% · amount – · purpose 66.7% | CER 6.6% · En 97.0% · amount – · purpose 100.0% | CER 2.4% · En 99.2% · amount – · purpose 100.0% |
| loan type personal (n=21) | CER 20.4% · En 91.5% · amount – · purpose 75.0% | CER 3.9% · En 98.9% · amount – · purpose 100.0% | CER 1.8% · En 98.9% · amount – · purpose 100.0% |
| loan type vehicle (n=25) | CER 15.5% · En 90.2% · amount – · purpose 88.9% | CER 5.0% · En 97.6% · amount – · purpose 88.9% | CER 1.4% · En 99.2% · amount – · purpose 100.0% |

By loan purpose:

| Loan purpose | sravaani1 | sv1_A | sv1_D |
|---|---|---|---|
| loan purpose business (n=23) | CER 30.2% · En 79.7% · amount 40.0% · purpose 60.9% | CER 7.9% · En 96.0% · amount 80.0% · purpose 95.7% | CER 3.3% · En 98.7% · amount 100.0% · purpose 95.7% |
| loan purpose business+renovation (n=5) | CER 27.4% · En 79.0% · amount – · purpose 0.0% | CER 4.5% · En 100.0% · amount – · purpose 80.0% | CER 5.0% · En 94.7% · amount – · purpose 80.0% |
| loan purpose debt (n=10) | CER 37.0% · En 78.6% · amount 0.0% · purpose 10.0% | CER 3.9% · En 96.4% · amount 50.0% · purpose 90.0% | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% |
| loan purpose education (n=20) | CER 28.1% · En 61.1% · amount 42.9% · purpose 60.0% | CER 1.5% · En 98.6% · amount 85.7% · purpose 100.0% | CER 0.1% · En 100.0% · amount 100.0% · purpose 100.0% |
| loan purpose education+home (n=1) | CER 34.4% · En 50.0% · amount – · purpose 0.0% | CER 21.9% · En 50.0% · amount – · purpose 0.0% | CER 26.9% · En 50.0% · amount – · purpose 0.0% |
| loan purpose home (n=20) | CER 13.5% · En 86.3% · amount 20.0% · purpose 90.0% | CER 5.7% · En 94.5% · amount 60.0% · purpose 100.0% | CER 3.0% · En 97.3% · amount 100.0% · purpose 95.0% |
| loan purpose home+renovation (n=9) | CER 25.3% · En 62.9% · amount 100.0% · purpose 11.1% | CER 10.5% · En 91.4% · amount 50.0% · purpose 77.8% | CER 4.5% · En 97.1% · amount 100.0% · purpose 88.9% |
| loan purpose medical (n=6) | CER 27.5% · En 70.0% · amount 0.0% · purpose 100.0% | CER 4.7% · En 93.3% · amount 100.0% · purpose 100.0% | CER 2.6% · En 96.7% · amount 100.0% · purpose 100.0% |
| loan purpose travel (n=10) | CER 16.1% · En 79.2% · amount 0.0% · purpose 60.0% | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% |
| loan purpose vehicle (n=24) | CER 11.8% · En 87.2% · amount – · purpose 87.5% | CER 3.7% · En 94.1% · amount – · purpose 79.2% | CER 2.5% · En 98.0% · amount – · purpose 95.8% |
| loan purpose wedding (n=4) | CER 5.3% · En 100.0% · amount 100.0% · purpose 75.0% | CER 2.4% · En 100.0% · amount 100.0% · purpose 100.0% | CER 0.0% · En 100.0% · amount 100.0% · purpose 100.0% |

### dev_natural_kn (possibly seen by the base model: SraVaani-1.0 trained on IndicVoices)

| Metric | sravaani1 | sv1_A | sv1_D |
|---|---|---|---|
| all: clips | 584 | 584 | 584 |
| all: cer_names_either | 24.3% | 25.3% | 15.4% |
| all: mer | 70.4% | 67.8% | 49.3% |
| all: kannada_kept | 83.2% | 84.1% | 94.0% |
| all: kannada_word_accuracy | 40.1% | 37.3% | 54.4% |
| all: slot_amount | 50.0% | 100.0% | 50.0% |
| all: slot_loan_purpose | 100.0% | 100.0% | 100.0% |
| all: slot_yes_no | 63.6% | 86.4% | 90.9% |
| all: slot_want | 88.9% | 85.2% | 85.2% |
| all: slot_place | 71.4% | 71.4% | 71.4% |
| all: slot_phone | 0.0% | 100.0% | 100.0% |
| never_seen_customer: clips | 447 | 447 | 447 |
| never_seen_customer: cer_names_either | 23.0% | 24.8% | 15.3% |
| never_seen_customer: mer | 69.3% | 67.8% | 50.3% |
| never_seen_customer: kannada_kept | 86.2% | 85.3% | 94.1% |
| never_seen_customer: kannada_word_accuracy | 41.2% | 37.0% | 53.5% |
| never_seen_customer: slot_amount | 50.0% | 100.0% | 50.0% |
| never_seen_customer: slot_loan_purpose | 100.0% | 100.0% | 100.0% |
| never_seen_customer: slot_yes_no | 75.0% | 91.7% | 91.7% |
| never_seen_customer: slot_want | 88.9% | 85.2% | 85.2% |
| never_seen_customer: slot_place | 71.4% | 71.4% | 71.4% |
| never_seen_customer: slot_phone | 0.0% | 100.0% | 100.0% |
| never_seen: clips | 447 | 447 | 447 |
| never_seen: cer_names_either | 23.0% | 24.8% | 15.3% |
| never_seen: mer | 69.3% | 67.8% | 50.3% |
| never_seen: kannada_kept | 86.2% | 85.3% | 94.1% |
| never_seen: kannada_word_accuracy | 41.2% | 37.0% | 53.5% |
| never_seen: slot_amount | 50.0% | 100.0% | 50.0% |
| never_seen: slot_loan_purpose | 100.0% | 100.0% | 100.0% |
| never_seen: slot_yes_no | 75.0% | 91.7% | 91.7% |
| never_seen: slot_want | 88.9% | 85.2% | 85.2% |
| never_seen: slot_place | 71.4% | 71.4% | 71.4% |
| never_seen: slot_phone | 0.0% | 100.0% | 100.0% |
| seen: clips | 137 | 137 | 137 |
| seen: cer_names_either | 80.4% | 50.5% | 19.6% |
| seen: mer | 96.1% | 68.0% | 25.8% |
| seen: kannada_kept | 19.1% | 57.3% | 91.6% |
| seen: kannada_word_accuracy | 15.7% | 44.9% | 76.4% |
| seen: slot_yes_no | 50.0% | 80.0% | 90.0% |
| type_english: clips | 0 | 0 | 0 |
| type_mixed: clips | 0 | 0 | 0 |
| type_kannada: clips | 584 | 584 | 584 |
| type_kannada: cer_names_either | 24.3% | 25.3% | 15.4% |
| type_kannada: mer | 70.4% | 67.8% | 49.3% |
| type_kannada: kannada_kept | 83.2% | 84.1% | 94.0% |
| type_kannada: kannada_word_accuracy | 40.1% | 37.3% | 54.4% |
| type_kannada: slot_amount | 50.0% | 100.0% | 50.0% |
| type_kannada: slot_loan_purpose | 100.0% | 100.0% | 100.0% |
| type_kannada: slot_yes_no | 63.6% | 86.4% | 90.9% |
| type_kannada: slot_want | 88.9% | 85.2% | 85.2% |
| type_kannada: slot_place | 71.4% | 71.4% | 71.4% |
| type_kannada: slot_phone | 0.0% | 100.0% | 100.0% |

By speaker:

| Speaker | sravaani1 | sv1_A | sv1_D |
|---|---|---|---|
| speaker ivkn_S4256600300336950 (n=5) | CER 12.0% · En – · amount – · purpose – | CER 12.4% · En – · amount – · purpose – | CER 5.9% · En – · amount – · purpose – |
| speaker ivkn_S4256603800333026 (n=3) | CER 14.6% · En – · amount – · purpose 100.0% | CER 7.6% · En – · amount – · purpose 100.0% | CER 8.0% · En – · amount – · purpose 100.0% |
| speaker ivkn_S4256622000332942 (n=5) | CER 24.7% · En – · amount – · purpose – | CER 27.2% · En – · amount – · purpose – | CER 11.7% · En – · amount – · purpose – |
| speaker ivkn_S4256629600332250 (n=5) | CER 80.7% · En – · amount – · purpose – | CER 29.0% · En – · amount – · purpose – | CER 19.4% · En – · amount – · purpose – |
| speaker ivkn_S4256633200334302 (n=5) | CER 23.3% · En – · amount – · purpose – | CER 28.3% · En – · amount – · purpose – | CER 13.3% · En – · amount – · purpose – |
| speaker ivkn_S4256637400333990 (n=5) | CER 15.4% · En – · amount – · purpose – | CER 21.4% · En – · amount – · purpose – | CER 12.0% · En – · amount – · purpose – |
| speaker ivkn_S4256637900333284 (n=5) | CER 24.7% · En – · amount – · purpose – | CER 33.5% · En – · amount – · purpose – | CER 25.9% · En – · amount – · purpose – |
| speaker ivkn_S4256676900332115 (n=5) | CER 25.2% · En – · amount – · purpose – | CER 44.8% · En – · amount – · purpose – | CER 23.8% · En – · amount – · purpose – |
| speaker ivkn_S4257129200341329 (n=5) | CER 20.3% · En – · amount – · purpose – | CER 24.9% · En – · amount – · purpose – | CER 22.8% · En – · amount – · purpose – |
| speaker ivkn_S4257136000309998 (n=5) | CER 12.3% · En – · amount – · purpose – | CER 11.4% · En – · amount – · purpose – | CER 3.5% · En – · amount – · purpose – |
| speaker ivkn_S4257145400309821 (n=5) | CER 44.9% · En – · amount – · purpose – | CER 16.3% · En – · amount – · purpose – | CER 2.0% · En – · amount – · purpose – |
| speaker ivkn_S4257148100309290 (n=5) | CER 44.9% · En – · amount – · purpose – | CER 50.6% · En – · amount – · purpose – | CER 39.7% · En – · amount – · purpose – |
| speaker ivkn_S4257172100341298 (n=5) | CER 22.8% · En – · amount – · purpose – | CER 18.9% · En – · amount – · purpose – | CER 11.9% · En – · amount – · purpose – |
| speaker ivkn_S4257209900306872 (n=5) | CER 23.4% · En – · amount – · purpose – | CER 28.0% · En – · amount – · purpose – | CER 14.8% · En – · amount – · purpose – |
| speaker ivkn_S4257213400302218 (n=5) | CER 25.1% · En – · amount – · purpose – | CER 31.5% · En – · amount – · purpose – | CER 18.9% · En – · amount – · purpose – |
| speaker ivkn_S4257283400302379 (n=5) | CER 29.4% · En – · amount – · purpose – | CER 33.0% · En – · amount – · purpose – | CER 18.8% · En – · amount – · purpose – |
| speaker ivkn_S4257409300339416 (n=5) | CER 16.5% · En – · amount – · purpose – | CER 21.6% · En – · amount – · purpose – | CER 13.5% · En – · amount – · purpose – |
| speaker ivkn_S4257450900339486 (n=4) | CER 26.8% · En – · amount – · purpose – | CER 20.0% · En – · amount – · purpose – | CER 16.0% · En – · amount – · purpose – |
| speaker ivkn_S4257609100370919 (n=5) | CER 44.5% · En – · amount – · purpose – | CER 52.5% · En – · amount – · purpose – | CER 20.8% · En – · amount – · purpose – |
| speaker ivkn_S4257620200370371 (n=5) | CER 25.7% · En – · amount – · purpose – | CER 31.8% · En – · amount – · purpose – | CER 18.4% · En – · amount – · purpose – |
| speaker ivkn_S4257682900370662 (n=5) | CER 100.0% · En – · amount – · purpose – | CER 95.2% · En – · amount – · purpose – | CER 66.7% · En – · amount – · purpose – |
| speaker ivkn_S4257719400395699 (n=5) | CER 16.1% · En – · amount – · purpose – | CER 19.0% · En – · amount – · purpose – | CER 10.8% · En – · amount – · purpose – |
| speaker ivkn_S4257726700395404 (n=5) | CER 18.8% · En – · amount – · purpose – | CER 10.9% · En – · amount – · purpose – | CER 7.8% · En – · amount – · purpose – |
| speaker ivkn_S4257754500395112 (n=5) | CER 28.0% · En – · amount – · purpose – | CER 29.4% · En – · amount – · purpose – | CER 15.7% · En – · amount – · purpose – |
| speaker ivkn_S4257760600366514 (n=5) | CER 14.6% · En – · amount – · purpose – | CER 11.8% · En – · amount – · purpose – | CER 5.8% · En – · amount – · purpose – |
| speaker ivkn_S4257772500366070 (n=5) | CER 53.5% · En – · amount – · purpose – | CER 68.8% · En – · amount – · purpose – | CER 50.7% · En – · amount – · purpose – |
| speaker ivkn_S4257798500366809 (n=5) | CER 51.6% · En – · amount – · purpose – | CER 55.6% · En – · amount – · purpose – | CER 36.3% · En – · amount – · purpose – |
| speaker ivkn_S4257849700343268 (n=5) | CER 63.3% · En – · amount – · purpose – | CER 67.3% · En – · amount – · purpose – | CER 24.5% · En – · amount – · purpose – |
| speaker ivkn_S4257856600343965 (n=5) | CER 17.6% · En – · amount – · purpose – | CER 17.5% · En – · amount – · purpose – | CER 8.9% · En – · amount – · purpose – |
| speaker ivkn_S4257924700389845 (n=5) | CER 18.9% · En – · amount – · purpose – | CER 19.6% · En – · amount – · purpose – | CER 10.0% · En – · amount – · purpose – |
| speaker ivkn_S4257929200300396 (n=5) | CER 39.7% · En – · amount – · purpose – | CER 40.2% · En – · amount – · purpose – | CER 21.7% · En – · amount – · purpose – |
| speaker ivkn_S4257959700375048 (n=5) | CER 53.6% · En – · amount – · purpose – | CER 53.6% · En – · amount – · purpose – | CER 35.7% · En – · amount – · purpose – |
| speaker ivkn_S4257963100389615 (n=5) | CER 27.1% · En – · amount – · purpose – | CER 28.2% · En – · amount – · purpose – | CER 12.7% · En – · amount – · purpose – |
| speaker ivkn_S4258024900315409 (n=4) | CER 14.9% · En – · amount – · purpose – | CER 20.0% · En – · amount – · purpose – | CER 15.0% · En – · amount – · purpose – |
| speaker ivkn_S4258084700394498 (n=5) | CER 61.7% · En – · amount – · purpose – | CER 70.0% · En – · amount – · purpose – | CER 33.3% · En – · amount – · purpose – |
| speaker ivkn_S4258106300327915 (n=5) | CER 18.1% · En – · amount – · purpose – | CER 19.0% · En – · amount – · purpose – | CER 10.3% · En – · amount – · purpose – |
| speaker ivkn_S4258125600368074 (n=3) | CER 14.8% · En – · amount – · purpose – | CER 27.8% · En – · amount – · purpose – | CER 20.4% · En – · amount – · purpose – |
| speaker ivkn_S4258342600341524 (n=5) | CER 17.0% · En – · amount – · purpose – | CER 22.5% · En – · amount – · purpose – | CER 11.6% · En – · amount – · purpose – |
| speaker ivkn_S4258374000341621 (n=5) | CER 29.6% · En – · amount – · purpose – | CER 30.5% · En – · amount – · purpose – | CER 21.3% · En – · amount – · purpose – |
| speaker ivkn_S4258547300391243 (n=5) | CER 37.1% · En – · amount – · purpose – | CER 35.1% · En – · amount – · purpose – | CER 28.2% · En – · amount – · purpose – |
| speaker ivkn_S4258555800391319 (n=5) | CER 55.6% · En – · amount – · purpose – | CER 45.6% · En – · amount – · purpose – | CER 32.2% · En – · amount – · purpose – |
| speaker ivkn_S4258606200387058 (n=5) | CER 16.4% · En – · amount – · purpose – | CER 26.7% · En – · amount – · purpose – | CER 13.3% · En – · amount – · purpose – |
| speaker ivkn_S4258621200387400 (n=5) | CER 26.6% · En – · amount – · purpose – | CER 25.5% · En – · amount – · purpose – | CER 20.6% · En – · amount – · purpose – |
| speaker ivkn_S4258647400381122 (n=5) | CER 92.9% · En – · amount – · purpose – | CER 78.6% · En – · amount – · purpose – | CER 14.3% · En – · amount – · purpose – |
| speaker ivkn_S4258650100381198 (n=5) | CER 40.6% · En – · amount – · purpose – | CER 25.0% · En – · amount – · purpose – | CER 27.6% · En – · amount – · purpose – |
| speaker ivkn_S4258661200381336 (n=5) | CER 52.5% · En – · amount – · purpose – | CER 20.0% · En – · amount – · purpose – | CER 17.5% · En – · amount – · purpose – |
| speaker ivkn_S4258698700372224 (n=5) | CER 23.2% · En – · amount – · purpose – | CER 32.6% · En – · amount – · purpose – | CER 25.8% · En – · amount – · purpose – |
| speaker ivkn_S4258793000391923 (n=5) | CER 12.8% · En – · amount – · purpose – | CER 19.1% · En – · amount – · purpose – | CER 8.8% · En – · amount – · purpose – |
| speaker ivkn_S4258836000308705 (n=5) | CER 14.6% · En – · amount – · purpose – | CER 18.5% · En – · amount – · purpose – | CER 9.2% · En – · amount – · purpose – |
| speaker ivkn_S4258886000308733 (n=5) | CER 32.8% · En – · amount – · purpose – | CER 32.3% · En – · amount – · purpose – | CER 10.8% · En – · amount – · purpose – |
| speaker ivkn_S4258900500317291 (n=5) | CER 26.0% · En – · amount – · purpose – | CER 26.0% · En – · amount – · purpose – | CER 17.5% · En – · amount – · purpose – |
| speaker ivkn_S4258902900326756 (n=5) | CER 62.0% · En – · amount – · purpose – | CER 43.5% · En – · amount – · purpose – | CER 33.7% · En – · amount – · purpose – |
| speaker ivkn_S4258947700317480 (n=5) | CER 37.2% · En – · amount – · purpose – | CER 40.8% · En – · amount – · purpose – | CER 25.6% · En – · amount – · purpose – |
| speaker ivkn_S4258956900317775 (n=5) | CER 78.6% · En – · amount – · purpose – | CER 57.1% · En – · amount – · purpose – | CER 28.6% · En – · amount – · purpose – |
| speaker ivkn_S4259018500391227 (n=5) | CER 34.7% · En – · amount – · purpose – | CER 32.1% · En – · amount – · purpose – | CER 23.1% · En – · amount – · purpose – |
| speaker ivkn_S4259032600390668 (n=5) | CER 87.7% · En – · amount – · purpose – | CER 49.3% · En – · amount – · purpose – | CER 41.1% · En – · amount – · purpose – |
| speaker ivkn_S4259033100318085 (n=5) | CER 20.3% · En – · amount – · purpose 100.0% | CER 20.9% · En – · amount – · purpose 100.0% | CER 12.8% · En – · amount – · purpose 100.0% |
| speaker ivkn_S4259041600391495 (n=5) | CER 41.9% · En – · amount – · purpose – | CER 41.9% · En – · amount – · purpose – | CER 17.7% · En – · amount – · purpose – |
| speaker ivkn_S4259047000308813 (n=4) | CER 20.1% · En – · amount – · purpose – | CER 16.4% · En – · amount – · purpose – | CER 11.4% · En – · amount – · purpose – |
| speaker ivkn_S4259049000391974 (n=5) | CER 39.4% · En – · amount – · purpose – | CER 19.2% · En – · amount – · purpose – | CER 9.1% · En – · amount – · purpose – |
| speaker ivkn_S4259049100391450 (n=5) | CER 12.9% · En – · amount – · purpose – | CER 12.8% · En – · amount – · purpose – | CER 8.4% · En – · amount – · purpose – |
| speaker ivkn_S4259052800392395 (n=4) | CER 56.7% · En – · amount – · purpose – | CER 70.2% · En – · amount – · purpose – | CER 23.9% · En – · amount – · purpose – |
| speaker ivkn_S4259061900318735 (n=5) | CER 42.4% · En – · amount – · purpose – | CER 53.3% · En – · amount – · purpose – | CER 33.0% · En – · amount – · purpose – |
| speaker ivkn_S4259090500326318 (n=5) | CER 20.0% · En – · amount – · purpose – | CER 20.9% · En – · amount – · purpose – | CER 8.9% · En – · amount – · purpose – |
| speaker ivkn_S4259115700361112 (n=5) | CER 95.7% · En – · amount – · purpose – | CER 65.2% · En – · amount – · purpose – | CER 8.7% · En – · amount – · purpose – |
| speaker ivkn_S4259129600313892 (n=5) | CER 16.0% · En – · amount – · purpose – | CER 19.5% · En – · amount – · purpose – | CER 9.4% · En – · amount – · purpose – |
| speaker ivkn_S4259155600396635 (n=5) | CER 44.6% · En – · amount – · purpose – | CER 29.2% · En – · amount – · purpose – | CER 12.3% · En – · amount – · purpose – |
| speaker ivkn_S4259247400360802 (n=5) | CER 89.5% · En – · amount – · purpose – | CER 18.4% · En – · amount – · purpose – | CER 23.7% · En – · amount – · purpose – |
| speaker ivkn_S4259338500371363 (n=5) | CER 63.9% · En – · amount – · purpose – | CER 80.6% · En – · amount – · purpose – | CER 36.1% · En – · amount – · purpose – |
| speaker ivkn_S4259361300355202 (n=3) | CER 62.5% · En – · amount – · purpose – | CER 37.5% · En – · amount – · purpose – | CER 25.0% · En – · amount – · purpose – |
| speaker ivkn_S4259371000305551 (n=5) | CER 44.7% · En – · amount – · purpose – | CER 32.0% · En – · amount – · purpose – | CER 18.4% · En – · amount – · purpose – |
| speaker ivkn_S4259371500305228 (n=5) | CER 14.6% · En – · amount – · purpose – | CER 11.5% · En – · amount – · purpose – | CER 7.1% · En – · amount – · purpose – |
| speaker ivkn_S4259381000358077 (n=5) | CER 81.2% · En – · amount – · purpose – | CER 18.8% · En – · amount – · purpose – | CER 25.0% · En – · amount – · purpose – |
| speaker ivkn_S4259400200370392 (n=5) | CER 14.1% · En – · amount – · purpose – | CER 14.1% · En – · amount – · purpose – | CER 5.9% · En – · amount – · purpose – |
| speaker ivkn_S4259400700385599 (n=5) | CER 15.5% · En – · amount – · purpose – | CER 19.7% · En – · amount – · purpose – | CER 8.4% · En – · amount – · purpose – |
| speaker ivkn_S4259415300385436 (n=5) | CER 89.7% · En – · amount – · purpose – | CER 48.3% · En – · amount – · purpose – | CER 3.5% · En – · amount – · purpose – |
| speaker ivkn_S4259424900384679 (n=5) | CER 34.6% · En – · amount – · purpose – | CER 29.8% · En – · amount – · purpose – | CER 17.3% · En – · amount – · purpose – |
| speaker ivkn_S4259426600318779 (n=5) | CER 24.1% · En – · amount – · purpose 100.0% | CER 19.9% · En – · amount – · purpose 100.0% | CER 13.2% · En – · amount – · purpose 100.0% |
| speaker ivkn_S4259439100337230 (n=5) | CER 21.0% · En – · amount – · purpose – | CER 19.8% · En – · amount – · purpose – | CER 13.5% · En – · amount – · purpose – |
| speaker ivkn_S4259441400371404 (n=5) | CER 36.1% · En – · amount – · purpose – | CER 42.6% · En – · amount – · purpose – | CER 27.8% · En – · amount – · purpose – |
| speaker ivkn_S4259441800349910 (n=5) | CER 21.3% · En – · amount – · purpose – | CER 21.3% · En – · amount – · purpose – | CER 10.9% · En – · amount – · purpose – |
| speaker ivkn_S4259454400318370 (n=5) | CER 69.2% · En – · amount – · purpose – | CER 46.2% · En – · amount – · purpose – | CER 15.4% · En – · amount – · purpose – |
| speaker ivkn_S4259458300348186 (n=5) | CER 31.0% · En – · amount – · purpose – | CER 36.9% · En – · amount – · purpose – | CER 28.4% · En – · amount – · purpose – |
| speaker ivkn_S4259466800384382 (n=5) | CER 29.7% · En – · amount – · purpose – | CER 35.6% · En – · amount – · purpose – | CER 14.4% · En – · amount – · purpose – |
| speaker ivkn_S4259467300348744 (n=5) | CER 51.0% · En – · amount – · purpose – | CER 55.3% · En – · amount – · purpose – | CER 34.1% · En – · amount – · purpose – |
| speaker ivkn_S4259468100384598 (n=5) | CER 12.4% · En – · amount – · purpose – | CER 20.8% · En – · amount – · purpose – | CER 13.0% · En – · amount – · purpose – |
| speaker ivkn_S4259477500384498 (n=5) | CER 100.0% · En – · amount – · purpose – | CER 81.2% · En – · amount – · purpose – | CER 81.2% · En – · amount – · purpose – |
| speaker ivkn_S4259489200373394 (n=5) | CER 45.6% · En – · amount – · purpose – | CER 58.7% · En – · amount – · purpose – | CER 53.3% · En – · amount – · purpose – |
| speaker ivkn_S4259494300384044 (n=5) | CER 21.5% · En – · amount – · purpose – | CER 32.5% · En – · amount – · purpose – | CER 10.4% · En – · amount – · purpose – |
| speaker ivkn_S4259540300333649 (n=5) | CER 81.5% · En – · amount – · purpose – | CER 81.5% · En – · amount – · purpose – | CER 25.9% · En – · amount – · purpose – |
| speaker ivkn_S4259611600394516 (n=5) | CER 68.7% · En – · amount 100.0% · purpose – | CER 68.7% · En – · amount 100.0% · purpose – | CER 35.8% · En – · amount 0.0% · purpose – |
| speaker ivkn_S4259664500314775 (n=5) | CER 59.7% · En – · amount – · purpose – | CER 60.7% · En – · amount – · purpose – | CER 42.3% · En – · amount – · purpose – |
| speaker ivkn_S4259765600392883 (n=3) | CER 41.3% · En – · amount – · purpose – | CER 42.4% · En – · amount – · purpose – | CER 41.3% · En – · amount – · purpose – |
| speaker ivkn_S4259792300392538 (n=5) | CER 32.1% · En – · amount – · purpose – | CER 35.4% · En – · amount – · purpose – | CER 19.4% · En – · amount – · purpose – |
| speaker ivkn_S4259816200396591 (n=5) | CER 55.2% · En – · amount – · purpose – | CER 63.8% · En – · amount – · purpose – | CER 55.2% · En – · amount – · purpose – |
| speaker ivkn_S4259832200390832 (n=5) | CER 63.5% · En – · amount – · purpose – | CER 71.6% · En – · amount – · purpose – | CER 40.5% · En – · amount – · purpose – |
| speaker ivkn_S4259849600330691 (n=4) | CER 25.0% · En – · amount – · purpose – | CER 29.3% · En – · amount – · purpose – | CER 22.1% · En – · amount – · purpose – |
| speaker ivkn_S4259855400343074 (n=5) | CER 41.2% · En – · amount – · purpose – | CER 55.0% · En – · amount – · purpose – | CER 28.2% · En – · amount – · purpose – |
| speaker ivkn_S4259861500340756 (n=4) | CER 21.8% · En – · amount – · purpose – | CER 31.2% · En – · amount – · purpose – | CER 18.1% · En – · amount – · purpose – |
| speaker ivkn_S4259868600366186 (n=5) | CER 13.3% · En – · amount – · purpose 100.0% | CER 9.4% · En – · amount – · purpose 100.0% | CER 11.0% · En – · amount – · purpose 100.0% |
| speaker ivkn_S4259870200330284 (n=3) | CER 17.5% · En – · amount – · purpose – | CER 14.3% · En – · amount – · purpose – | CER 4.8% · En – · amount – · purpose – |
| speaker ivkn_S4259880200390753 (n=5) | CER 14.0% · En – · amount – · purpose – | CER 14.6% · En – · amount – · purpose – | CER 9.9% · En – · amount – · purpose – |
| speaker ivkn_S4259882900330644 (n=5) | CER 46.5% · En – · amount – · purpose – | CER 38.4% · En – · amount – · purpose – | CER 27.3% · En – · amount – · purpose – |
| speaker ivkn_S4259887400380329 (n=5) | CER 15.4% · En – · amount – · purpose – | CER 20.6% · En – · amount – · purpose – | CER 11.8% · En – · amount – · purpose – |
| speaker ivkn_S4259922800351471 (n=5) | CER 15.2% · En – · amount – · purpose – | CER 20.0% · En – · amount – · purpose – | CER 13.2% · En – · amount – · purpose – |
| speaker ivkn_S4259945800351941 (n=5) | CER 3.7% · En – · amount – · purpose – | CER 5.8% · En – · amount – · purpose – | CER 3.4% · En – · amount – · purpose – |

By loan purpose:

| Loan purpose | sravaani1 | sv1_A | sv1_D |
|---|---|---|---|
| loan purpose education (n=1) | CER 10.6% · En – · amount – · purpose 100.0% | CER 9.4% · En – · amount – · purpose 100.0% | CER 15.3% · En – · amount – · purpose 100.0% |
| loan purpose medical (n=1) | CER 18.4% · En – · amount – · purpose 100.0% | CER 25.7% · En – · amount – · purpose 100.0% | CER 13.8% · En – · amount – · purpose 100.0% |
| loan purpose travel (n=1) | CER 10.6% · En – · amount – · purpose 100.0% | CER 7.7% · En – · amount – · purpose 100.0% | CER 7.7% · En – · amount – · purpose 100.0% |
| loan purpose vehicle (n=1) | CER 13.4% · En – · amount – · purpose 100.0% | CER 16.1% · En – · amount – · purpose 100.0% | CER 12.5% · En – · amount – · purpose 100.0% |

## 5. Robustness and latency

| Metric | sravaani1 | sv1_A | sv1_D |
|---|---|---|---|
| hallucination rate | 6.7% | 16.7% | 0.0% |
| hallucination: silence | 0.0% | 0.0% | 0.0% |
| hallucination: noise | 5.0% | 5.0% | 0.0% |
| hallucination: hold_music | 15.0% | 45.0% | 0.0% |
| pink 10 dB cer_names_either | 35.5% | 6.9% | 6.2% |
| pink 10 dB english_latin | 58.6% | 94.8% | 97.2% |
| pink 10 dB slot_amount | 46.7% | 66.7% | 73.3% |
| pink 10 dB slot_want | 84.6% | 100.0% | 100.0% |
| babble 10 dB cer_names_either | 31.8% | 9.3% | 7.4% |
| babble 10 dB english_latin | 61.4% | 95.2% | 96.8% |
| babble 10 dB slot_amount | 40.0% | 73.3% | 73.3% |
| babble 10 dB slot_want | 92.3% | 100.0% | 100.0% |
| pink 5 dB cer_names_either | 40.9% | 10.7% | 8.8% |
| pink 5 dB english_latin | 51.8% | 92.0% | 93.6% |
| pink 5 dB slot_amount | 46.7% | 66.7% | 66.7% |
| pink 5 dB slot_want | 80.8% | 100.0% | 100.0% |
| babble 5 dB cer_names_either | 39.8% | 17.4% | 16.1% |
| babble 5 dB english_latin | 49.4% | 86.5% | 87.2% |
| babble 5 dB slot_amount | 26.7% | 40.0% | 40.0% |
| babble 5 dB slot_want | 73.1% | 92.3% | 92.3% |
| calibration ece | 0.61 | 0.20 | 0.18 |
| calibration accuracy_conf_below_0.6 | 0.06 | 0.33 | 0.00 |
| calibration accuracy_conf_at_least_0.6 | 0.24 | 0.78 | 0.80 |
| calibration share_below_0.6 | 0.16 | 0.01 | 0.00 |
| latency 1 stream(s) first p50_ms | 437.40 | 51.40 | 80.30 |
| latency 1 stream(s) first p90_ms | 662.60 | 58.20 | 98.20 |
| latency 1 stream(s) first p99_ms | 675.00 | 68.60 | 117.10 |
| latency 1 stream(s) warm p50_ms | 440.10 | 51.10 | 81.50 |
| latency 1 stream(s) warm p90_ms | 653.40 | 58.60 | 99.00 |
| latency 1 stream(s) warm p99_ms | 677.40 | 62.30 | 111.90 |
| latency 2 stream(s) first p50_ms | 440.40 | 51.20 | 79.30 |
| latency 2 stream(s) first p90_ms | 671.30 | 58.80 | 100.40 |
| latency 2 stream(s) first p99_ms | 1004.20 | 67.60 | 120.70 |
| latency 2 stream(s) warm p50_ms | 440.50 | 51.50 | 81.10 |
| latency 2 stream(s) warm p90_ms | 677.90 | 59.10 | 96.30 |
| latency 2 stream(s) warm p99_ms | 844.20 | 67.50 | 120.10 |

## Credits

FLEURS (Google; CC BY 4.0) · Kathbath (AI4Bharat, IndicSUPERB) · IndicTTS (IIT Madras TTS Consortium; AI4Bharat
Vistaar split) · Vaani (ARTPARK / IISc, Project Vaani; CC BY 4.0) · IndicVoices (AI4Bharat; CC BY 4.0; dev_natural_kn) ·
RESPIN-S1.0 (IISc SPIRE; pending - source offline). Licences and citations: docs/BENCHMARK_LICENCES.md.
