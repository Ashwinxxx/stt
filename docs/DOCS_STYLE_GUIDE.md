# Documentation style guide

How we write the documentation of this repository. (The rules for **transcripts** are a different document:
[STYLE_GUIDE.md](STYLE_GUIDE.md).)

Write every page for a new engineer who joins the team next week: someone who knows speech recognition and Python, but
not this system, its history or its people.

## Rules

1. **About this system only.** Every sentence says something about this repository: a file, a number, a decision, a limit.
   Delete sentences that would be true of any project ("the system is designed to be scalable").
2. **Plain and specific.** Short sentences, active voice, everyday words. Name the thing: `configs/service.yaml`
   `eot_fallback_ms: 450`, not "the timeout setting".
3. **Real numbers, with their source.** Use measured values and say where they come from (bench run, gate run, acceptance
   test, experiment file) and when. Never invent or round up a number. Mark an estimate as an estimate.
4. **Why, not only what.** A setting or design choice comes with the reason and the evidence, or a link to the ADR.
5. **Say what does not work.** Known limits, failed experiments and open items are written down where a reader will look
   for them, not hidden in history files.
6. **No filler or marketing.** Not: seamless, robust, cutting-edge, state-of-the-art, leverage, utilize, delve, empower,
   best-in-class, world-class, simply, just. No emoji.
7. **One term per thing.** Use the words of the [glossary](ARCHITECTURE.md#12-glossary). Do not switch between "turn",
   "utterance" and "segment" for the same thing.
8. **Commands that work.** Copy commands from a terminal where they ran. PowerShell, from the repo folder, with
   `.venv\Scripts\python.exe`.
9. **Link, don't copy.** A fact lives in one document; others link to it. Contracts live in their API documents.
10. **Tables only where they help:** for comparisons, settings, and lists with the same fields. Prose for reasoning.
11. **Privacy.** No personal names, phone numbers, transcripts, e-mail addresses, local user paths, tokens or keys. Speakers
    are pseudonymous codes at most.
12. **Dates are absolute** (2026-11-25), never "yesterday" or "last week".

## Page layout

- Title (`#`), then one or two sentences: what this page is for and who reads it.
- Sections with `##`, numbered only when the order matters (arc42, runbooks).
- Status and date near the top when the content can go stale.
- End with links to the next documents to read, if there are any.

## Before committing a page

- Every link resolves (`tests/unit/test_docs.py` checks it).
- Every number has a source.
- The name check passes (`scripts/tools/check_private_names.py`).
