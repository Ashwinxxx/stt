# STT backlog

Open items agreed with the owner and not yet done. Remove an item when it ships, and note where it went.

Shipped: item 3 (the gate reference, decided 2026-12-01): gate v3 compares a candidate with the main model,
[adr/0008](adr/0008-gate-v3-compare-with-main-model.md).

## 1. Data-writing scripts: dry-run by default, `--write` to write (owner 2026-11-21)

Rule: every script that writes data must
- exit cleanly on `-h` / `--help` without doing any work. Already enforced for every script by
  `tests/unit/test_script_help_safety.py` (static, AST), and all scripts pass.
- default to a **dry run** that reports what it would write, and write only when given an explicit `--write` flag.

Why: on 2026-11-19 a `--help` smoke run overwrote the sv1_D training manifest and emptied the held-out speaker hash
list (docs/STT_LESSONS.md). The help guard stops that exact case; dry-run by default stops the next one.

How (2026-12-01): `kanglish_stt.dryrun.Out` carries every change (`out.text`, `out.open`, `out.manifest`, `out.wav`,
`out.copy`, `out.unlink`, ...): without `--write` it lists them and changes nothing. A dry run that would need hours of
compute only to throw the result away (model drafts, audio features, downloads) reports what it would do and stops.
`tests/unit/test_script_write_flag.py` (static, AST) fails when a writing script has no `--write` or changes files
outside an `Out`; its TODO list may only shrink.

Progress (2026-12-01): **24 of 48 writing scripts converted: all of scripts/data.** 24 to go:

| Folder | Not converted yet |
|---|---|
| scripts/bench (mostly reports) | check_text_overlap, echo_options, endpointer_sweep, eval_gate, gate_report, gateway_acceptance, latency_bench, live_latency_check, paired_compare, report_by_sentence_type, score_seen_unseen, turn_analyse, turn_study, vaani_en_check |
| scripts/train | fetch_models, finetune_nemo, rebuild_sravaani1_nemo |
| scripts/run (logs and sessions) | aec_worker, mytest_server, replay_session |
| scripts/ops | db, pg_setup |
| scripts/tools | check_private_names (`--install` writes the git hook), file_guide |

The 2026-11-21 audit counted 63 of 77; the STT cleanup removed scripts since, and the static check now ignores
`list.remove` / `dict.copy()`. `build_sv1_F_data.py` had `--dry-run` (writing by default): it has `--write` now, and
its dry run no longer writes `composition_dryrun.json`. `make_real_speech_test.py --lock` writes only with `--write`
too, and passes `--write` on to `lock_test_set.py`.

## 2. Merge the llm-brain text changes into the STT release branch (before the next STT release; now on branch stt-cleanup)

The changes to `src/kanglish_stt/slots.py` (unclear-tail rule, `"unclear"` in `amount_info`), the new
`src/kanglish_stt/periods.py` and `split_guard.lock_hashes` (the empty-lock guard) are on branch **llm-brain** only,
not on sv1a-finetune / stt-v1.0.

Before the next STT release:
1. merge them into sv1a-finetune;
2. re-run the STT unit tests and the STT benchmark (docs/BENCHMARK.md). Slot accuracy for amount, loan, want and
   place must not drop against stt-v1.0.

## 4. Held-out test set is almost one speaker: record more test speakers before trusting "new speakers" numbers (owner 2026-11-29)

`test_new_speakers` (`data/work/manifests/new_speakers/test_tel.jsonl`, 1,051 clips, 149 conversations) is 95.2% one male
speaker: spk04 has 1,001 clips (510 customer turns), and the only other speaker, spk03 (female), has 50 (22 customer turns).
So "held-out speakers" figures (MER 8.5%, amount slot 93.2%, the gateway acceptance and 10-clip checks) mostly measure how
well sv1_D handles spk04, not new callers, and say almost nothing about female voices.

Plan: record more test-only speakers, several of them female and with different ages and regions, and lock them with
`lock_test_set` + `heldout_hashes` (never trained on) before the next gate. Until then, report held-out numbers per
speaker and do not call them "new speakers" figures in release notes or the model card.
