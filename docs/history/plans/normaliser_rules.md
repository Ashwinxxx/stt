# Plan: Kanglish normaliser rules (Phase 8)

**Status: DRAFT RULE LIST.** Code and pytest come in Phase 8. Each rule below becomes at least one unit test (input → expected output).
Deterministic: no models, no randomness, same output every time. Input is the verbatim `text`; output is the `normalised` field.
Vocabulary and normalised forms come from [`configs/domain_terms.yaml`](../../../configs/domain_terms.yaml).

## R1. Number words → digits (Kannada and English, and mixed)
| Input | Output |
|---|---|
| `ಐದು` / `five` | `5` |
| `ಹದಿನೈದು` / `fifteen` | `15` |
| `ಐವತ್ತು` / `fifty` | `50` |
| `ನೂರು` / `hundred` | `100` |
Covers 0–99 in both languages (Kannada has no regular pattern under 100, so it needs a full lookup table), plus hundreds. Colloquial forms (`ಎಪ್ಪತ್ತ್`) are added as variants once real transcripts show them.

## R2. Indian scale words, either language
| Input | Output |
|---|---|
| `ಎರಡು ಲಕ್ಷ` / `two lakh` | `2,00,000` |
| `ಒಂದು ಕೋಟಿ` / `one crore` | `1,00,00,000` |
| `ಐದು ಸಾವಿರ` / `five thousand` | `5,000` |
| `ಎರಡು ಲಕ್ಷ fifty thousand` | `2,50,000` (mixed language, one amount) |
| `ಲಕ್ಷ` alone (e.g. "ಎಷ್ಟು ಲಕ್ಷ") | unchanged (no multiplier without a number) |
Indian digit grouping (`12,34,567`). Also handles `lac`, `lakhs`, `crores`.

## R3. Fractions with scale words
`ಒಂದೂವರೆ ಕೋಟಿ` → `1,50,00,000` · `ಎರಡೂವರೆ ಲಕ್ಷ` → `2,50,000` · `ಕಾಲು` (¼), `ಮುಕ್ಕಾಲು` (¾) · `one and a half lakh` → `1,50,000`.
Uses the -ವರೆ (and a half) suffix. Common in amounts.

## R4. Credit score context
After `CIBIL` / `credit score`: `seven fifty` → `750`, `seven hundred fifty` → `750`.
Elsewhere, `seven fifty` stays as two numbers → `7 50`. The pairing rule only applies in this context, because it's ambiguous otherwise.

## R5. Property forms
`eleven A` / `ಹನ್ನೊಂದು A` / `11 A` → `11A`; same for `B`. Only when followed by or near `ಖಾತಾ`, or when standing alone as an answer.
`A ಖಾತಾ`, `B ಖಾತಾ`, `E ಖಾತಾ` are unchanged (letters, not numbers).

## R6. Percent
`ಹತ್ತು percent` / `ten percent` / `ಹತ್ತು ಪರ್ಸೆಂಟ್` → `10%`; `ಎಂಟೂವರೆ percent` → `8.5%`.

## R7. Counts, durations, phone digits
`ಮೂರು ವರ್ಷ` → `3 ವರ್ಷ`; `twelve months` → `12 months`.
Digit strings read one by one (`nine eight four five …`) → `9845…`. They join only when 3 or more single digits come in a row, so ordinary numbers aren't merged.
Phone and account numbers are personal data. The normaliser never logs them.

## R8. Fixed term forms
Only terms with a `normalised:` field in `domain_terms.yaml` (e.g. `form C` → `Form-C`). Nothing else is rewritten.

## Never do
- Translate, transliterate, or change script.
- Touch fillers, tags, names or the brand.
- Guess: when a rule's context isn't met, leave the words as they are.

## Tests (Phase 8)
- One test file per rule (`tests/normaliser/test_r1_numbers.py` …), with the examples above plus edge cases.
- A test that running the normaliser twice gives the same result as running it once.
- A test that no output contains Kannada digits (೦–೯).
