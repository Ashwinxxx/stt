# Project database: PostgreSQL

Long-term choice: plain PostgreSQL with plain-SQL migrations. The same schema and files move to the India server or a self-hosted Supabase without changes.

## Installation (this PC, 2026-11-13)

| | |
|---|---|
| Version | **PostgreSQL 18.7** (latest stable; 19 was only a release candidate), official EnterpriseDB Windows x64 binaries, code signature valid (EnterpriseDB Corporation) |
| Binaries | `D:\…\postgresql\18.7\pgsql\` (`STT_PG_BIN` in .env; zip, no installer, no admin rights; the zip stays in `D:\…\postgresql\download\`) |
| Data directory | `D:\…\postgresql\data\` (`STT_PG_DATA` in .env) |
| Server log | `D:\…\postgresql\server.log (next to the data directory)` |
| Listens on | `localhost` only (127.0.0.1 and ::1), port 5432. `pg_hba.conf` allows local TCP connections only, with a SCRAM password |
| Databases | `stt` (main), `stt_test` (integration tests, emptied by the tests) |
| Roles | `stt_admin` (cluster superuser: setup, dumps), `stt_app` (owns the schema, used by the code) |
| Secrets | in `.env` only (git-ignored): `STT_PG_PASSWORD`, `STT_PG_ADMIN_PASSWORD` (generated, 32-byte URL-safe), `STT_PG_BIN`, `STT_PG_DATA` |
| Settings | `configs/database.yaml` (host, port, database names, role names; no secrets) |
| Python driver | `psycopg[binary]==3.2.13` (`requirements/base.txt`) |

Set up by `scripts/ops/pg_setup.py` (initdb, configuration, roles, databases, migrations). It refuses an existing, non-empty data directory.

## Start / stop

Setup started PostgreSQL as a **user process** (no admin rights were available). **As of 2026-11-17 it is still a user process, not a Windows service** (`sc query STT-PostgreSQL`: not installed): the log-on task "STT db start" starts it. Start and stop it with `db.py start` / `stop`. Registering the service (the `register` command below) remains an option.

```
.venv\Scripts\python.exe -X utf8 scripts\ops\db.py start     # detached from the console; survives closing the terminal
.venv\Scripts\python.exe -X utf8 scripts\ops\db.py stop      # fast shutdown
.venv\Scripts\python.exe -X utf8 scripts\ops\db.py status
.venv\Scripts\python.exe -X utf8 scripts\ops\db.py migrate   # pending migrations (main database; --test: test database)
```

- **After a reboot or log-off the server is not running.** Start it with `db.py start`, or once set up either of these:
  - Start at log-on (administrator command prompt):
    `schtasks /Create /TN "STT db start" /TR "<project>\scripts\real_calls_task.cmd dbstart" /SC ONLOGON /F`
  - Or a real Windows service that starts at boot (administrator command prompt):
    `<STT_PG_BIN>\pg_ctl.exe register -N STT-PostgreSQL -D <STT_PG_DATA> -S auto`
    then `sc start STT-PostgreSQL`. Once registered, use the service instead of `db.py start` / `stop`.
- **2026-11-16:**
  - The log-on task **"STT db start"** now exists (created with the owner's OK; it runs `scripts\real_calls_task.cmd dbstart` at log-on).
  - `db.py start` now launches `pg_ctl` with `CREATE_NO_WINDOW` instead of `DETACHED_PROCESS`. Started detached, the server stopped about 2 s after start with 0xC000013A, even when the task started it.
- **Always start the server with `db.py start`, never from a console you then close.** A server started inside a console that goes away can no longer start worker processes (Windows error 0xC0000142). This happened once during setup; it recovered cleanly when restarted detached.

## Schema (`db/migrations/0001_initial.sql`)

| Table | Contents |
|---|---|
| `model_versions` | name, sha256 (unique version id), settings (jsonb), released_at |
| `calls` | id, started_at / ended_at, consent (**must be true**), ai_disclosed (yes / no / unknown), customer_hash (salted), holdout, model_version_id, sample_rate, retention_until, synthetic (**only with ids `SYNTH-…`**) |
| `call_audio` | per call side: audio_path (relative to the real-calls root on D:), sha256, seconds |
| `turns` | call_id, side, idx, text, raw_text, confidence, low_confidence_words, start_ms / end_ms, latency (jsonb: model_ms, received_s, …), forced_cut, audio_path |
| `slots` | turn_id, name, value (jsonb), confidence |
| `flags` | turn_id, reason |
| `reviews` | turn_id, status (approved / rejected), corrected_text, reviewer, reviewed_at (latest row wins) |
| `demo_sessions` | for the live UI: written only when the user clicks Save (transcript and settings as jsonb, audio_path) |
| `schema_migrations` | applied migrations and their file hashes |

`db/migrations/0002_bench.sql` (2026-11-16) adds the benchmark tables `bench_runs`, `bench_responses`, `bench_timings`, `bench_resources`, `bench_events` and `bench_audio`. They are **append-only**, enforced by triggers. See [BENCHMARK.md](BENCHMARK.md).

`db/migrations/0005_suppression.sql` (2026-11-25) adds `suppression_list`: the numbers nobody may call again (gateway: [GATEWAY.md](GATEWAY.md)).

| Column | Contents |
|---|---|
| `number_hash`, `key_id` | HMAC-SHA256 of the normalised number with a secret key; which key. Both empty: the call came without a number |
| `reason`, `confirmed` | `do_not_call` / `data_deletion_request` / `manual`; did the caller confirm the deletion request |
| `call_id`, `source`, `synthetic` | pseudonymous id; `gateway` / `operator`; test calls never block a real number |
| `asked_at`, `created_at` | when the caller asked; when the row was written |

- **No number and no word of a call is stored.** The key is `data/private/suppression.key` (git-ignored), made once with `scripts/ops/suppression.py init`. **Back it up with the database:** without it no check is possible and no number may be called.
- **Append-only**, enforced by triggers (also against TRUNCATE). Deleting needs `SET suppression.allow_delete = 'owner-approved'`. How long a number stays is a legal question (open).
- **Daily use:** `scripts/ops/suppression.py status | check | add | unresolved | sync` (numbers come from standard input).
- Only this migration: `db.py migrate --only 0005_suppression`.

- **Audio stays as files on D:.** The database stores paths only.
- **Every child table cascades from `calls`:** deleting a call row deletes all of its data.
- **Migrations:** numbered files `db/migrations/NNNN_name.sql`, each applied once in one transaction and recorded with its hash. Never edit an applied migration (the runner refuses); add a new one.

## Real-call storage switch

`configs/real_calls.yaml` → `storage: files | postgres` (default `files`).
- **`postgres`:** the recorder writes calls, audio paths, turns, slots and flags to the database; the audio files stay under `data/real_calls/` on D:.
- **Same in both modes:** review queue, export, `delete --call-id` and `purge` work the same way. Delete and purge remove the database rows (cascade) **and** the files together.
- **Consent and BitLocker:** nothing is stored without consent, or while the storage drive is not BitLocker-protected.
- **Synthetic test mode:** generated data with ids `SYNTH-…` may skip the BitLocker check. It is stored with `synthetic = true` and never exported for training.

## Backup

`scripts/ops/db.py backup` runs `pg_dump` (custom format) of `stt` into `<backup_dir>\pg\stt_<date>_<time>.dump`. The rules are the same as the file backup: `backup_dir` set in `configs/real_calls.yaml`, a second drive (not E:, not the data drive), BitLocker-protected. Until then the backup logs `SKIPPED`.
- **Scheduled:** daily at 02:30 (`STT db backup`, current user; log `logs\db_backup.log`).
- **Dump retention:** `backup_keep_dumps` (default 0 keeps every dump). Setting N deletes older dumps on the backup drive.
- **Restore:** `pg_restore -h localhost -U stt_admin -d stt --clean <dump>`.

## Tests

- `tests/unit/test_realcalls.py`: file store, flags, hold-out, consent, the BitLocker refusal, and the service end to end.
- `tests/integration/test_realcalls_db.py`: synthetic data only, against **both** stores (PostgreSQL on `stt_test`, migrated fresh, and files). It stores a two-sided call with turns, slots and flags, reads it back, reviews flagged turns, exports, deletes by call id and purges expired calls, then checks that rows and files are gone. It also covers the schema's consent and synthetic constraints and idempotent migrations. It is skipped when the database is not running.

- `tests/unit/test_suppression.py`, `tests/integration/test_suppression_db.py`: the suppression list with a stand-in database, and on `stt_test` (made-up numbers, a random key).

## Moving later (India server / self-hosted Supabase)

Run the same `db/migrations/*.sql` there (`scripts/ops/db.py migrate` with `configs/database.yaml` and `.env` pointing at the new host), then `pg_dump` here and `pg_restore` there. The audio files move separately (paths in the database are relative to the real-calls root).
