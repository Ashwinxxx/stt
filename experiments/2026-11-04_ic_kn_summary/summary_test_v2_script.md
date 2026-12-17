# IndicConformer fine-tune: test_v2_script (locked), + back-transliteration

B = ic_kn_A2 recipe (dev val_wer: ic_kn_A1 0.0862, ic_kn_A2 0.0450) + 283 auto-agreed labels


## tel

| metric | untouched | ic_kn_A1 | ic_kn_A2 | ic_kn_B |
|---|---|---|---|---|
| English-in-Latin (C) | 0.716 | 0.894 | 0.902 | 0.913 |
| CER names-either (C) | 0.154 | 0.076 | 0.068 | 0.062 |
| names (C) | 0.866 | 0.836 | 0.851 | 0.895 |
| numbers (C) | 0.714 | 0.714 | 0.714 | 0.714 |
| loan terms (C) | 1.000 | 1.000 | 1.000 | 1.000 |
| want/don't-want accuracy (all) | 1.000 | 1.000 | 1.000 | 1.000 |
| want/don't-want FLIPS (all) | 0 | 0 | 0 | 0 |
| want/don't-want missed (all) | 0 | 0 | 0 | 0 |
| clips with want/don't-want in ref | 29 | 29 | 29 | 29 |
| CER names-either (A, agent) | 0.118 | 0.078 | 0.064 | 0.066 |
| CER strict (A, agent) | 0.126 | 0.087 | 0.073 | 0.075 |
| CER raw output (A, agent) | 0.591 | 0.579 | 0.579 | 0.579 |
| latency_median_ms | 158 | 176 | 164 | 162 |
| golden English-in-Latin | 0.846 | 0.846 | 0.692 | 0.846 |
| golden CER names-either | 0.087 | 0.110 | 0.150 | 0.087 |

## clean

| metric | untouched | ic_kn_A1 | ic_kn_A2 | ic_kn_B |
|---|---|---|---|---|
| English-in-Latin (C) | 0.749 | 0.876 | 0.894 | 0.913 |
| CER names-either (C) | 0.120 | 0.080 | 0.070 | 0.060 |
| names (C) | 0.866 | 0.836 | 0.866 | 0.895 |
| numbers (C) | 0.571 | 0.714 | 0.714 | 0.714 |
| loan terms (C) | 1.000 | 1.000 | 1.000 | 1.000 |
| want/don't-want accuracy (all) | 1.000 | 1.000 | 1.000 | 1.000 |
| want/don't-want FLIPS (all) | 0 | 0 | 0 | 0 |
| want/don't-want missed (all) | 0 | 0 | 0 | 0 |
| clips with want/don't-want in ref | 29 | 29 | 29 | 29 |
| CER names-either (A, agent) | 0.112 | 0.076 | 0.070 | 0.069 |
| CER strict (A, agent) | 0.121 | 0.085 | 0.078 | 0.077 |
| CER raw output (A, agent) | 0.588 | 0.580 | 0.580 | 0.581 |
| latency_median_ms | 148 | 165 | 157 | 158 |
| golden English-in-Latin | 0.846 | 0.846 | 0.846 | 0.846 |
| golden CER names-either | 0.087 | 0.110 | 0.121 | 0.087 |

## Gate: agent-clip CER must not get worse

- ic_kn_A1: PASS
- ic_kn_A2: PASS
- ic_kn_B: PASS
