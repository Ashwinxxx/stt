# Dialog API: gateway ↔ brain

The contract lives with the brain, in the Runamarga-LLM repo (the folder next to this one):
**`../Runamarga-LLM-pinned/docs/DIALOG_API.md`** (the pinned copy the gateway runs, `configs/gateway.yaml` `brain_src`; the
working file is in `../Runamarga-LLM`). That file is the single source of truth; this page only points to it.

| | |
|---|---|
| Version the gateway follows (2026-11-25) | tag `llm-v0.6` (`7a061a4`) |
| STT's own older copy | in git: `docs/DIALOG_API.md` at `1e0887f` |
| What the gateway implements | `src/runamarga_gateway/call.py` (module doc), [GATEWAY.md](GATEWAY.md): `start` (with the lead's `honorific`), `turn`, `ack_check` / `ack_ok`, `cancel`, `commit`, `spoken`, `end`; `reply_end` `ack`, `commit_early`, `segments` (`refusal_confirm`), `hon`; actions, with `data_deletion_request` (also as the answer to `end`); the empty turn after a silent `refusal_confirm` / `delete_confirm`; `reply_end.lang`; no clip before the disclosure |
| `abort` | on (`configs/gateway.yaml` `brain_abort: abort`; Runamarga-LLM `66deca9`, tag `llm-v0.4`, and later) |
| Not sent by the gateway | `reload_bank` (for the operator), `consent_at` and `review_consent` in `start` (no consent time or review consent in the call metadata yet) |
