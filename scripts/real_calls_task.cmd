@echo off
rem Scheduled tasks for the real-call store and database (docs/REAL_CALL_TEST.md, docs/DATABASE.md).
rem Usage: real_calls_task.cmd purge ^| backup ^| dbbackup ^| dbstart
rem   "STT real_calls purge"  daily 03:00   -> scripts\ops\real_calls.py purge   (calls older than retention_days)
rem   "STT real_calls backup" weekly Sun 04:00 -> scripts\ops\backup_real_calls.py (mirror to the second drive)
rem   "STT db backup"         daily 02:30   -> scripts\ops\db.py backup  (pg_dump to the second drive)
rem   "STT db start"          at logon      -> scripts\ops\db.py start   (PostgreSQL is a user process, not a service)
rem Output appended to logs\real_calls_<task>.log (counts and call ids only).
cd /d "%~dp0.."
if not exist logs mkdir logs
if "%1"=="purge" .venv\Scripts\python.exe -X utf8 scripts\ops\real_calls.py purge >> logs\real_calls_purge.log 2>&1
if "%1"=="backup" .venv\Scripts\python.exe -X utf8 scripts\ops\backup_real_calls.py >> logs\real_calls_backup.log 2>&1
if "%1"=="dbbackup" .venv\Scripts\python.exe -X utf8 scripts\ops\db.py backup >> logs\db_backup.log 2>&1
if "%1"=="dbstart" .venv\Scripts\python.exe -X utf8 scripts\ops\db.py start >> logs\db_start.log 2>&1
