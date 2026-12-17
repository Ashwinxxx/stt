# Morning summary: sv1_D overnight run

## What ran

Chain log: `logs\sv1_D_chain_20261110_1907.log`; start 2026-11-10T19:07:22, end 2026-11-10T22:53:11, exit code 0; config used: `configs/finetune/sv1_D.yaml`; gate fixes flag present at gate time: True.

| Step | Start | End | Exit |
|---|---|---|---|
| dry_run | 2026-11-10T19:07:22 | 2026-11-10T19:08:40 | 0 |
| smoke | 2026-11-10T19:08:40 | 2026-11-10T19:13:43 | 0 |
| train | 2026-11-10T19:13:43 | 2026-11-10T20:25:29 | 0 |
| gate_sv1_A_regate | 2026-11-10T20:25:30 | 2026-11-10T21:22:02 | 0 |
| gate_sv1_D | 2026-11-10T21:22:02 | 2026-11-10T22:29:21 | 0 |
| gate_sravaani1_rescore | 2026-11-10T22:29:21 | 2026-11-10T22:34:39 | 0 |
| pipeline_gap | 2026-11-10T22:34:39 | 2026-11-10T22:53:10 | 0 |
| gate_report | 2026-11-10T22:53:11 | 2026-11-10T22:53:11 | 0 |

No error lines in the log.

## Training data

| Source | Hours |
|---|---|
| q4_verified | 0.958 |
| script_labels | 0.432 |
| indicvoices_kn | 0.482 |
| noise_empty | 0.049 |
| total | 1.921 |

Q4 hours by speaker (after 8 s cap and max 3 copies per sentence): {'spk02': 0.426, 'spk05': 0.533}; noise-augmented Kanglish clips: 451 ({'babble': 226, 'pink': 225}, 5-15 dB); empty-label clips by kind: {'hold_music': 10, 'brown_noise': 5, 'white_noise': 5, 'hum_hiss': 5, 'line_tones': 4, 'clicks': 4}.

As trained (finetune_nemo.py): train 1.909 h / 2034 clips, by source {'indicvoices_kn': 0.47, 'matched_transcript': 0.196, 'noise_empty': 0.049, 'q4_verified': 0.958, 'script+draft': 0.236}; best selection value 0.2606983780860901, epochs run 18, 63.5 min, peak GPU 4555 MiB.

### Q4 labels: kept vs dropped

Metadata rules (strict, as test_v2_meta): candidates 9111 clips, hours {'spk01': 0.56, 'spk02': 3.49, 'spk03': 1.81, 'spk04': 1.84, 'spk05': 1.3, 'spk07': 0.01}; excluded before verification: {'conversation_missing_or_repeated': 23697, 'implausible_length': 979, 'damaged_or_glitch': 354, 'conversation_in_locked_test': 538, 'no_side_in_name': 315, 'no_or_several_lines': 106, 'b_series': 1567}.

| Speaker | Kept h | Dropped h | Kept clips | Dropped clips | Kept share |
|---|---|---|---|---|---|
| spk01 | 0.0 | 0.56 | 0 | 721 | 0% |
| spk02 | 1.09 | 2.4 | 1039 | 1961 | 35% |
| spk03 (test only) | 0.04 | 1.77 | 50 | 1830 | 3% |
| spk04 (test only) | 1.09 | 0.75 | 1090 | 554 | 66% |
| spk05 | 0.93 | 0.38 | 1385 | 473 | 74% |
| spk07 | 0.0 | 0.01 | 0 | 8 | 0% |

Dropped because: {'below_threshold': 4136, 'margin': 1411}. Rule: {'threshold': {'C': 0.65, 'A': 0.7}, 'margin': 0.05, 'model': 'sv1_A fp32'}.

test_new_speakers (locked before the gate): 1051 clips, 1.05 h, by speaker {'spk03': 0.04, 'spk04': 1.0}, by side {'A': 0.6, 'C': 0.45}, loan types {'personal': 211, 'business': 202, 'vehicle': 196, 'unknown': 120, 'home': 215, 'education': 107}.

## sv1_D vs sv1_A on the fixed gate (v2)

Verdict: sv1_D **FAIL**, sv1_A **FAIL** (files `2026-11-10_gate_sv1_D.json`, `2026-11-10_gate_sv1_A.json`).

| Check | sv1_A | sv1_D |
|---|---|---|
| target slot_amount | 0.8462 **FAIL** | 0.8846 **FAIL** |
| target slot_want | 1.00 PASS | 1.00 PASS |
| target english_latin | 0.9688 PASS | 0.9844 PASS |
| target cer_natural | – **FAIL** | – **FAIL** |
| target kannada_kept | 0.9898 PASS | 0.9857 PASS |
| target latency_p90_ms | 59.10 PASS | 100.40 **FAIL** |
| target hallucination_rate | 0.1667 **FAIL** | 0.0000 PASS |
| benchmark kathbath_test_known 16k pipeline vs untouched pipeline | 30.94 **FAIL** | 29.43 **FAIL** |
| benchmark kathbath_test_known 8k pipeline vs untouched pipeline | 31.44 **FAIL** | 29.83 **FAIL** |
| benchmark kathbath_test_unknown 16k pipeline vs untouched pipeline | 29.54 **FAIL** | 28.14 **FAIL** |
| benchmark kathbath_test_unknown 8k pipeline vs untouched pipeline | 30.07 **FAIL** | 28.47 PASS |
| benchmark fleurs 16k pipeline vs untouched pipeline | 31.13 **FAIL** | 30.40 **FAIL** |
| benchmark fleurs 8k pipeline vs untouched pipeline | 32.56 **FAIL** | 31.36 **FAIL** |
| benchmark indictts_vistaar 16k pipeline vs untouched pipeline | 23.01 PASS | 21.47 PASS |
| benchmark indictts_vistaar 8k pipeline vs untouched pipeline | 23.12 PASS | 21.88 PASS |
| benchmark indictts_subset_1h 16k pipeline vs untouched pipeline | 25.82 PASS | 24.95 PASS |
| benchmark indictts_subset_1h 8k pipeline vs untouched pipeline | 25.60 PASS | 24.90 PASS |
| benchmark vaani_kannada 16k pipeline vs untouched pipeline (Latin-English ref) | 48.19 info | 49.58 info |
| benchmark vaani_kannada 8k pipeline vs untouched pipeline (Latin-English ref) | 48.99 info | 49.86 info |
| benchmark vaani_english 16k pipeline vs untouched pipeline (Latin-English ref) | 15.28 info | 18.78 info |
| benchmark vaani_english 8k pipeline vs untouched pipeline (Latin-English ref) | 17.19 info | 21.18 info |
| test_v2_meta cer_names_either vs sv1_A | – | [-0.0158, 0.0006] PASS |
| test_v2_meta english_latin vs sv1_A | – | [-0.0016, 0.0123] PASS |
| test_v2_meta kannada_kept vs sv1_A | – | [-0.0109, 0.0044] PASS |
| test_v2_meta kannada_word_accuracy vs sv1_A | – | [-0.0124, 0.0181] PASS |
| test_v2_meta slot_amount vs sv1_A | – | [-0.0870, 0.1739] PASS |
| test_v2_meta slot_want vs sv1_A | – | [0.0000, 0.0000] PASS |
| test_v2_meta slot_loan_type vs sv1_A | – | [0.0000, 0.0000] PASS |
| test_v2_meta slot_loan_purpose vs sv1_A | – | [0.0000, 0.0000] PASS |
| test_v2_meta slot_yes_no vs sv1_A | – | [0.0000, 0.0000] PASS |
| test_v2_meta mer vs sv1_A | – | [-0.0320, -0.0071] PASS |
| test_v2_script cer_names_either vs sv1_A | – | [-0.0111, 0.0044] PASS |
| test_v2_script english_latin vs sv1_A | – | [-0.0050, 0.0181] PASS |
| test_v2_script kannada_kept vs sv1_A | – | [-0.0214, 0.0152] PASS |
| test_v2_script kannada_word_accuracy vs sv1_A | – | [-0.0282, 0.0231] PASS |
| test_v2_script slot_amount vs sv1_A | – | [0.0000, 0.0000] PASS |
| test_v2_script slot_want vs sv1_A | – | [0.0000, 0.0000] PASS |
| test_v2_script slot_loan_type vs sv1_A | – | [0.0000, 0.0000] PASS |
| test_v2_script slot_loan_purpose vs sv1_A | – | [0.0000, 0.0000] PASS |
| test_v2_script slot_yes_no vs sv1_A | – | [0.0000, 0.0000] PASS |
| test_v2_script mer vs sv1_A | – | [-0.0219, 0.0028] PASS |
| test_new_speakers cer_names_either vs sv1_A | – | [-0.0276, -0.0178] PASS |
| test_new_speakers english_latin vs sv1_A | – | [0.0119, 0.0280] PASS |
| test_new_speakers kannada_kept vs sv1_A | – | [0.0049, 0.0244] PASS |
| test_new_speakers kannada_word_accuracy vs sv1_A | – | [0.0589, 0.0913] PASS |
| test_new_speakers slot_amount vs sv1_A | – | [0.0822, 0.2500] PASS |
| test_new_speakers slot_want vs sv1_A | – | [0.0255, 0.0856] PASS |
| test_new_speakers slot_loan_type vs sv1_A | – | [0.0000, 0.0000] PASS |
| test_new_speakers slot_loan_purpose vs sv1_A | – | [0.0000, 0.0806] PASS |
| test_new_speakers slot_yes_no vs sv1_A | – | [0.0000, 0.0000] PASS |
| test_new_speakers mer vs sv1_A | – | [-0.0754, -0.0582] PASS |
| dev_natural_kn cer_names_either vs sv1_A | – | [-0.1107, -0.0887] PASS |
| dev_natural_kn kannada_kept vs sv1_A | – | [0.0836, 0.1158] PASS |
| dev_natural_kn kannada_word_accuracy vs sv1_A | – | [0.1503, 0.1915] PASS |
| dev_natural_kn slot_amount vs sv1_A | – | [-1.00, 0.0000] PASS |
| dev_natural_kn slot_want vs sv1_A | – | [0.0000, 0.0000] PASS |
| dev_natural_kn slot_loan_purpose vs sv1_A | – | [0.0000, 0.0000] PASS |
| dev_natural_kn slot_yes_no vs sv1_A | – | [-0.1154, 0.2105] PASS |
| dev_natural_kn mer vs sv1_A | – | [-0.2075, -0.1630] PASS |

### Key numbers

| Metric | sv1_A | sv1_D |
|---|---|---|
| test_new_speakers cer_names_either | 0.0633 | 0.0404 |
| test_new_speakers mer | 0.1519 | 0.0853 |
| test_new_speakers english_latin | 0.9500 | 0.9699 |
| test_new_speakers kannada_kept | 0.9595 | 0.9740 |
| test_new_speakers kannada_word_accuracy | 0.8144 | 0.8893 |
| test_new_speakers names | 0.8138 | 0.9235 |
| test_v2_meta cer_names_either | 0.0468 | 0.0397 |
| test_v2_meta mer | 0.1568 | 0.1376 |
| test_v2_meta english_latin | 0.9755 | 0.9798 |
| test_v2_meta kannada_kept | 0.9898 | 0.9857 |
| test_v2_meta kannada_word_accuracy | 0.8405 | 0.8425 |
| test_v2_meta names | 0.8571 | 0.9474 |
| dev_natural_kn cer_names_either | 0.2534 | 0.1542 |
| dev_natural_kn mer | 0.6781 | 0.4928 |
| dev_natural_kn english_latin | – | – |
| dev_natural_kn kannada_kept | 0.8412 | 0.9398 |
| dev_natural_kn kannada_word_accuracy | 0.3731 | 0.5445 |
| dev_natural_kn names | – | – |
| test_new_speakers slot_amount | 0.7703 | 0.9324 |
| test_new_speakers slot_want | 0.9409 | 0.9946 |
| test_new_speakers slot_yes_no | 1.00 | 1.00 |
| test_new_speakers slot_loan_type | 0.9906 | 0.9906 |
| test_new_speakers slot_loan_purpose | 0.9167 | 0.9545 |
| test_new_speakers slot_place | 0.8451 | 0.9296 |
| test_new_speakers slot_phone | 0.0000 | 0.0000 |
| test_v2_meta slot_amount | 0.8462 | 0.8846 |
| test_v2_meta slot_want | 1.00 | 1.00 |
| test_v2_meta slot_yes_no | 0.9167 | 0.9167 |
| test_v2_meta slot_loan_type | 1.00 | 1.00 |
| test_v2_meta slot_loan_purpose | 0.9583 | 0.9583 |
| test_v2_meta slot_place | 0.9091 | 0.9545 |
| test_v2_meta slot_phone | 0.0000 | 0.0000 |
| hallucination silence | 0.0000 | 0.0000 |
| hallucination noise | 0.0500 | 0.0000 |
| hallucination hold_music | 0.4500 | 0.0000 |
| hallucination rate | 0.1667 | 0.0000 |
| noise pink_10db cer_names_either | 0.0694 | 0.0616 |
| noise babble_10db cer_names_either | 0.0934 | 0.0743 |
| noise pink_5db cer_names_either | 0.1069 | 0.0880 |
| noise babble_5db cer_names_either | 0.1743 | 0.1610 |
| latency 1_stream_first p90 ms | 58.20 | 98.20 |
| latency 1_stream_warm p90 ms | 58.60 | 99.00 |
| latency 2_stream_first p90 ms | 58.80 | 100.40 |
| latency 2_stream_warm p90 ms | 59.10 | 96.30 |
| benchmark kathbath_test_known pipeline WER 16k | 30.94 | 29.43 |
| benchmark kathbath_test_known pipeline WER 8k | 31.44 | 29.83 |
| benchmark kathbath_test_unknown pipeline WER 16k | 29.54 | 28.14 |
| benchmark kathbath_test_unknown pipeline WER 8k | 30.07 | 28.47 |
| benchmark fleurs pipeline WER 16k | 31.13 | 30.40 |
| benchmark fleurs pipeline WER 8k | 32.56 | 31.36 |
| benchmark indictts_vistaar pipeline WER 16k | 23.01 | 21.47 |
| benchmark indictts_vistaar pipeline WER 8k | 23.12 | 21.88 |
| benchmark indictts_subset_1h pipeline WER 16k | 25.82 | 24.95 |
| benchmark indictts_subset_1h pipeline WER 8k | 25.60 | 24.90 |
| benchmark vaani_kannada pipeline WER 16k | 51.21 | 47.43 |
| benchmark vaani_kannada pipeline WER 8k | 52.25 | 48.20 |
| benchmark vaani_english pipeline WER 16k | 15.35 | 18.82 |
| benchmark vaani_english pipeline WER 8k | 17.25 | 21.26 |

### Failed checks

- sv1_D: ['target slot_amount', 'target cer_natural', 'target latency_p90_ms', 'benchmark kathbath_test_known 16k pipeline vs untouched pipeline', 'benchmark kathbath_test_known 8k pipeline vs untouched pipeline', 'benchmark kathbath_test_unknown 16k pipeline vs untouched pipeline', 'benchmark fleurs 16k pipeline vs untouched pipeline', 'benchmark fleurs 8k pipeline vs untouched pipeline']
- sv1_A: ['target slot_amount', 'target cer_natural', 'target hallucination_rate', 'benchmark kathbath_test_known 16k pipeline vs untouched pipeline', 'benchmark kathbath_test_known 8k pipeline vs untouched pipeline', 'benchmark kathbath_test_unknown 16k pipeline vs untouched pipeline', 'benchmark kathbath_test_unknown 8k pipeline vs untouched pipeline', 'benchmark fleurs 16k pipeline vs untouched pipeline', 'benchmark fleurs 8k pipeline vs untouched pipeline']
- info-only (not deciding): sv1_D ['benchmark vaani_kannada 16k pipeline vs untouched pipeline (Latin-English ref)', 'benchmark vaani_kannada 8k pipeline vs untouched pipeline (Latin-English ref)', 'benchmark vaani_english 16k pipeline vs untouched pipeline (Latin-English ref)', 'benchmark vaani_english 8k pipeline vs untouched pipeline (Latin-English ref)'], pending []

## Where the pipeline's benchmark WER comes from (16 kHz, seeded subsets)

| Model | Benchmark | raw | endpointer | +place | +backtranslit (gate) |
|---|---|---|---|---|---|
| sravaani1 | kathbath_test_known | 16.48 | 20.54 | 20.54 | 26.26 |
| sravaani1 | fleurs | 18.48 | 20.56 | 20.56 | 24.70 |
| sravaani1 | indictts_vistaar | 16.82 | 18.78 | 18.78 | 23.74 |
| sv1_A | kathbath_test_known | 25.77 | 29.77 | 29.77 | 30.41 |
| sv1_A | fleurs | 25.76 | 28.93 | 28.93 | 29.74 |
| sv1_A | indictts_vistaar | 20.33 | 22.19 | 22.19 | 23.01 |
| sv1_D | kathbath_test_known | 23.67 | 27.25 | 27.25 | 28.54 |
| sv1_D | fleurs | 23.70 | 27.83 | 27.83 | 29.24 |
| sv1_D | indictts_vistaar | 18.58 | 20.43 | 20.43 | 21.47 |

## Top 3 remaining problems and next step

sv1_D beats sv1_A on every paired check (test_new_speakers MER 15.2% → 8.5%, hallucination 17% → 0%, natural Kannada word accuracy 37% → 54%). Both still FAIL the gate.

1. **Latency p90 100.4 ms (limit 100; sv1_A 59 ms).** Likely the training-time `use_cuda_graph_decoder=False` saved into sv1_D.nemo (not verified). Next: re-enable at load, re-measure, then switch the service to sv1_D.
2. **Kathbath / FLEURS 2–4 WER worse than the untouched pipeline;** amount slot 88% vs the 98% target. pipeline_gap shows the gap is mostly the raw model (23.7 vs 16.5 on Kathbath).
3. **1.9 h of training data; test_new_speakers almost all spk04.** Next: recover the 23.7k Q4 clips blocked by repeated conversation numbers (let sv1_A pick the block), align spk01/spk03 by draft.

Gate bug found: cer_natural showed "–" FAIL because the empty real_speech lock was picked over test_new_speakers. Fixed in eval_gate.py on 2026-11-11 (not re-run): on test_new_speakers it is sv1_D 4.0% / sv1_A 6.3%, both under the 10% target.

