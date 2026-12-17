# Folder layout: applied 2026-11-19 (owner OK)

Done as proposed, with the owner's changes: `network_audit` and `audit_batch` stayed scripts (in `tools/` and `data/`; scripts
that import other scripts put the six folders on `sys.path`), `scriptseal_calls_task.cmd` stayed in `scripts\`,
Label Studio went to `scripts/archive/` and `configs/labelstudio/`, old plans and logs to `docs/history/`.
Kept below as the record of what moved and why.

## Proposed layout

```
src/kanglish_stt/          STT package (unchanged): service/, demo/, bench/, models/, text + data modules
src/runamarga_brain/       brain package (unchanged)
src/runamarga_gateway/     (Part 3, new) telephony / SIP / WebRTC streaming gateway
scripts/
  run/        start things: serve_stt, live_demo, mytest_server, replay_session, aec_worker (5)
  bench/      measure: bench, eval_gate, gate_report, paired_compare, run_regression, vaani_en_check,
              frontend_report, frontend_calibrate, live_latency_check, latency_bench, turn_study, turn_analyse,
              endpointer_sweep, report_by_sentence_type, score_seen_unseen, check_text_overlap (16)
  data/       build data and test sets: audit_batch, data_audit, build_manifest, make_audio_copies, make_split,
              make_core_test, make_script_test, make_meta_test, make_test_new_speakers, make_real_speech_test,
              parse_transcripts, match_transcripts, convert_matched, draft_transcripts, cleanup_drafts, build_labels,
              recover_labels, label_q4, audit_q4, heldout_hashes, lock_test_set, indicvoices_kn,
              build_kannada_lexicon, build_product_vocab, build_sv1_D_data, build_sv1_F_data,
              labelstudio_setup, labelstudio_start, labelstudio_check, labelstudio_progress (30)
  train/      models: finetune_nemo, train_and_gate, check_tokenizer, fetch_models, rebuild_sravaani1_nemo,
              verify_sravaani1_nemo (6)
  ops/        database and real calls: db, pg_setup, real_calls, backup_real_calls, real_calls_task.cmd (5)
  tools/      safety and helpers: check_private_names, scan_history, network_audit, gpu_smoke_test, file_guide (5)
  brain/      policy_table (already there)
  archive/    (already there, 43 files)
configs/                   unchanged (brain/, policy/, finetune/ + finetune/archive/, labelstudio/)
db/migrations/             unchanged
docs/                      unchanged (+ docs/history/ optional, below)
tests/                     STT tests (STT venv)
tests_brain/               brain tests (brain venv): kept apart so each suite runs in its own venv
```

`train/` and `ops/` are additions to the suggested `{run, bench, data, tools, archive}`: training and database /
real-call operations fit none of those (they could fold into `tools/` if preferred).

## What a move changes (all done in the same commit, all tests must pass)

1. **Script root and imports:** every moved script computes the project root from its own place
   (`parent.parent` → `parents[2]`), and 23 scripts import other scripts (`network_audit` ×12, `audit_batch` ×6,
   `audit_q4`, `eval_gate`, `report_by_sentence_type`, `score_seen_unseen`). Proposed: move the two shared helpers
   into the package (`network_audit` → `kanglish_stt/netguard.py`, `audit_batch.audio_hash` →
   `kanglish_stt/audiohash.py`, the scripts keep thin wrappers), and give the other cross-imports their new folder.
2. **Tests:** `tests/unit/test_eval_gate.py`, `test_finetune_cap.py` import scripts: paths updated.
3. **Git pre-commit hook:** points at `scripts/tools/check_private_names.py`: re-installed from `scripts/tools/`.
4. **Scheduled tasks** (STT db start / backup, real_calls purge / backup) run `scripts\real_calls_task.cmd` by
   path. Options: (a) keep that one file at `scripts\` (recommended: no task changes), or (b) move it to
   `scripts\ops\` and re-register the four tasks (owner action in Task Scheduler).
5. **Docs and config comments** that name script paths: updated by a script (as for `scripts/archive`).
   `experiments/` keeps the old paths (records of what ran then); `docs/history/PROGRESS.md` and `docs/history/arch.md` too (history).
6. **Branches:** the STT moves are made on `sv1a-finetune`, then merged into `llm-brain`.

## Optional: docs/history/

Move the history documents out of the working set: `history/PROGRESS.md` (2,108 lines), `history/arch.md`, `history/AUDIT_2026-11-17.md`,
`history/plans/sv1_D.md`, `history/plans/sv1_F.md`. Links to them are updated.

## Root

`NEXT_STEPS.md` (session notes, untracked) → its open items go to `docs/PROJECT_OVERVIEW.md`; then the file is
deleted (your OK) or kept untracked.
