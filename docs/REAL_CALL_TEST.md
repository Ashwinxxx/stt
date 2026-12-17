# Real-call test: call → STT → flags → review → v2 training data

Prepares the first test of STT v1 (`sv1_D`, `docs/RELEASE_STT_v1.md`) on real loan calls.
- **Code:** `src/kanglish_stt/realcalls.py` and `scripts/ops/real_calls.py`.
- **Config:** `configs/real_calls.yaml`.
- **Tests:** `tests/unit/test_realcalls.py`.

It is **off** until `enabled: true`.

## Flow

```
call (telephony, 8 kHz)                    one WebSocket per call side
  │  /v1/stream?sample_rate=8000&call_id=C123&side=customer&consent=yes&ai_disclosed=yes&customer_ref=<id>
  ▼
STT service (scripts/run/serve_stt.py, sv1_D)  ── live events to the voice agent, as today
  │  consent = yes  → CallRecorder stores audio + every final turn
  │  consent ≠ yes  → nothing is stored (no folder, no audio, no text); STT still runs
  ▼
per-call folder on D:  data/real_calls/C123/   (git-ignored)
  │  at call end: slots per turn, review flags, hold-out split
  ▼
review   scripts/ops/real_calls.py review-queue  →  reviewer edits review_queue.jsonl  →  apply-review
  ▼
export   scripts/ops/real_calls.py export
  ├─ pool calls     → data/work/manifests/real_calls/train_tel.jsonl   (training data for v2)
  └─ hold-out calls → data/work/manifests/real_calls/test_tel.jsonl    (locked real_calls test set)
  ▼
v2 fine-tune (leakage guard refuses hold-out calls) → gate v2 incl. real_calls test set + regression list
```

## Storage: files or PostgreSQL

`configs/real_calls.yaml` → `storage: files` (default, the table below) or `storage: postgres` (the project database, `docs/DATABASE.md`). In both modes the audio is a file on D:; in postgres mode, calls, turns, slots, flags and reviews are database rows instead of `call.json` / `turns.jsonl`. Every command below works with either.

## What is stored, per call (only with consent = yes)

| File | Contents |
|---|---|
| `call.json` | call id, created (UTC), `consent: yes`, `ai_disclosed` (yes / no / unknown), sides, `split` (holdout / pool), `customer_key` (a salted hash: the raw customer reference is **never** stored), model, sample rate, retention days |
| `turns.jsonl` | per final: side, turn, start / end (s), STT text, raw model text, confidence, low-confidence words, **slots** (amount, loan type, loan purpose, yes / no, want / don't want, place, phone), timings (`model_ms`, received time, forced cut), **flags**, review status, reviewed text |
| `audio_<side>.wav` | the side's audio as received (PCM16, 8 kHz) |

- **Where:** D: only, under `data/` (git-ignored). The salt is in `data/real_calls/.salt`.
- **Console and reports:** counts and call ids only. Never text, customer references or phone numbers (style guide Q6).

## Consent and AI disclosure

- The telephony side asks for consent and states that an AI assistant is on the line, then passes `consent=yes|no` and `ai_disclosed=yes|no` on each stream.
- **Storage requires `consent=yes`.** Anything else means nothing is written, and the service answers `{"type": "recording", "stored": false}`.
- `ai_disclosed` is stored per call, so calls without disclosure can be found and excluded or deleted.

## Review flags (automatic, per turn)

| Flag | When |
|---|---|
| `low_confidence` | mean word confidence < 0.6, or any low-confidence word |
| `empty_text` | speech was detected but the text is empty |
| `slot_conflict` | amount or loan type differs from the same side's earlier value in the call |
| `repeated` | the customer said nearly the same thing as their previous turn (similarity ≥ 0.8) |
| `corrected` | a turn opens with a negation right after an amount turn ("ಐದು ಕೋಟಿ" → "ಇಲ್ಲ ಐದು ಲಕ್ಷ") |
| `negation_near_amount` | a negation word within 4 words of an amount ("ಐದು ಕೋಟಿ ... ಇಲ್ಲ", "ಐದು ಕೋಟಿ ಬೇಕಾಗಿಲ್ಲ") |
| `forced_cut` | the endpointer cut a turn at 8 s (a word may be split) |

The thresholds are in `configs/real_calls.yaml`. Negation and number words come from the slot extractors (`kanglish_stt.slots`); no new word lists.

## Review

1. `scripts/ops/real_calls.py review-queue` writes every flagged, pending turn to `data/real_calls/review_queue.jsonl`.
2. The reviewer listens and, per line, sets `review_status` to `approved` or `rejected`. If the STT text is wrong, they also fill in `reviewed_text` in the STYLE_GUIDE form. Unflagged turns can be approved the same way.
3. `scripts/ops/real_calls.py apply-review` writes the decisions back into each call's `turns.jsonl`.
4. **Only approved turns are ever exported.** A real STT mistake found in review becomes a regression case in `tests/regression/real_mistakes.yaml` (never a new rule) and is fixed through data.

## Hold-out (locked real_calls test set)

- **Who:** `holdout_share` (0.2) of **customers**, chosen by the salted hash of the customer reference. Calls without one use the call id. The same customer is always on the same side, so a customer never appears in both training and test.
- **Lock list:** `data/real_calls/holdout.json` lists hold-out calls and their audio hashes. `kanglish_stt.split_guard.check_no_leakage` **refuses** any training entry from a hold-out call (tested).
- **Export:** hold-out turns go only to `real_calls/test_tel.jsonl`. Lock it with the usual lock step before the first v2 training run.

## Retention and deletion

- `retention_days: 90`. `scripts/ops/real_calls.py purge` deletes every call older than that; run it daily.
- `scripts/ops/real_calls.py delete --call-id C123` deletes everything stored for one call: its folder, its hold-out entry, and any turn clips and manifest rows already exported to `data/work/`. Use it when a customer withdraws consent, or for a call without AI disclosure.
- Each deletion is logged with the call id and time only, in `data/real_calls/deletions.log`.

## Encryption at rest and backup

**Choice: BitLocker on whole drives**, not per-file encryption:
- **Why not EFS (Windows per-file encryption):** the key is tied to one Windows user profile, and the encryption is silently dropped when files are copied to FAT32 / exFAT or to most backup targets.
- **Why not app-level encryption:** it would need our own key management.
- **Why BitLocker:** it covers everything on the drive (call audio, the transcripts in `data/`, the exported clips in `data/work/`, models), is built into Windows 11 Pro and is transparent to the code.

**Enforced in code** (`require_bitlocker: true`): the recorder stores **nothing** unless the drive of `root` is BitLocker-protected. `scripts/ops/backup_real_calls.py` refuses a backup drive that is not BitLocker-protected.

**State on 2026-11-13:** C:, D: and E: are all **unencrypted**, so no call can be stored yet even with `enabled: true`. There is also no second drive for the backup: C: is the system disk with 6 GB free, and E: (USB) is read-only by rule.

**One-time steps (owner, administrator PowerShell):**
1. **Turn BitLocker on for C:** (system drive, TPM). This is needed so that D: can unlock automatically at boot.
   `Enable-BitLocker -MountPoint C: -EncryptionMethod XtsAes256 -UsedSpaceOnly -TpmProtector`
   `Add-BitLockerKeyProtector -MountPoint C: -RecoveryPasswordProtector`
2. **Turn BitLocker on for D:** (data drive) with auto-unlock.
   `Enable-BitLocker -MountPoint D: -EncryptionMethod XtsAes256 -UsedSpaceOnly -RecoveryPasswordProtector`
   `Enable-BitLockerAutoUnlock -MountPoint D:`
3. **Save both recovery passwords off this machine** (Microsoft account, or printed and kept safe). Show them with `(Get-BitLockerVolume C:).KeyProtector` and `(Get-BitLockerVolume D:).KeyProtector`. Without them, encrypted data cannot be recovered.
4. **Backup drive:** connect a second drive (an external USB HDD / SSD formatted NTFS, about 2× the expected call data) and turn on BitLocker To Go: `Enable-BitLocker -MountPoint X: -EncryptionMethod XtsAes256 -RecoveryPasswordProtector`. On this PC, also set `Enable-BitLockerAutoUnlock -MountPoint X:`. Keep its recovery password off-machine too.
5. **Point the backup at it:** set `backup_dir: X:\STT_backup` in `configs/real_calls.yaml`.

Check the state any time without admin: `scripts/ops/backup_real_calls.py` (it refuses unless the backup drive is protected). `bitlocker_on()` in `kanglish_stt.realcalls` reads the same property the recorder checks.

**Scheduled tasks** (Windows Task Scheduler, current user; created 2026-11-13; wrapper `scripts\real_calls_task.cmd`):

| Task | When | Does | Log |
|---|---|---|---|
| `STT real_calls purge` | daily 03:00 | `real_calls.py purge`: deletes calls older than `retention_days` | `logs\real_calls_purge.log` |
| `STT real_calls backup` | Sundays 04:00 | `backup_real_calls.py`: mirrors `data/real_calls` to `backup_dir\real_calls` | `logs\real_calls_backup.log` |
| `STT db backup` | daily 02:30 | `db.py backup`: `pg_dump` of the database to `backup_dir\pg\` (same refusal rules) | `logs\db_backup.log` |

- **When they run:** only while this user is logged on and the PC is on. A missed run happens at the next scheduled time.
- **Mirror backup:** a call removed by `delete` or `purge` disappears from the backup at the next weekly run, so the backup holds deleted data for at most 7 days.
- **Until `backup_dir` is set:** the backup task logs `SKIPPED`.

## Commands

```
.venv\Scripts\python.exe -X utf8 scripts\ops\real_calls.py status          # counts only
.venv\Scripts\python.exe -X utf8 scripts\ops\real_calls.py review-queue
.venv\Scripts\python.exe -X utf8 scripts\ops\real_calls.py apply-review
.venv\Scripts\python.exe -X utf8 scripts\ops\real_calls.py export
.venv\Scripts\python.exe -X utf8 scripts\ops\real_calls.py delete --call-id C123
.venv\Scripts\python.exe -X utf8 scripts\ops\real_calls.py purge
```

## Before the first real call

1. Set `enabled: true` in `configs/real_calls.yaml` and restart `scripts/run/serve_stt.py`.
2. The telephony side passes `call_id`, `side`, `consent`, `ai_disclosed` and `customer_ref` on each stream.
3. Agree the consent and AI-disclosure wording, and who reviews.
4. Set a daily `purge`.
