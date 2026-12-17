# Golden clips

Five clips with owner-approved transcripts. Re-run after every model, code or dependency change;
show before/after transcripts side by side.

## Status: PENDING APPROVAL on rewrites

The original transcripts have style-guide violations (digits in text, brand in Kannada script,
`ಸರ್` instead of `sir`, capitalised English words). Proposed rewrites are in `docs/history/PROGRESS.md`
and in the `text` field of `golden.jsonl`. The `text_original` field keeps the owner's original.

## Clips

| ID | Source file | Coverage |
|---|---|---|
| g01 | `1 T 4 A.wav` | Amount (42 lakhs), English loan terms, mixed word (WhatsAppಗೆ) |
| g02 | `1 T1 A.wav` | Brand (Runamarga), English word in Kannada context (call) |
| g03 | `1 T1 C.wav` | Name in Kannada context, place (ಬೆಂಗಳೂರು) |
| g04 | `1 T2 A.wav` | sir/madam, English loan terms (loan, information), Kannada filler (ಹೌದು) |
| g05 | `1 T2 C.wav` | Short clip, basic Kanglish (a 4-word loan request) |

## Missing coverage (to be added when more data arrives)
- Number words (ಲಕ್ಷ, ಕೋಟಿ, ಸಾವಿರ) — g01 has English "lakhs" but no Kannada number word
- Property terms (ಖಾತಾ, 11A/11B)
- Document acronyms (GST, FSSAI, Udyam, BBMP)
- Fillers (haan, hmm)
- Noisy or low-volume line

## Layout
```
tests/golden/clips/g01.wav … g05.wav   (copies from data/raw/, git-ignored)
tests/golden/golden.jsonl              reference transcripts (text, text_original, normalised)
tests/golden/runs/<date>_<model>.jsonl  model outputs for before/after diffs
```
