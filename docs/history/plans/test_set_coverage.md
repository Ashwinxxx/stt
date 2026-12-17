# Plan: locked test set domain coverage (Phase 4)

**Status: PLAN.** It runs when the split is built in Phase 4. The split is shown to you before it's locked (STOP).

## Requirement
The locked test set must contain the loan-domain terms from `docs/LOAN_QUESTIONNAIRES.md`. Each term in
`configs/domain_terms.yaml → required_test_coverage` must appear in at least `min_test` test clips:

| Term | min clips | Term | min clips |
|---|---|---|---|
| ಖಾತಾ (khata) | 10 | GST | 5 |
| eleven A / 11A | 3 | BBMP | 3 |
| eleven B / 11B | 3 | FSSAI | 3 |
| EMI | 10 | Udyam | 3 |
| CIBIL | 5 | ಲಕ್ಷ (laksha) | 10 |
| ಕೋಟಿ (koti) | 5 | | |

The minimums are a starting point, set from how often each term comes up in the script. With fewer than about 5 clips, per-term accuracy is just noise. Those terms are reported with their counts and marked "too few to judge".

## How coverage is measured
1. Match against the **reference** `text` (human-corrected), using `canonical` + `variants` after scoring normalisation.
   Before references exist (Phase 5), the coverage counts from draft transcripts are labelled **estimate**.
2. Report per term: test clips, dev clips, train clips, and per-term accuracy in Phase 6 (did the model output the canonical form?).
3. The split script fails (exit 1) if any required term is below its minimum and prints the gap table. It never quietly accepts a short test set.

## Constraints that interact with coverage
- **Speakers:** test speakers never appear in train. A term-rich speaker therefore can't be split across sets.
  The script places whole speakers and then checks coverage. It doesn't move single clips.
- **Agents are a problem.** If only a few agents read the script, their voices are in most clips.
  Putting an agent in test removes all their clips from train. Options (decide in Phase 4 once we see the speaker counts):
  (a) at least 1 agent held out for test only; (b) score agent-side and customer-side lines separately.
- **Text leakage:** the agent lines are a fixed script, so the same sentence will appear in train and test.
  That inflates test accuracy, because the model memorises the sentences. Mitigations:
  - report WER separately for **scripted agent lines** and **free customer answers**;
  - the headline metric is on customer answers + unscripted speech;
  - no exact-duplicate customer `text` across train and test.
- **Test size:** at least 1 hour if available.

## If the data doesn't cover the terms
Expected for rarer items (FSSAI, Udyam, 11A/11B, BBMP). The fix is new **consented** recordings using
`docs/LOAN_QUESTIONNAIRES.md` as the script, with varied customer answers (amounts, khata types, document names), from **new speakers**
who go only into test (or only into train, never both). I'll give you a recording sheet: lines, target counts per term, a consent note.
Nothing is synthesised for the test set. TTS or augmented audio never goes into test.

## Output (Phase 4)
- `data/work/manifests/{train,dev,test}.jsonl` + `test.sha256` (lock: any change to test is detected)
- `data/work/manifests/coverage_report.md`: per-term counts by split, speaker counts, hours, gap list
