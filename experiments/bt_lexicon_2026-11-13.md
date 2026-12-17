# Back-transliteration: data-driven Kannada lexicon instead of hand-written lists (2026-11-13)

## Update: owner decisions applied (final setting)

**Rule from now on:** no rule is ever written for a single observed mistake. Mistakes become regression tests and are fixed through data.

1. **Suffix-aware lookup (generic).** For a word ending in a Kannada case suffix, the stem decides when the data marks the stem English and the whole word is rare as Kannada next to it: Kannada uses < 0.5 × the stem's English uses.
   - ಲೋನ್ಗೆ (4 Kannada uses) vs ಲೋನ್ (337 English) → loanಗೆ.
   - ಸಿಟಿಗೆ → cityಗೆ.
   - ಬಾಡಿಗೆ (rent: 200 Kannada) vs ಬಾಡಿ (224 English) stays Kannada.

   A word's own evidence now comes before the clipped-form back-off (ಫಿಫ್ಟೀನ್ → fifteen).
2. **Hand conversion maps replaced by `configs/product_vocab.yaml`,** generated only by `scripts/build_product_vocab.py` from the coverage spec:
   - English number words one–ninety-nine, hundred, thousand.
   - lakh / lakhs / crore / crores.
   - The English terms of LOAN_QUESTIONNAIRES "Domain vocabulary". Romanised Kannada is filtered out by data: khata, koti, laksha, savira, varsha, e-swathu, Udyam.

   Vocabulary words are always in the phonetic index, count as strong matches, win ties (ಲಾಕ್ಸ್ → lakhs, not locks; aspirate spellings like kh share the plain key) and take the labels' casing (WhatsAppಗೆ, CIBIL score).
3. **Tests:** the ಕೆನ್ → can test was dropped, and "hand list default" became `test_default_is_the_auto_lexicon`. **All 367 unit tests pass.**

**Final measurement**, configured setting vs the old hand lists, on the same raw model outputs. "Real wrong" means the word is not marked English by the data, such as ಬಾಡಿಗೆ → body. "Ref-style" means the data marks the word English, so converting it is right by the STYLE_GUIDE even though an IndicVoices reference spells it in Kannada script.

| Set / model | English in Latin | Kannada kept | Right conversions | Real wrong | Ref-style |
|---|---|---|---|---|---|
| dev_script / sv1_A | 98.10 → 98.10 | 99.28 → 99.28 | 1 → 1 | 0 → 0 | 0 → 0 |
| dev_natural_kn / sv1_E2 | – | 94.12 → 94.20 | 0 → 0 | **18 → 9** | 4 → 8 |
| dev_natural_kn / sv1_D | – | 93.98 → 93.88 | 0 → 0 | **18 → 10** | 3 → 15 |
| test_v2_meta / sv1_E2 | 97.12 → 97.12 | 98.36 → 98.36 | 1 → 1 | 0 → 0 | 0 → 0 |
| test_v2_script / sv1_E2 | 97.52 → 97.52 | 98.34 → 98.34 | 1 → 1 | 0 → 0 | 0 → 0 |
| test_new_speakers / sv1_E2 | 96.33 → 96.36 | 97.04 → 97.04 | 8 → 8 | 2 → 2 | 0 → 0 |
| test_v2_meta / sv1_D | 97.98 → 97.98 | 98.57 → 98.57 | 8 → 6 | 0 → 0 | 0 → 0 |
| test_v2_script / sv1_D | 98.14 → 98.14 | 98.61 → 98.61 | 6 → 5 | 1 → 1 | 0 → 0 |
| test_new_speakers / sv1_D | 96.99 → 96.96 | 97.40 → 97.51 | 9 → 4 | 3 → 1 | 0 → 0 |

The remaining wrong conversions on test (both models): ನಿಹಾ → neha, ರಾಜಾಜಿನಗರಅಲ್ಲಿ → rajajinagarಅಲ್ಲಿ, ಹೇಳಿದ್ದೀರಿ → delivery (new), ಪಾಟೇಲ್ → patel. Gone: ವಿಸ್ತೀರ್ಣ → western ×2, ಸುಮಿತ್ರ → sumitra. Numbers: `experiments/2026-11-13_bt_lexicon_final.json`.

**Regression list, real audio through the gate pipeline (GPU):**

| Case | sv1_E2 (v1) | sv1_D |
|---|---|---|
| rm001 "two crores" | FAIL (model: "two clos") | pass (safety net: "two cross" → crores) |
| rm002 "turnover around ಒಂದು crore" | FAIL (no crore in data) | FAIL (no crore in data) |
| rm003 ನಂಗೆ / ನಂದು stay Kannada | pass | FAIL: the **model** wrote ನನ್ದು (another spelling); back-translit converted nothing |

None of the failures comes from back-translit. They are fixed through data (crore recordings, more natural speech), not rules.

The voice tool was restarted with this setting (http://127.0.0.1:8090).

---

*Earlier sections below: the first tuning pass (before the owner's decisions).*

CPU only, no training, nothing committed. Numbers: `experiments/2026-11-13_bt_lexicon.json` (grid, chosen, recommended) and `experiments/2026-11-13_kannada_lexicon.json` (lexicon counts).

## 1. Auto lexicon (`scripts/build_kannada_lexicon.py`, regenerate whenever data changes)

Sources:
- **IndicVoices Kannada train split:** 4.08 M word uses. dev_natural_kn comes from the separate valid split.
- **Our training labels:** auto_v6, 31 k uses.
- **Script lines:** 86 k uses. 10,253 lines are dropped because they are dev or test references.

For each word the lexicon counts Kannada uses and English uses. "English" comes from the data itself: IndicVoices tags English words ("ಪ್ಯಾಂಟು [pant]"). A tag counts only when it sounds like the word, or like the word's stem before a Kannada case suffix, so noise tags like [noise] never count. In total, 348,809 English tags were found on 30,215 words. The output is 458,589 words in `data/work/labels/kannada_lexicon_auto.json` (git-ignored).

| Word | Kannada uses | English uses | Result |
|---|---|---|---|
| ನಂಗೆ | 2,432 | 3 | protected |
| ನಂದು | 536 | 0 | protected |
| ಹಾಂ | 39,875 | 22 | protected |
| ಓಕೆ | 765 | 7,734 | converts (okay) |
| ಲೋನ್ | 146 | 337 | converts (loan) |
| ಡಾಕ್ಯುಮೆಂಟ್ಸ್ | 38 | 98 | converts (documents) |

Frequency alone is not enough: IndicVoices writes English loanwords in Kannada script, so ಲೋನ್ and ಫೋನ್ are frequent there. **Rule:** a word is never converted when it has ≥ T Kannada uses **and** the data marks it English in < S of its uses. A clipped form (final ್) inherits its full form's protection (ಬೇಡ್ → ಬೇಡ, which has 1,124 uses).

In auto mode **no hand list is read**: not the `kannada_lexicon.yaml` words and stems (ಬೇಕ / ಬೇಡ), not `backconvert_never`, not the script-word set, guard or natural-Kannada list. With `fixed_maps: false`, the curated loanword and function-word conversion maps are off as well; only the learned list and strong phonetic matches convert.

## 2. Conversion rule

A word converts only with a **strong English phonetic match** (unchanged tuned settings) **and** if it is not in the auto lexicon. The optional neighbour rule (convert only next to a Latin or converting word) was tuned but is off; see below.

## 3. Tuning (dev only) and test

- **Dev:** dev_script (156 clips, sv1_A raw drafts) and dev_natural_kn (584 clips, sv1_E2 and sv1_D raw gate outputs).
- **Grid:** T ∈ {2, 3, 5, 10}, S ∈ {0.25, 0.5}, neighbour on/off, maps on/off.
- **Rule, fixed before running:** dev English in Latin no lower than BEFORE, then the fewest dev wrong conversions. A conversion is **wrong** when the Latin word is not in the reference (for example ನಂಗೆ → name).

**Dev:**

| | Wrong conversions (dev_natural_kn, both models) | dev_script English in Latin | Kannada kept (natural, E2 / D) |
|---|---|---|---|
| BEFORE (hand lists + natural list) | 41 | 98.1% | 94.20 / 93.95% |
| Dev rule pick: T 3, S 0.5, **neighbour on**, no maps | **6** | 98.1% | 94.5 / 94.4% |
| **Recommended: T 2, S 0.5, neighbour off, no maps** | **30** | 98.1% | 94.32 / 94.05% |

Most of the BEFORE errors were garbage on natural Kannada: ಹಾವಿಗೆ → haveri, ಅಡ್ಗಿದ್ → added, ಬಿಳ್ತಾವ್ → below, ಶಿಷ್ಟ್ → chest. Part of what still counts as "wrong" is a reference artefact: IndicVoices references write English in Kannada script, so ಮ್ಯಾಮ್ → mam counts as wrong.

**Why not the dev pick:** the neighbour rule keeps a lone loanword between Kannada words in Kannada script. "ನಂಗೆ ಲೋನ್ ಬೇಕು" stays ಲೋನ್, and the existing back-translit unit tests fail (12). The dev sets contain almost no such cases, because our models write English in Latin, so dev can't see this cost. The recommended setting is the best one without the neighbour rule.

**Test, recommended setting vs BEFORE** (raw gate outputs re-post-processed: place names → unit safety net → back-translit):

| Set / model | English in Latin | Kannada kept | CER names-either | Right conversions | Wrong conversions |
|---|---|---|---|---|---|
| test_v2_meta / sv1_E2 | 97.12 → 97.12 | 98.36 → 98.36 | 3.92 → 3.92 | 1 → 1 | 0 → 0 |
| test_v2_script / sv1_E2 | 97.52 → 97.52 | 98.34 → 98.34 | 2.49 → 2.49 | 1 → 1 | 0 → 0 |
| test_new_speakers / sv1_E2 | 96.33 → 96.33 | 97.04 → 97.04 | 4.07 → 4.07 | 7 → 7 | 2 → 2 |
| test_v2_meta / sv1_D | 97.98 → 97.98 | 98.57 → 98.57 | 3.97 → 3.97 | 7 → 6 | 0 → 0 |
| test_v2_script / sv1_D | 98.14 → 98.14 | 98.61 → 98.61 | 2.68 → 2.68 | 6 → 5 | 1 → 1 |
| test_new_speakers / sv1_D | 96.96 → 96.96 | 97.51 → 97.51 | 4.03 → 4.03 | 4 → 4 | 1 → 1 |

For v1 (sv1_E2) **the test sets are unchanged**: on telephone test speech, the models rarely leave words in Kannada script for back-translit to touch. The gain shows on natural Kannada, where wrong conversions fall from 41 to 30. The remaining wrong conversions on test (both models together): ನಿಹಾ → neha, ರಾಜಾಜಿನಗರಅಲ್ಲಿ → rajajinagarಅಲ್ಲಿ, ಹೇಳಿದ್ದೀರಿ → delivery, ಪಾಟೇಲ್ → patel.

## 4. Regression tests (cases only; no rule written for them)

`tests/regression/real_mistakes.yaml` now has three cases. Checked on the saved voice-tool text with the new back-translit:

| Case | Clip | Check | sv1_E2 | sv1_D |
|---|---|---|---|---|
| rm001 | 2026-11-13 11:20 | "two crores" | (needs the gate run) | (needs the gate run) |
| rm002 | 20261113_164719_822 | "turnover around ಒಂದು crore" | FAIL ("turnoor around drow") | FAIL ("turnoor aro") |
| rm003 | same clip | ನಂಗೆ / ನಂದು stay Kannada (never "name") | pass | pass |

rm002 needs crore training data (the amount recordings), not a back-translit change.

## 5. What changes, and what you decide

- **Config:** `configs/backtranslit.yaml` now has `protection: auto` with `{min_kannada: 2, max_english_share: 0.5, neighbour: false, fixed_maps: false}`. `protection: hand` restores the old lists. The service, gate and voice tool pick this up at their next start; the running voice tool still uses the old rule.
- **Code:** `BackTransliterator.use_auto_lexicon()` and `is_kannada()` (clipped-form back-off). Hand mode is unchanged.
- **Unit tests:** `tests/unit/test_backtranslit_auto.py` is new (ನಂಗೆ / ನಂದು / ಬೇಡ್ stay, loanwords between Kannada words convert). **5 old tests now fail, all encoding hand-list behaviour:**
  - ಫಿಫ್ಟೀನ್ → fifteen
  - ಲಾಕ್ಸ್ → lakhs (only the hand map knew it)
  - ಕೆನ್ → can (only the hand map knew it)
  - ಲೋನ್ಗೆ → loanಗೆ (our own script lines write ಲೋನ್ಗೆ in Kannada 4 times, so the data protects it)
  - "the default protection is the hand list"
- **For you to decide:**
  - Update or retire those 5 tests?
  - Turn the conversion maps back on (`fixed_maps: true`: lakhs and can convert again, test unchanged)? Those maps are hand-written conversion lists.
  - Should the neighbour rule come back once real-call data shows how often lone loanwords occur?
