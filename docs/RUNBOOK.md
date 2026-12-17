# Runbook

Starting, stopping and checking everything on the project machine, and what to do when something goes wrong. PowerShell,
from the repo folder. Ports, processes and their GPU use: [ARCHITECTURE.md §7](ARCHITECTURE.md#7-deployment-view).

**Golden rule: one STT instance only.** The service, the live demo, the voice tool, a benchmark run and training each load
the model; only one of them may run at a time on the 6 GB card, next to the brain's llama-server.

## Start and stop

| Part | Start | Ready when | Stop |
|---|---|---|---|
| PostgreSQL | `.venv\Scripts\python.exe -X utf8 scripts\ops\db.py start` (also at log-on, task "STT db start") | `db.py status` shows "server is running" | `db.py stop` |
| STT service (8091) | `.venv\Scripts\python.exe -X utf8 scripts\run\serve_stt.py` | `curl http://127.0.0.1:8091/health` shows `"status":"ok"` (model load takes up to about 5 min) | Ctrl+C, or stop its process |
| STT service in the background | `Start-Process .venv\Scripts\python.exe -ArgumentList '-X','utf8','scripts\run\serve_stt.py' -WorkingDirectory . -WindowStyle Hidden -RedirectStandardOutput logs\stt.out.log -RedirectStandardError logs\stt.err.log` | as above | `Get-CimInstance Win32_Process -Filter "Name='python.exe'" \| ? CommandLine -match 'serve_stt' \| % { Stop-Process -Id $_.ProcessId }` |
| Brain's LLM (8097) | in the Runamarga-LLM repo: `scripts\run\llm_server.py` | `curl http://127.0.0.1:8097/health` shows `ok` | Ctrl+C |
| Call gateway (8093 / 8094 / 8095) | `.venv\Scripts\python.exe -X utf8 scripts\run\serve_gateway.py --brain dialog` (needs the STT) | `curl http://127.0.0.1:8093/health`: `brain` = `dialog`, `suppression.key` = true | Ctrl+C |
| Live demo (8092) | `.venv\Scripts\python.exe -X utf8 scripts\run\live_demo.py` (instead of the service) | http://127.0.0.1:8092 | Ctrl+C |
| Benchmark dashboard (8096) | `.venv\Scripts\python.exe -X utf8 scripts\bench\bench.py serve` (no GPU) | http://127.0.0.1:8096 | Ctrl+C |
| Voice tool (8090) | `.venv\Scripts\python.exe -X utf8 scripts\run\mytest_server.py` (alone: two models) | http://127.0.0.1:8090 | Ctrl+C |

Check what runs: `netstat -ano | findstr LISTENING | findstr ":809"` and `nvidia-smi`.

## Daily checks

| Check | Command | Expect |
|---|---|---|
| Services up | the health URLs above | ok |
| GPU memory | `nvidia-smi` | below about 5.9 of 6.1 GB with STT + LLM |
| Suppression list | `.venv\Scripts\python.exe -X utf8 scripts\ops\suppression.py status` | `key_matches: True`; gateway health `waiting: 0` |
| Requests without a number | `scripts\ops\suppression.py unresolved` | handled by a person |
| Real calls | `.venv\Scripts\python.exe -X utf8 scripts\ops\real_calls.py status` | review queue worked off |
| Scheduled tasks | `logs\*.log` | no FAILED / REFUSED |

## Backups

| What | How | Where |
|---|---|---|
| Database | `scripts\ops\db.py backup` (task "STT db backup", 02:30): only to a second, BitLocker-protected drive set in `configs/real_calls.yaml` `backup_dir`; until then it logs SKIPPED | `<backup_dir>\pg\` |
| Suppression key | **copy `data\private\suppression.key` with every database backup**, kept apart from the dump | with the backup, separately |
| Lock lists | part of `db.py backup`: every non-empty `data\work\locks\*.txt` with `SHA256SUMS.txt`; an empty list is not copied and the backup reports FAILED | `<backup_dir>\locks\<stamp>\` |
| Real-call files | `scripts\ops\backup_real_calls.py` (weekly task) | `<backup_dir>` |
| A one-off copy | `pg_dump -Fc` of `stt` plus the key into `data\private\backups\<stamp>\` (git-ignored), checked by reading it back with `pg_restore --list` | same drive: not a disaster backup |

Restore: `pg_restore -h localhost -U stt_admin -d stt --clean <dump>`; put the key back to `data\private\suppression.key`.

## Database changes

```powershell
.venv\Scripts\python.exe -X utf8 scripts\ops\db.py migrate --only 0005_suppression    # one migration
.venv\Scripts\python.exe -X utf8 scripts\ops\db.py migrate                            # all pending
.venv\Scripts\python.exe -X utf8 scripts\ops\db.py migrate --test                     # the test database
```

Back up first. Never edit an applied migration.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| STT health does not answer for minutes | first NeMo import and model load | wait (up to about 5 min); check `logs` / the console for an error |
| CUDA out of memory, or a second model fails to load | two model-loading parts at once | stop the other one; one STT instance only |
| `bench.py run` says REFUSED | a model-loading service is running | stop it first |
| Port already in use | an old process still runs | find it with `netstat -ano`, stop that process |
| Gateway health shows `brain: echo` | the pinned brain is not found (`brain_src`) | check `..\Runamarga-LLM-pinned\src`; `--brain dialog` fails loudly instead |
| `ack_clips.placeholder: true` | no recorded clips set | set `ack_clips` in `configs/gateway.yaml` |
| Outbound check answers `database` | PostgreSQL is down | `db.py start`; requests wait in the spool meanwhile |
| Outbound check answers `key` | no key, or the table was filled with another key | restore `data\private\suppression.key` from the backup; never make a second key while rows exist |
| PostgreSQL stops about 2 s after start, or 0xC0000142 | it was started from a console that closed | always start it with `db.py start` |
| Replies come late for the whole call | provider buffering, or (fixed 2026-11-25) a slow call start | check the provider's buffer (at most 100 ms); timeline `jitter.caught_up` |
| The agent stops itself / echo words in the caller's turn | echo from the phone line | the provider's echo cancellation; then [ECHO_OPTIONS.md](ECHO_OPTIONS.md) |
| Turns disappear (greyed in the demo) | the loudness gate (caller much softer) | reason and levels are in the `turn_discarded` event; [NOISE_FRONTEND.md](NOISE_FRONTEND.md) |
| The first file decode is slow | PyAV loads FFmpeg's DLLs once | expected; the service warms it up |
