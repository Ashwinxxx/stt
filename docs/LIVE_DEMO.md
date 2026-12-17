# Runamarga Live STT (local demo UI)

```
.venv\Scripts\python.exe -X utf8 scripts\run\live_demo.py        # then open http://127.0.0.1:8092 in Chrome
.venv\Scripts\python.exe -X utf8 scripts\run\live_demo.py --record-debug   # + save each session (audio, events, settings) to data/demo_debug
.venv\Scripts\python.exe -X utf8 scripts\run\replay_session.py    # explain the newest recorded session turn by turn; replay it with other gates
```

- **Dropped turns stay visible:** a turn the service drops (loudness gate, no words) stays in the transcript, greyed out, with the reason and the levels. Text is never silently removed.
- **Debug recordings** (`--record-debug`, off by default) hold the speaker's own voice: local only (`data/` is git-ignored), never committed.

- **Model and pipeline:** STT v1 (`configs/service.yaml`: sv1_D), clean-up (place names, amount-unit safety net, auto-lexicon back-translit) and slots, over the service's own `WS /v1/stream?…&slots=1`.
- **GPU:** the model needs about 2 GB. Stop the voice test tool (port 8090) first if both don't fit.
- **Local only:**
  - It binds 127.0.0.1, refuses other Host headers and sends a Content-Security-Policy that allows only this origin.
  - It loads nothing from the internet: Inter and Noto Sans Kannada are bundled in `src/kanglish_stt/demo/static/fonts/` with their SIL Open Font License files.
  - The demo never records real calls.
- **Save to benchmark** (2026-11-16): every finished turn has a button for this. It is meant for your own test speech only.
  - **What it saves:** that turn's audio (cut from what the page sent; the last 10 minutes are kept in the page), the service's own final event (text, timings, slots, flags) and an optional reference text.
  - **Where:** a `live` run in the benchmark ([BENCHMARK.md](BENCHMARK.md)), one per demo session; the audio goes to `data/bench/audio/live/`.
  - **When:** nothing is saved without the click.
- **What is saved:** a session goes to PostgreSQL (`demo_sessions`: transcript, summary and settings as JSON, no audio) **only** when "Save session" is clicked. "Export JSON" downloads the same content as a file.

## What the page shows

| Area | Content |
|---|---|
| Control | Microphone button, phone-quality toggle (8 kHz, default on), input device name, live level meter, a "no sound" hint |
| Pipeline strip | Mic → VAD → STT → Clean-up → Slots → LLM → TTS; the active stage pulses; LLM and TTS are greyed, "coming next" |
| Live transcript | Partial text word by word while speaking (new words fade in), then a bubble per finished turn with time and confidence. English words are tinted, Kannada words plain; low-confidence words are softly underlined; review flags are shown as small tags |
| Latency bar per turn | End-of-speech wait, model, clean-up, slots, total; green ≤ 500 ms, amber above; tooltip with the parts |
| Slots | Loan type, amount (₹ in lakh / crore), want / don't want, place, phone (masked). Value plus the turn's confidence. "changed" when a value changes, "check" on conflicts or negations ("ಐದು ಕೋಟಿ … ಇಲ್ಲ") |
| Session | Turns, average and p90 latency, turns within target, slots captured; Export JSON; Save session |

## Latency, per turn (from the stream's `final` event)

- `endpoint_wait_ms`: stream time from the end of speech to the turn closing, which is the endpointer's silence (0.4 s).
- `model_ms`: the model.
- `post_ms`: clean-up.
- `slots_ms`: slots and flags.

The total is their sum.

## Code and tests

- **Server:** `src/kanglish_stt/demo/app.py`, which mounts the service app and adds `/`, `/api/info`, `POST /api/sessions` and `/static`.
- **Page:** `static/index.html`, `styles.css`, `app.js` (DOM, microphone, WebSocket), `client.js` (logic, no DOM) and `worklet.js` (capture).
- **Tests** (`tests/unit/test_live_demo.py`):
  - local-only rules
  - stream fields with and without `slots=1`
  - save validation; saving to the test database; nothing saved without the click
  - the client-logic tests (`static/tests.js`, 20 tests: resampling, PCM16, the event-to-session state machine, slot conflicts, latency, summary, export), run in headless Chrome. They can also be opened at `http://127.0.0.1:8092/static/tests.html`.
