# IndicConformer fine-tune: test_v2_meta (locked), + back-transliteration

B = ic_kn_A2 recipe (dev val_wer: ic_kn_A1 0.0862, ic_kn_A2 0.0450) + 283 auto-agreed labels


## tel

| metric | untouched | ic_kn_A1 | ic_kn_A2 | ic_kn_B |
|---|---|---|---|---|
| English-in-Latin (C) | 0.760 | 0.907 | 0.917 | 0.922 |
| CER names-either (C) | 0.184 | 0.096 | 0.088 | 0.085 |
| names (C) | 0.730 | 0.754 | 0.762 | 0.779 |
| numbers (C) | 0.619 | 0.714 | 0.714 | 0.714 |
| loan terms (C) | 0.950 | 1.000 | 0.950 | 0.900 |
| want/don't-want accuracy (all) | 1.000 | 1.000 | 1.000 | 1.000 |
| want/don't-want FLIPS (all) | 0 | 0 | 0 | 0 |
| want/don't-want missed (all) | 0 | 0 | 0 | 0 |
| clips with want/don't-want in ref | 63 | 63 | 63 | 63 |
| CER names-either (A, agent) | 0.188 | 0.122 | 0.114 | 0.110 |
| CER strict (A, agent) | 0.193 | 0.127 | 0.119 | 0.117 |
| CER raw output (A, agent) | 0.633 | 0.619 | 0.621 | 0.622 |
| latency_median_ms | 165 | 166 | 155 | 151 |
| golden English-in-Latin | 0.846 | 0.846 | 0.692 | 0.846 |
| golden CER names-either | 0.087 | 0.110 | 0.150 | 0.087 |

## clean

| metric | untouched | ic_kn_A1 | ic_kn_A2 | ic_kn_B |
|---|---|---|---|---|
| English-in-Latin (C) | 0.792 | 0.895 | 0.914 | 0.919 |
| CER names-either (C) | 0.140 | 0.099 | 0.086 | 0.086 |
| names (C) | 0.770 | 0.738 | 0.795 | 0.787 |
| numbers (C) | 0.619 | 0.714 | 0.714 | 0.714 |
| loan terms (C) | 1.000 | 1.000 | 0.950 | 0.950 |
| want/don't-want accuracy (all) | 1.000 | 1.000 | 1.000 | 1.000 |
| want/don't-want FLIPS (all) | 0 | 0 | 0 | 0 |
| want/don't-want missed (all) | 0 | 0 | 0 | 0 |
| clips with want/don't-want in ref | 63 | 63 | 63 | 63 |
| CER names-either (A, agent) | 0.171 | 0.117 | 0.106 | 0.112 |
| CER strict (A, agent) | 0.176 | 0.122 | 0.114 | 0.119 |
| CER raw output (A, agent) | 0.633 | 0.623 | 0.620 | 0.625 |
| latency_median_ms | 159 | 167 | 146 | 148 |
| golden English-in-Latin | 0.846 | 0.846 | 0.846 | 0.846 |
| golden CER names-either | 0.087 | 0.110 | 0.121 | 0.087 |

## Gate: agent-clip CER must not get worse

- ic_kn_A1: PASS
- ic_kn_A2: PASS
- ic_kn_B: PASS
