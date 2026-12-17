# Changelog

All notable changes to the STT and the call gateway. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versions are git tags; dates are when the change landed. The brain's own changes are in the Runamarga-LLM repository.

## [Unreleased] (branch `stt-cleanup`)

### Added
- Architecture, codebase guide, ADRs, runbook, testing guide, model and dataset cards, third-party licences, NOTICE,
  LICENSE, contributing, security and conduct files (2026-11-28).
- Barge-in gate in the STT front end, **off by default**: `frontend.barge_gate`, and the echo canceller only where echo is
  measured, `frontend.aec_when_measured`; finals then carry the measured echo (2026-11-25).
- Suppression list in PostgreSQL (migration 0005): do-not-call and data deletion requests, keyed hash of the number only,
  spool file and background writer, `POST /v1/outbound/check`, check at call start, operator tool
  `scripts/ops/suppression.py`; fails closed (2026-11-25).
- Integration guide for the telephony provider, the dialler and the TTS team, with its examples tested (2026-11-25).
- Echo study (`scripts/bench/echo_options.py`, [ECHO_OPTIONS.md](docs/ECHO_OPTIONS.md)) and the gateway acceptance test
  (`scripts/bench/gateway_acceptance.py`; 50 locked clips, hybrid brain) (2026-11-25).
- Gateway: the pinned brain (`llm-v0.6`, then `llm-v0.7`); `abort` of a running turn on cancel; no clip before a
  disclosure, refusal, deletion or fixed answer; `data_deletion_request` ends the call as do-not-call; silence at
  `delete_confirm`; Hindi replies need a Hindi voice or are handed off; `spoken` reports an interrupted disclosure (2026-11-25).
- Gateway: acknowledgement clips on the brain's rules-only `ack_ok` (150 ms wait, line free, never twice), recorded-clip
  folder and rotation (placeholder tones until recordings exist), replies played clause by clause with `spoken`, per-turn
  timings and brain milliseconds in the timeline (2026-11-24).
- Gateway: STT events never wait for the brain; silence timeout after a refusal confirmation (`refusal_silence_s`, 6 s); the
  lead's honorific passed to the brain; [PRODUCTION_ORCHESTRATION.md](docs/PRODUCTION_ORCHESTRATION.md) (2026-11-24).
- Period grammar ("per month" / "per year") for amounts; real-STT amount test (2026-11-21).

### Changed
- Single STT model: sv1_D only; other models, noise suppressors, the voice lock, Smart Turn, the learned turn detector and
  loan-word boosting removed from the working tree (tag `stt-pre-cleanup` keeps them); the brain moved to its own
  repository and is imported from `brain_src` (2026-11-21).
- `configs/gateway.yaml`: `brain_src` points to the pinned copy; `brain_abort: abort`; `actions_log`, `suppression: true`.

### Fixed
- The caller's audio stayed about 1 s late for a whole call after a slow call start; the jitter buffer now catches up
  without losing a frame (2026-11-25).
- `fake_call.py` imported a removed name (2026-11-25).
- An agent hang-up did not close the STT connection (2026-11-24).
- The acknowledgement clip said "sir" to everybody; now only with the lead's honorific (2026-11-24).
- A leakage-guard list that is empty or missing now fails loudly (2026-11-21).

### Security
- Phone numbers are hashed on arrival and never stored; call ids that look like phone numbers are replaced; the history
  scan runs before every push.

## [stt-v1.0] - 2026-11-19

### Added
- **STT v1 = sv1_D** (SraVaani-1.0 fine-tune, fp32, CUDA-graph TDT decoder), frozen 2026-11-13 by the owner's decision.
- Streaming service with candidate / end-of-turn events, partials, joined finals, file API ([STT_API.md](docs/STT_API.md)).
- End of turn on phone and loudspeaker audio: Silero confirms the end, 0.7 s long-pause rule (2026-11-18).
- Adaptive loudness gate at 10 dB (2026-11-17); 5 s reconnect resume (2026-11-16); AEC through the playback channel, ready
  and off.
- Per-turn language fields (2026-11-18).
- Call gateway: telephony WebSocket media streams (Twilio, Exotel, Plivo), Asterisk AudioSocket and RTP, jitter buffer,
  G.711, the STT reference channel, the brain through the Dialog API, mock TTS, barge-in; fake phone-call client.
- Benchmark with dashboard and append-only tables; locked noisy set `bench_noisy_v1`; evaluation gate v2; regression list.
- Real-call test storage (consent only), PostgreSQL schema and scheduled tasks.
- Safety: private-name pre-commit check, full-history scan, scripts that answer `--help` without work.

[Unreleased]: compare `stt-v1.0...stt-cleanup`
[stt-v1.0]: tag `stt-v1.0`
