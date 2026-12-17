# Security

## Reporting a problem

This repository is private. Report a security problem (a leak of personal data, a secret in the history, a way to reach a
service from outside, a way around the suppression list or the consent rules) **privately to the repository owner**, not
in an issue, chat or commit message. Include what you found, how to reproduce it, and what data may be affected. Do not
test against real customer data.

## What is protected, and how

| Asset | Protection |
|---|---|
| Call audio, transcripts | stay on the project machine; stored only with consent; real-call storage only on a BitLocker-protected drive; retention and purge by schedule; deletion by call id |
| Phone numbers | hashed with a secret key the moment they arrive (HMAC-SHA256); kept nowhere else; the key is outside the database and git |
| Speaker identities | pseudonymous codes; the mapping is in a git-ignored private file |
| Secrets | `.env` (database credentials, tokens) is git-ignored; never printed by the tools |
| Git history | pre-commit name check; full-history scan before every push (paths, binaries, secrets, phone numbers, names, script lines) |
| Network | every service listens on `127.0.0.1`; the STT service runs with outbound network blocked and recorded (`scripts/tools/network_audit.py`) |
| Do-not-call | append-only suppression list, checked before every outbound call; fails closed |

## Known gaps (do not expose the services until they are closed)

| Gap | State |
|---|---|
| No authentication and no TLS on the gateway, the STT service and the dashboards | local only; a TLS reverse proxy with authentication is required before any provider connects |
| The LLM server (llama-server) has no authentication | bound to `127.0.0.1` only |
| Consent, disclosure and deletion sentences | **not approved by legal review**: no real customer calls before that |
| Licences under legal review | [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md) |
| Backups | no second backup drive yet; the one-off backup is on the same drive |

## Supported versions

Only the current `stt-cleanup` / `main` line is maintained. Releases are git tags (`stt-v1.0`).
