# sv1_E vs sv1_D (main): summary, 2026-11-12

**sv1_E is not promoted. The model is not committed.** Both models were evaluated with gate v2, the CUDA-graph decoder on and fp32. Gate verdicts: sv1_E **FAIL**, sv1_D **FAIL**. Both fail on the same checks: the slot_amount target, and Kathbath/FLEURS against the untouched pipeline.

Sources: `experiments/2026-11-12_gate_sv1_E.json`, `experiments/gate_report_2026-11-12.md`,
`experiments/2026-11-12_pipeline_gap.json`, `experiments/2026-11-12_latency/`, `experiments/2026-11-12_sv1_E/`.

## Training

| | sv1_D | sv1_E |
|---|---|---|
| Data | auto_v3, 1.92 h | auto_v5, 8.12 h (Q4 verified 1.11, Q4 unlocked 2.29, pseudo 2.0, Q1-Q3 script 0.59, IndicVoices 1.92, empty 0.21) |
| Recipe | top 2 encoder layers + decoder + joint, LR 5e-5 -> 1e-6, effective batch 32, 8 s cap | same, but **fp32** training (sv1_D: 16-mixed) |
| Epochs / best | – | 11 run (early stop, patience 4); best = epoch 6 |
| Selection (mean WER: scripted dev, dev_natural_kn) | – | 0.2426 (scripted dev 5.2%, dev_natural_kn 43.3%) |
| Time, GPU | – | 121 min, peak 4.0 GiB allocated / 5.1 GiB reserved (88% limit held) |
| Leakage guard | PASS | PASS (dry run) |

## Side by side (8 kHz telephone, whole pipeline)

Paired 95% CIs (sv1_E − sv1_D) are from the gate. ✔ means the CI excludes 0 in sv1_E's favour, ✘ means it excludes 0 against sv1_E, and · means the CI includes 0 (no clear difference).

| Metric | sv1_D | sv1_E | |
|---|---|---|---|
| **test_new_speakers** (1,051 clips, spk03/spk04) MER | 8.5% | **7.0%** | ✔ [-2.3, -0.8] pts |
| test_new_speakers CER (names either) | 4.0% | **3.2%** | ✔ |
| test_new_speakers Kannada word accuracy | 88.9% | **90.6%** | ✔ |
| test_new_speakers Kannada kept | 97.4% | **98.5%** | ✔ |
| test_new_speakers English in Latin | 97.0% | 97.0% | · |
| test_new_speakers names | 92.3% | 93.1% | – |
| **Amounts**: test_new_speakers | 93.2% | **97.3%** | · [-1.2, +11.7] |
| Amounts: test_v2_meta (gate target ≥ 98%) | 88.5% (23/26) | 88.5% (23/26) | · |
| Amounts: test_v2_script | 100% | 100% | · |
| **Want / don't want**: test_new_speakers | 99.5% | 99.5% | · |
| Want: test_v2_meta / script | 100% / 100% | 100% / 100% | · |
| **Places**: test_new_speakers | 93.0% | **98.6%** | – |
| Places: test_v2_meta (22) | 95.5% | **86.4%** | – (−2 clips) |
| Places: test_v2_script (13) | 100% | **92.3%** | – (−1 clip) |
| Loan purpose: test_v2_script (25) | 100% | **88.0%** | · [-27.3, 0] |
| Names: test_v2_meta / script | 94.7% / 98.6% | **90.2% / 95.8%** | – |
| test_v2_meta MER | 13.8% | **10.4%** | ✔ |
| test_v2_script MER | 12.5% | **9.6%** | ✔ |
| **Natural Kannada** (dev_natural_kn, 584 clips) Kannada word accuracy | 54.4% | **58.4%** | ✔ [+2.4, +5.6] |
| dev_natural_kn MER | 49.3% | **45.2%** | ✔ |
| dev_natural_kn CER (names either) | 15.4% | **13.7%** | ✔ |
| **Hallucination** (silence / noise / hold music) | 0.0% | 0.0% | · |
| Noise: babble 5 dB amounts (15) | 40.0% | 33.3% | – |
| Noise: pink 5 dB amounts (15) | 66.7% | 73.3% | – |
| Calibration ECE | 0.18 | **0.14** | – |
| **Kathbath known** 16k / 8k WER (untouched 27.07 / 27.04) | 29.43 / 29.83 | 29.85 / 30.03 | worse by 0.4 / 0.2 |
| **Kathbath unknown** 16k / 8k | 28.14 / 28.47 | 28.51 / 28.74 | worse by 0.4 / 0.3; 8k now also FAIL |
| **FLEURS** 16k / 8k (untouched 26.38 / 27.69) | 30.40 / 31.36 | **29.49 / 30.10** | better by 0.9 / 1.3 (still FAIL) |
| IndicTTS Vistaar 16k / 8k | 21.47 / 21.88 | 21.98 / 22.91 | worse by 0.5 / 1.0 (still PASS) |
| **Vaani English** 16k / 8k (info only) | 18.78 / 21.18 | **45.03 / 47.30** | **much worse** |
| Vaani Kannada 16k / 8k (info only, Latin ref) | 49.58 / 49.86 | 52.10 / 52.53 | worse by 2.5 / 2.7 |
| **Latency** gate p90, 2 streams warm | 56.1 ms | 58.9 ms | both PASS (≤ 100) |
| Latency bench, 1 stream warm p50 / p90 | 43.9 / 52.0 ms | 43.0 / 51.5 ms | same |
| Latency bench, decoder p90 | 14.3 ms | 14.1 ms | same |

Columns marked "–" have no gate CI (the metric is not a paired check), or the set is too small to judge. A change of 1–2 clips on 13–25-clip sets is noise unless it repeats.

### Pipeline gap (300 clips per benchmark, 16 kHz, WER %)

| Model | Benchmark | raw | +endpointer | +place | +back-translit |
|---|---|---|---|---|---|
| sv1_D | Kathbath known | 23.67 | 27.25 | 27.25 | 28.54 |
| sv1_E | Kathbath known | 23.70 | 28.39 | 28.39 | 29.74 |
| sv1_D | FLEURS | 23.70 | 27.83 | 27.83 | 29.24 |
| sv1_E | FLEURS | 22.08 | 26.76 | 26.76 | 28.28 |
| sv1_D | IndicTTS Vistaar | 18.58 | 20.43 | 20.43 | 21.47 |
| sv1_E | IndicTTS Vistaar | 19.20 | 20.85 | 20.85 | 21.98 |

The untouched SraVaani-1.0 matches its 2026-11-10 run exactly (raw 16.48, final 26.26 on Kathbath). The endpointer still costs both models 4–5 points on Kathbath. sv1_E loses more there than sv1_D (+4.7 vs +3.6).

## What improved

- **Our telephone speech**, especially unseen speakers. On test_new_speakers, MER fell 8.5% → 7.0% and CER 4.0% → 3.2%. Kannada word accuracy rose 88.9% → 90.6%. All three are significant.
- **Natural Kannada** (dev_natural_kn): Kannada word accuracy rose 54.4% → 58.4% and MER fell 49.3% → 45.2%, both significant. This is the effect of the larger conversational IndicVoices share and of the spoken-ending pseudo labels.
- **MER on the scripted sets**: test_v2_meta 13.8% → 10.4% and test_v2_script 12.5% → 9.6%, both significant.
- **Amounts on new speakers**: 93.2% → 97.3%, though the CI includes 0. **Places on new speakers**: 93.0% → 98.6%.
- **FLEURS**: about 1 point better than sv1_D. Calibration is slightly better.
- **Unchanged**: want / don't want, hallucination 0%, latency.

## What got worse

1. **Vaani English: WER 18.8% → 45.0%.** This regression is serious. I re-ran 150 clips through the raw model to separate the model from the pipeline. sv1_D scored 15.8% WER and sv1_E 43.9%. sv1_E writes many English words **in Kannada script**: 258 tokens against 23 for sv1_D. It writes 25 of the 150 clips mostly in Kannada script (sv1_D: none), and it drops words (1,327 output tokens against 1,551; the references have 1,664). Our own sets do not show this: English in Latin is unchanged at 97–98%, because Kanglish English words come with Kannada around them. Pure English speech is what breaks.
   *Possible cause (not proven):* IndicVoices rose from 0.47 h to 1.92 h (3,047 clips). Its share of the data stayed about the same, about 24% in both runs. Its text is all in Kannada script, including the English loanwords. This run picked conversational IndicVoices first, and that speech is likely heavier in loanwords. The pseudo and Q4 sources still have 56–64% Latin tokens, so they look less likely to be the cause. A per-source check is needed before the next retrain. Clip-level outputs are in `data/work/diag/vaani_en_D_vs_E.json` (git-ignored).
   *Why it matters:* a customer who answers in full English, such as "I want a home loan of five lakhs", may get Kannada-script output. Back-translit then has to rescue it, and the slot extractors may miss it.
2. **Kannada benchmarks**: Kathbath known and unknown are 0.2–0.4 points worse, IndicTTS 0.5–1.0, and Vaani Kannada 2.5. Kathbath unknown 8k now fails too (28.74 vs a limit near 28.6). sv1_D passed it at 28.47.
3. **Small-set slot drops** on test_v2_meta and test_v2_script: places −2 and −1 clips, names about −4 points, loan purpose on the script set −3 of 25 clips. None is significant, and new speakers moved the other way. These are worth checking by ear before any promotion.
4. **The amount target is still not met.** test_v2_meta is 23/26 for both models, against a target of 98%. The extractor fixes and the amount recordings (sheet AT/AX) have not reached the gate yet.

## Bottom line

On our own calls, sv1_E is clearly better than sv1_D: new speakers, natural Kannada and MER all improve significantly. Amounts, wants, hallucination and latency are no worse. It is clearly worse on **pure English speech**, and slightly worse on public Kannada benchmarks. Before sv1_E could replace sv1_D, the Vaani English regression needs a fix. The first step is to find which source causes it. Candidate fixes are cutting IndicVoices back to about 0.5 h, back-transliterating the English loanwords in the IndicVoices labels to Latin, or adding some English-only telephone clips. Each needs a retrain, and none has been started.

## Notes on this run

- `scripts/pipeline_gap.py` did not turn off turn joining. Joined finals repeat text, so the chain's first pipeline_gap run showed endpointer WER of 75–170% for every model, including the untouched one. I fixed it with `join_window=0.0` (as in the gate) and re-ran it. The broken output was moved to `logs/2026-11-12_pipeline_gap_BROKEN_joined_finals.json`.
- `scripts/latency_bench.py` now writes to `experiments/<today>_latency/`, so the committed 2026-11-11 results are kept.
- The 2-stream max latency in the bench (8.4 s for sv1_E, 24 s for sv1_D) is a single stall that also appeared on 2026-11-11 (sv1_D 13.1 s, sv1_A 11.9 s). It is not new to sv1_E. p90 is unaffected.
- Uncommitted: `configs/finetune/sv1_E.yaml`, `scripts/run_sv1_E_chain.py`, `scripts/latency_bench.py`, `scripts/pipeline_gap.py`, and the new experiment files. Not committed: the model (`models/finetuned/sv1_E.nemo`, sha256 eac67061…).
