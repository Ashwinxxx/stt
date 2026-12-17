# Plan: sv1_D (not started; 2026-11-10)

**Goal.** sv1_A's recipe on ~30 times more labelled Kanglish: the Q4 role-play recordings, auto-labelled from the
script PDFs exactly as before. It replaces sv1_A only if it passes the full evaluation gate.

**Recipe** (configs/finetune/sv1_D.yaml): from the verified SraVaani-1.0 rebuild; top 2 encoder layers + decoder +
joint; LR 5e-5; effective batch 32 (2 x 16); fp16 mixed precision; today's memory fix (8 s clip cap, PyTorch limited
to 88 % of the 6 GB card); repeat cap 3 per sentence; best dev checkpoint (validated twice per epoch).

**Data.**
| Source | Hours (estimate) | Note |
|---|---|---|
| Existing script labels (auto_v2) | 0.9 | as sv1_A2 |
| Q4: spk01, spk02, spk07 | ~20 (of 22 new) | after labelling; B-series excluded (no script) |
| Q4: spk05, spk06 | ~5 (of 6.4 new) | conversations in no test set only |
| IndicVoices Kannada (optional) | 2 | seeded sample; dropped if the gate shows no gain |
| **Never** | | spk03, spk04 (test_new_speakers), any test conversation, any benchmark audio |
The leakage guard checks every training clip against all locked test sets, the 24,501 benchmark hashes and the
9,307 held-out speaker hashes.

**Time on the RTX 3050** (measured: the sv1_A recipe ~1.7 min per epoch per hour of audio at batch 4; today's
batch 2 x 16 with the memory cap ~2.2 min): ~32 h of audio -> **~70 min per epoch**. Expected best around epoch 4-6,
early stop 2 epochs later: **~7-9 h** (at most 10 epochs = ~12 h). Plus labelling (~1 h GPU for ~28 h of audio at
~60x real time) and the gate (~1.5 h).

**Judged by** the full gate (configs/eval_gate.yaml), with the headline new-speaker number from
test_new_speakers. test_v2_meta / test_v2_script are reported as "seen speakers" (spk05, spk06 and spk01 recorded
some of those conversations).

**Risks.** Q4 labels come from the script, so speakers' improvisations are label noise (as before). More script data
may strengthen the script prior seen in sv1_A2 (script words where the speaker said something else): watch Kannada-only
and natural-speech results (dev_natural_kn, test_new_speakers) and keep the IndicVoices share if it helps there.
