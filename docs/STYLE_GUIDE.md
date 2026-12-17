# Kanglish Transcription Style Guide

**Version 1.0 · 2026-11-02 · Status: APPROVED (pending native-speaker review of §5 examples and §12)**
All 10 decisions (Q1–Q10) approved. Native-speaker review of Kannada spellings still needed before annotator training.

This guide covers every reference transcript: human corrections in Label Studio, golden clips and the locked test set.
Model output is scored against transcripts written this way.
If an annotator is unsure, they follow the rule here, not their own preference. If no rule covers it, they flag the clip (§10).

---

## 1. Core principle

**Write what was said, in the script of the language it was said in.**

- Kannada words → Kannada script (ಕನ್ನಡ).
- English words → English letters, standard English spelling.
- Never translate. Never transliterate English into Kannada script, or Kannada into English letters.

| Audio (as heard) | ✅ Correct | ❌ Wrong |
|---|---|---|
| gold loan beku sir | `gold loan ಬೇಕು sir` | `ಗೋಲ್ಡ್ ಲೋನ್ ಬೇಕು ಸರ್` |
| hello madam, naanu Gagan Mysurininda message maadtiddeeni | `hello madam, ನಾನು ಗಗನ್ ಮೈಸೂರಿನಿಂದ message ಮಾಡ್ತಿದ್ದೀನಿ` | `Hello madam, naanu Gagan Mysurininda message maadtiddini` |
| nimma EMI eshtu | `ನಿಮ್ಮ EMI ಎಷ್ಟು` | `ನಿಮ್ಮ ಇಎಂಐ ಎಷ್ಟು` / `Your EMI how much` |

> Note on the brief's example "eradu laksha": by rule 1 the verbatim transcript is **`ಎರಡು ಲಕ್ಷ`** (Kannada script). Romanised Kannada never appears in references.

## 2. Two fields per clip

| Field | What it holds | Who produces it |
|---|---|---|
| `text` (verbatim) | Exactly what was spoken, in words, following this guide | Human annotator |
| `normalised` | `text` after the rule-based Kanglish normaliser: digits, ₹ amounts, % | Normaliser (Phase 8), never typed by hand |

Annotators **never write digits** in `text`, unless the speaker literally read out a code that can't be put into words (very rare; flag it).

## 3. Colloquial Kannada: write it as spoken

Write the spoken form, not the formal written form.

| Spoken | ✅ | ❌ (formal) |
|---|---|---|
| maadtiddeeni | `ಮಾಡ್ತಿದ್ದೀನಿ` | `ಮಾಡುತ್ತಿದ್ದೇನೆ` |
| beku | `ಬೇಕು` | — |
| illa | `ಇಲ್ಲ` | `ಇಲ್ಲವೇ` |
| hogbidi | `ಹೋಗ್ಬಿಡಿ` | `ಹೋಗಿಬಿಡಿ` |

Dialect forms are kept, never "corrected".

## 4. English words

1. **Standard spelling, even with Kannada pronunciation.** /lōn/ → `loan`, /bænku/ → `bank`, /ofees/ → `office`.
2. **Everyday borrowed words stay English:** `loan`, `bank`, `account`, `interest`, `sir`, `madam`, `ok`, `sorry`, `phone`, `call`, `documents`, `salary`, `branch`.
3. **Always lowercase**, except acronyms (§4.4) and brand names (§4.5). No capital on the first word. (Q4 approved.)
4. **Acronyms:** uppercase, no dots or spaces: `EMI`, `PAN`, `KYC`, `CIBIL`, `ATM`, `OTP`, `IFSC`, `GST`, `UPI`.
   Spelled out letter by letter ("E M I") → still `EMI`.
5. **Brand or product names** as the company writes them: `PhonePe`, `Google Pay`, `HDFC`, `SBI`.
6. **Indian-English number words** stay English: `two lakh`, `fifty thousand`, `ten percent`.

## 5. Mixed words: English stem + Kannada suffix

Kanglish often adds Kannada case endings or verb endings to English words. **Write the English stem in English letters and the Kannada suffix in Kannada script, as one word with no space:**

| Spoken | ✅ | ❌ |
|---|---|---|
| loan-ge | `loanಗೆ` | `loan ಗೆ`, `ಲೋನ್‌ಗೆ` |
| EMI-na | `EMIನ` | `EMI ನ` |
| bank-alli | `bankಅಲ್ಲಿ` | `bank ಅಲ್ಲಿ` |
| sir-ge | `sirಗೆ` | — |
| approve aagide | `approve ಆಗಿದೆ` | (two separate words: keep the space) |

A suffix joins the stem only when it's a bound ending (ಗೆ, ಅಲ್ಲಿ, ನ, ಇಂದ, ಉ, ಅನ್ನು, ಕ್ಕೆ, ದಿಂದ…). Free verbs (ಮಾಡು, ಆಗು, ಕೊಡು) stay separate words.
This applies to **all** English words, including brands and multi-word names: `WhatsAppಗೆ`, `Runamargaದಿಂದ`.
The principle is **verbatim**: we never change the spoken words, only the script. If the speaker fused the suffix onto the English word, we write it joined.
For per-word `lang` tags, a mixed word counts as **`en`** (tagged by its stem).

| More examples | ✅ |
|---|---|
| WhatsApp-ge | `WhatsAppಗೆ` |
| Runamarga-dinda | `Runamargaದಿಂದ` |
| CIBIL-alli | `CIBILಅಲ್ಲಿ` |
| account-ge | `accountಗೆ` |

## 6. Names and places

Use the script of the **surrounding language** (the words right around the name):

| Context | ✅ |
|---|---|
| Kannada sentence | `ನಾನು ಗಗನ್ ಬೆಂಗಳೂರಿಂದ` |
| English phrase | `my name is Gagan from Bangalore` |
| Fully mixed / unclear | default to **Kannada script** |

Spell the place as the speaker says it: `ಬೆಂಗಳೂರು` vs `Bangalore`, `ಮೈಸೂರು` vs `Mysore`. Don't swap one for the other.

## 7. Numbers (verbatim field)

Always words, in the language spoken. The normaliser turns them into digits later.

| Spoken | `text` | `normalised` (auto) |
|---|---|---|
| eradu laksha | `ಎರಡು ಲಕ್ಷ` | `2,00,000` |
| two lakh fifty thousand | `two lakh fifty thousand` | `2,50,000` |
| eradu laksha fifty thousand | `ಎರಡು ಲಕ್ಷ fifty thousand` | `2,50,000` |
| hattu percent | `ಹತ್ತು percent` | `10%` |
| aidu saavira EMI | `ಐದು ಸಾವಿರ EMI` | `5,000 EMI` |
| ondu crore | `ಒಂದು crore` | `1,00,00,000` |
| nine eight four five… (phone) | `nine eight four five …` | `9845…` |
| 12th (date) | `twelfth` / `ಹನ್ನೆರಡನೇ` | `12th` / `12ನೇ` |

`lakh` and `crore` are English words (Latin script) when spoken in English (*lakh*). They're Kannada (`ಲಕ್ಷ`, `ಕೋಟಿ`) when spoken in Kannada (*laksha*, *koti*).
Indian grouping (`2,00,000`) is used in the normalised field.

## 8. Fillers, hesitations, noise

**Keep** fillers. They're part of real speech, and scoring can include or exclude them (§9).

Closed filler set (Latin script, exactly these spellings):

| Filler | Use for |
|---|---|
| `haan` | yes / agreement (haan, haa, ha) |
| `hmm` | hmm, mm, mhm |
| `aa` | aa, aaa (Kannada hesitation) |
| `uh` | uh, er |
| `um` | um |
| `ah` | ah, oh (surprise) |

Kannada-script equivalents (`ಹಾ`, `ಹೂಂ`) are **not** used for fillers, so they stay consistent.
`ok` / `okay` → always `ok` (an English word, not a filler).
`ಹೌದು` (*haudu*, yes) is a Kannada word, not a filler. It's written in Kannada.

**Other markers** (square brackets, lowercase, from this closed list only):

| Tag | Meaning |
|---|---|
| `[unclear]` | word(s) can't be made out. One tag per stretch. |
| `[noise]` | loud non-speech sound that covers speech |
| `[overlap]` | another speaker talks at the same time |

- **False starts / cut-off words:** write the fragment followed by `-`: `lo- loan`, `ನಾ- ನಾನು`.
- **Repetitions:** write each one: `sir sir`.
- **Background speakers:** don't transcribe them. Use `[overlap]` if they cover the main speaker.

## 9. Punctuation, spacing, encoding

- Punctuation is **optional and minimal**: `,` `?` `.` only. Scoring strips it.
- One space between words. No leading or trailing spaces.
- Unicode **NFC**. No zero-width joiners or non-joiners (ZWJ/ZWNJ) typed by hand. The tooling removes them.
- Standard Kannada digits are never used (`೧೨೩` ✗).

### Scoring normalisation (applied the same way to every model and to Deepgram)
1. Unicode NFC, remove ZWJ/ZWNJ
2. Lowercase Latin
3. Strip `, ? . ! " '` and the trailing `-` of fragments
4. Remove `[unclear]` `[noise]` `[overlap]`
5. Report two WER figures: **with fillers** and **without fillers** (fillers removed from both sides). **Headline metric = without fillers** (Q3 approved).
6. Collapse whitespace

## 10. When to flag a clip (Label Studio "flag" checkbox)
- Speaker unclear for most of the clip (more than 50% `[unclear]`)
- More than one main speaker
- **Hindi words** (e.g. *achha*, *theek hai*): write in Latin letters as spoken, tag `lang: hi`, and flag the clip. (Q5 approved. These are common in Bengaluru but rare enough that they need a flag for review.)
- Language other than Kannada, English or Hindi (e.g. Tamil, Telugu). Write it in its own script, and flag it.
- Personal data you think shouldn't be in the dataset (e.g. full card number). Transcribe it anyway and flag it. We decide later whether to mask it.
- **Phone, account and card numbers:** transcribe in full in `text` (the model needs digits). These are stored only in `data/` (never committed to git) and **always masked in logs, reports, history/PROGRESS.md and console output**. For the test set, prefer staff recordings with made-up numbers. (Q6 approved.)

## 11. Open decisions for your approval

| # | Question | Recommendation |
|---|---|---|
| Q1 | Mixed words: `loanಗೆ` (joined) vs `loan ಗೆ` (split)? | ✅ **Approved:** Joined. Applies to all English words including brands (`Runamargaದಿಂದ`, `WhatsAppಗೆ`). |
| Q2 | Fillers in Latin script (`haan`, `hmm`) for all speakers? | ✅ **Approved:** Yes, from a fixed list only. |
| Q3 | Headline metric: WER **without** fillers (fillers reported separately)? | ✅ **Approved:** Yes. Report both; headline = without fillers. |
| Q4 | Optional capital on the first word? Or all lowercase Latin? | ✅ **Approved:** All lowercase, except acronyms (`EMI`, `CIBIL`, `GST`, `PAN`, `BBMP`, `FSSAI`) and brand (`Runamarga`). |
| Q5 | Hindi words (e.g. *achha*, *theek hai*): Devanagari, Latin, or flag only? | ✅ **Approved:** Latin letters as spoken, tagged `lang: hi`. |
| Q6 | Phone, account and card numbers: transcribe in full, or mask in `text` as `[number]`? | ✅ **Approved:** Unmasked in training transcripts (model needs digits). Stored only in `data/` (never git). **Always masked in logs, reports, history/PROGRESS.md and console output.** Test set: prefer staff recordings with made-up numbers. |
| Q7 | *sir* / *madam*: Latin or Kannada script? | ✅ **Approved:** Always `sir` / `madam` in Latin. |
| Q8 | Brand: `Runamarga` (Latin) or Kannada script? | ✅ **Approved:** `Runamarga` in Latin everywhere. Exception to §6. |
| Q9 | *khata*: Kannada word `ಖಾತಾ`, or a fixed Latin term `khata`? | ✅ **Approved:** `ಖಾತಾ`. Letter before stays Latin: `A ಖಾತಾ`, `B ಖಾತಾ`, `E ಖಾತಾ`. |
| Q10 | *11A / 11B* in the verbatim field: spoken words or digits? | ✅ **Approved:** Write as spoken (`eleven A` or `ಹನ್ನೊಂದು A`). Normaliser outputs `11A`. |

## 12. Loan-call examples and domain vocabulary

Source: `docs/LOAN_QUESTIONNAIRES.md` (agent script, typed from handwritten notes). The notes are romanised; **references are not**.
The romanised notes show *what* is said. The audio decides *exactly how*: if the agent says ಮಾಡ್ಕೊಳಿ instead of ಮಾಡ್ಕೊಳ್ಳಿ, write what you hear (§3).
Mixed words below use the joined form (Q1). They change if you pick split.

> **Needs a native-speaker check.** I wrote the Kannada spellings below from the romanised notes. A fluent Kannada reader should check every line before v1.0.

### 12.1 Agent lines

| # | Notes (romanised) | Reference `text` |
|---|---|---|
| HL0 | Runamarga kadeinda namaskara sir/madam. Nimge yav loan beku? | `Runamarga ಕಡೆಯಿಂದ ನಮಸ್ಕಾರ sir. ನಿಮ್ಗೆ ಯಾವ್ loan ಬೇಕು?` |
| HL1 | Construction madoka / purchase madoka (kondkolloka)? | `construction ಮಾಡೋಕಾ, purchase ಮಾಡೋಕಾ?` / `… ಕೊಂಡ್ಕೊಳ್ಳೋಕಾ?` |
| HL2 | Yestu bekagide? | `ಎಷ್ಟು ಬೇಕಾಗಿದೆ?` |
| HL3 | Property yellide? | `property ಎಲ್ಲಿದೆ?` |
| HL4 | Yav khata? E khata / A khata (11A) / B khata (11B) | `ಯಾವ್ ಖಾತಾ? E ಖಾತಾ, A ಖಾತಾ, B ಖಾತಾ?` |
| HL5 | Nimge salary barutta / business yenadru ideya? | `ನಿಮ್ಗೆ salary ಬರುತ್ತಾ, business ಏನಾದ್ರು ಇದೆಯಾ?` |
| HL6 | EMI yestu kattokogutte? | `EMI ಎಷ್ಟು ಕಟ್ಟೋಕಾಗುತ್ತೆ?` |
| HL7 | Documents list kalistini, WhatsApp alli kalsi / illa namma manager call madtare. Yavag free irtira? | `documents list ಕಳಿಸ್ತೀನಿ, WhatsAppಅಲ್ಲಿ ಕಳ್ಸಿ, ಇಲ್ಲ ನಮ್ಮ manager call ಮಾಡ್ತಾರೆ. ಯಾವಾಗ್ free ಇರ್ತೀರಾ?` |
| HL-close | Ok sir, thank you. Namma manager number kalistini, save madkoli. | `ok sir, thank you. ನಮ್ಮ manager number ಕಳಿಸ್ತೀನಿ, save ಮಾಡ್ಕೊಳ್ಳಿ.` |
| PL1 | Salary yestide? | `salary ಎಷ್ಟಿದೆ?` |
| PL2 | Account ge barutte alva, salary? | `accountಗೆ ಬರುತ್ತೆ ಅಲ್ವಾ, salary?` |
| PL3 | Nimma credit score yestide andaju? | `ನಿಮ್ಮ credit score ಎಷ್ಟಿದೆ ಅಂದಾಜು?` |
| PL4 | Present EMI yavdadru kattidira? | `present EMI ಯಾವ್ದಾದ್ರು ಕಟ್ತಿದ್ದೀರಾ?` |
| PL5 | Loan yestu bekide eega? | `loan ಎಷ್ಟು ಬೇಕಿದೆ ಈಗ?` |
| BL2 | Neevu yenu business madtidira? | `ನೀವು ಏನು business ಮಾಡ್ತಿದ್ದೀರಾ?` |
| BL3 | Yestu varshadinda madtidira? | `ಎಷ್ಟು ವರ್ಷದಿಂದ ಮಾಡ್ತಿದ್ದೀರಾ?` |
| BL4 | Ok, monthly sales yestu agtide andaju? | `ok, monthly sales ಎಷ್ಟು ಆಗ್ತಿದೆ ಅಂದಾಜು?` |
| BL5 | Last year sales yestu laksha / koti agittu? | `last year sales ಎಷ್ಟು ಲಕ್ಷ, ಕೋಟಿ ಆಗಿತ್ತು?` |
| BL6 | Present loans yenadru ideya? | `present loans ಏನಾದ್ರು ಇದೆಯಾ?` |
| BL7 | Loan amount yestu beku eega? | `loan amount ಎಷ್ಟು ಬೇಕು ಈಗ?` |

### 12.2 Customer answers: verbatim vs normalised
These are illustrations of the rules, not real call data.

| Spoken | `text` | `normalised` |
|---|---|---|
| aivattu laksha beku sir | `ಐವತ್ತು ಲಕ್ಷ ಬೇಕು sir` | `50,00,000 ಬೇಕು sir` |
| ondoovare koti | `ಒಂದೂವರೆ ಕೋಟಿ` | `1,50,00,000` |
| eradoovare laksha | `ಎರಡೂವರೆ ಲಕ್ಷ` | `2,50,000` |
| EMI hadinaidu saavira kattteeni | `EMI ಹದಿನೈದು ಸಾವಿರ ಕಟ್ತೀನಿ` | `EMI 15,000 ಕಟ್ತೀನಿ` |
| CIBIL seven fifty ide | `CIBIL seven fifty ಇದೆ` | `CIBIL 750 ಇದೆ` |
| hannondu A ide | `ಹನ್ನೊಂದು A ಇದೆ` | `11A ಇದೆ` |
| eleven B khata | `eleven B ಖಾತಾ` | `11B ಖಾತಾ` |
| mooru varshadinda | `ಮೂರು ವರ್ಷದಿಂದ` | `3 ವರ್ಷದಿಂದ` |
| GST, Udyam, FSSAI ide | `GST, Udyam, FSSAI ಇದೆ` | (unchanged) |

### 12.3 Fixed spellings (canonical forms)
The machine-readable copy is [`configs/domain_terms.yaml`](../configs/domain_terms.yaml). It also drives test-set coverage and the normaliser.

| Group | Write exactly |
|---|---|
| Loan types | `home loan` `personal loan` `business loan` `construction` `purchase` `loan amount` |
| Property | `ಖಾತಾ` `E ಖಾತಾ` `A ಖಾತಾ` `B ಖಾತಾ` `E ಸ್ವತ್ತು` · spoken `eleven A` / `ಹನ್ನೊಂದು A` (→ `11A`) · `BBMP` |
| Finance | `salary` `EMI` `credit score` `CIBIL` `account` `transactions` `turnover` (letters "T O" → `TO`) `sales` `late payment` |
| Amounts | Kannada: `ಲಕ್ಷ` `ಕೋಟಿ` `ಸಾವಿರ` `ವರ್ಷ` · English: `lakh` `crore` `thousand` `monthly` `last year` |
| Documents | `GST` `form C` `BBMP` `trade licence` `FSSAI` `Udyam` `bank statement` `Aadhaar` `PAN` `WhatsApp` |
| Brand | `Runamarga` ✓ (Q8 approved: always Latin, even though a Kannada form exists) |

Common mishearings to watch for in drafts: `civil` → `CIBIL`, `lack`/`lac` → `lakh`, `adhar` → `Aadhaar`, `udyog` → `Udyam` (check the audio: Udyog Aadhaar was an older scheme), `license` → `licence`.

---

## Quick reference card

```
Kannada → ಕನ್ನಡ   English → english   Acronyms → EMI KYC PAN
Numbers → words only (ಎರಡು ಲಕ್ಷ / two lakh) — normaliser makes digits
English stem + Kannada suffix → loanಗೆ
Names → script of surrounding words (default Kannada)
Fillers → haan hmm aa uh um ah     Tags → [unclear] [noise] [overlap]
Domain → Runamarga · ಖಾತಾ · A/B/E ಖಾತಾ · eleven A (→11A) · CIBIL · GST · BBMP · FSSAI · Udyam · Aadhaar
Never translate. Never transliterate.
```
