# Noise front end study (2026-11-16/17)

> **2026-11-21 (STT cleanup):** the noise suppressors (RNNoise, DeepFilterNet3, DTLN, WebRTC NS) and the TitaNet voice
> lock were removed from the code (git tag `stt-pre-cleanup` keeps them). The loudness gate, the echo gate, the WebRTC
> echo canceller (`.venv-ns`), Silero VAD and resume stay. The results below are kept as written.

Every layer is behind a `frontend.*` / `endpointer.*` setting (a `frontend:` section in `configs/service.yaml`;
defaults in `service/frontend.py`). **All defaults are still OFF**: `configs/service.yaml` is unchanged. Each layer was benchmarked ON vs OFF with sv1_D on the clean test
sets, the locked noisy set (`bench_noisy_v1`), codecs, no-speech clips and 1 real-time stream (the echo and reconnect
layers ran on their reliability conditions only). Baseline = run 4 (all off). Raw numbers:
`experiments/2026-11-16_noise_frontend.json` (layers 1, 2, 5) and `experiments/2026-11-17_noise_frontend.json` (3, 4, 6). Reproduce a comparison with
`scripts/bench/frontend_report.py --off 4 --on <run>`.

Keep rule (owner): noisy WER or slots improve, clean WER not worse by more than 0.3 pt, STT p90 ≤ 150 ms (1 stream,
with the layer's added delay).

## Results

| Layer | Run | Clean WER | Noisy WER | Noisy slots | Speech bg (TV/chatter/cafe) | Non-speech bg (street/fan/office/music/home) | Fake turns/min, no speech | STT p90 1-stream | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| Baseline (all off) | 4 | 9.58% | 35.96% | 74.22% | 54.44% | 24.87% | 3.93 | 124 ms | – |
| 1 Silero VAD | 5 | 10.83% | 36.71% | 73.70% | 54.39% | 26.10% | 2.93 | 142 ms | DROP |
| 1 Hybrid VAD | 6 | 11.02% | 36.83% | 73.89% | 54.56% | 26.18% | 3.13 | 142 ms | DROP |
| 2 RNNoise | 9 | 55.64% | 81.59% | 22.92% | 93.20% | 74.63% | 6.87 | 160 ms¹ | DROP |
| 2 DeepFilterNet3 | 10 | 14.10% | 49.65% | 60.55% | 68.39% | 38.40% | 4.53 | 139 ms | DROP |
| 2 DTLN | 11 | 13.53% | 44.47% | 63.74% | 63.88% | 32.83% | 5.00 | 150 ms¹ | DROP |
| 2 WebRTC NS | 12 | 10.36% | 36.72% | 73.11% | 53.51% | 26.64% | 6.40 | 141 ms¹ | DROP |
| 3 Loudness gate 7 dB | 18 | 10.81% | 38.09% | 74.22% | 56.03% | 27.32% | 0.13 | 127 ms | DROP |
| 4 Voice lock 0.143 | 19 | 10.47% | 36.66% | 73.89% | 54.72% | 25.83% | 1.47 | 144 ms | DROP |

¹ including the method's own delay (RNNoise 23 ms, DTLN 24 ms, WebRTC 7 ms, DeepFilterNet3 0 ms).
Denoise CPU per 20 ms frame (1 thread): RNNoise 1.0 ms, DeepFilterNet3 0.8 ms, DTLN 0.6 ms, WebRTC 0.04 ms.

Reliability layers (their own conditions, 100 barge-ins each, 30 reconnects):

| Layer | Run | Barge-in WER (direct echo) | Barge-in WER (delayed echo path) | Turns merged with echo (direct / delayed) | Verdict |
|---|---|---|---|---|---|
| Off | 4 | 55.71% | 45.87% | 100 / 100 | – |
| 5 AEC (WebRTC AEC3) | 13 | 36.19% | **29.68%** | 98 / 100 | KEEP |
| 5 Agent-speaking gate | 14 | **22.06%** | 34.13% | 82 / 98 | KEEP |
| 5 AEC + gate | 15 | 34.92% | 34.29% | 84 / 88 | KEEP (not better than either alone) |

| Layer | Run | Reconnect WER | Sentences lost at the drop | Resumed | Median recovery |
|---|---|---|---|---|---|
| Off | 4 | 61.66% | 30 / 30 | 0 | 47 ms |
| 6 Resume buffer 5 s | 16 | 31.61% | 9 / 30 | 21 | 92 ms |
| 6 Resume 5 s, race fixed | 17 | **12.44%** | **0 / 30** | 30 | 155 ms |

## What was found

- **VAD (1):** Silero and the hybrid cut fake turns and no-speech hallucinations (10% → 1.7%), but they clip real
  speech: clean WER +1.3 pt, every noise type worse. The energy VAD stays.
- **Noise suppression (2):** every model makes sv1_D worse. sv1_D was trained on noisy telephone audio, so the
  suppressors' artefacts hurt more than the noise does. RNNoise (and to a smaller degree DeepFilterNet3) erases
  whole sentences of some speakers on 8 kHz audio (one clip: 67 speech frames in, 2 out). This was checked on the
  audio directly; it is not a wrapper bug. WebRTC NS is the least harmful and the only one that helped TV/chatter a
  little (54.4 → 53.5%).
- **Loudness gate (3):** it removes background speech almost completely (text on background-speech clips 73% →
  0%, fake turns 3.93 → 0.13 per min), but it also drops real caller turns: 18 clean responses lost a turn, clean
  WER +1.2 pt. Caveat: the bench enrols on another clip of the speaker *without* the gain/pitch change, which is why
  the soft/loud condition collapses (55% WER). In a real call, levels within a call are consistent. The clean false
  drops are real, though, and decide the DROP.
- **Voice lock (4):** 14 clean responses had a real-caller turn dropped (owner requirement: ~0). TitaNet does not
  separate speakers well on short 8 kHz turns: at this threshold it still accepts ~97% of other speakers
  (calibration). On TV it helped slightly (66.5 → 65.7%); on babble it did nothing.
- **Echo (5):** both methods help a lot. The gate wins with a direct echo and AEC wins with a realistic (delayed,
  reverberant) echo path; the combination is no better. **Prerequisite:** the service must receive the agent's
  playback audio as a reference (`StreamSession.feed(samples, ref)`). The WebSocket API does not carry it yet.
- **Reconnect (6):** the first run lost 9 / 30 because the client reconnected before the server had noticed the
  drop. Fixed in `service/app.py` (a resume of a still-closing connection waits up to 1 s for it to park). After
  the fix, 0 / 30 lost.

## Recommended settings (proposal; defaults unchanged until approved)

> **Superseded for the gate (2026-11-17):** the fair re-test below turned the loudness gate ON (10 dB), and after the
> live drop report it runs in `adaptive` mode. Live settings: `configs/service.yaml` and
> [RELEASE_STT_v1.md](RELEASE_STT_v1.md#front-end). The block below is the first study's proposal.

```yaml
endpointer:
  vad: energy            # unchanged
frontend:
  denoise: none          # all four suppressors hurt
  loudness_gate_db: 0    # off: false drops on real callers
  voice_lock: 0          # off: false drops, poor 8 kHz separation
  echo: aec              # when the agent playback reference is wired in; 'gate' if only a "speaking" flag exists
  resume_s: 5            # keep the open turn 5 s after a dropped connection
```

## Other fixes in this round

- **Pitch condition:** librosa's default 2048-sample window is far too long at 8 kHz (±4 semitones gave ~95% WER for
  every model). It now uses n_fft 256 / hop 64 (`variants.pitch_method: pv256`); old runs keep the old method so
  their audio still re-creates exactly. New pitch WER, high / low: sv1_D 18.7 / 25.4%, sv1_E2 16.8 / 23.0%,
  IndicConformer 67.6 / 72.7% (runs 4, 7, 8).
- **Phone slot:** an amount or PIN code (one 6–9-digit number) is no longer read as a phone number. Rule by shape,
  no word lists; tests in `tests/unit/test_slots.py`.
- New bench condition `bargein_ir` (echo through a delayed, decaying echo path); the `frontend` column on
  `bench_responses` (migration 0003); run flags `--set`, `--conditions`, `--streams`, `--scored-only`.

## Environment and models (all local, downloads approved 2026-11-16)

`.venv-ns` (Python 3.11, CPU only) runs `scripts/run/ns_worker.py` (since 2026-11-21: `aec_worker.py`, echo cancellation only): torch 2.1.2, deepfilternet 0.5.6, pyrnnoise 0.4.5,
onnxruntime, livekit 1.2.1 (WebRTC APM), soxr. Models in `models/third_party/` (not in git):
DeepFilterNet3 (MIT / Apache-2.0), DTLN (MIT), TitaNet-L speaker verification (CC BY 4.0), RNNoise (BSD, inside
pyrnnoise), WebRTC APM (BSD, inside livekit). Calibration for the gate and voice lock used TRAINING speakers only
(`scripts/bench/frontend_calibrate.py`).

## Plan only (item 7, not run): retraining for background voices and high voices

The study shows that noise is best fixed in the model, not in front of it: speech backgrounds (TV / Kannada
chatter, 54% WER) are the biggest gap, and high-pitch voices have about twice the WER.

1. **Background voices in training.** Mix TV / radio / crowd / Kannada-chatter recordings into the training audio
   at SNR 0–20 dB on the fly. Use recordings that are *not* the sources in `bench_noisy_v1` (separate files, licence
   checked, owner approves each download). Label = the caller's words only, so the model learns to ignore background
   speech. Start at ~30% of training samples, half of them speech backgrounds.
2. **More female / high-pitch speakers.** Record more female and high-voice callers with the recording sheet (real
   people first). Use pitch / formant augmentation (pv256 method, ±2–3 semitones) only as a supplement.
3. **Same gates as before:** test sets locked; clean WER must not get worse; report per background type and pitch
   band on this bench (compare with run 4); no heavy jobs on the machine while training.
4. **Later, optional:** re-test the loudness gate and voice lock with enrolment inside the same call (real-call
   recordings), and a 16 kHz-capable speaker model, before trying them again.

## Fair re-test of the loudness gate and voice lock (2026-11-17)

Enrolment as in a real call: the caller's first turn (≥ 1 s) of the **same conversation and side**, through the same
channel condition as the clip (same gain, pitch, codec, background type and SNR, another noise segment); a clip that
is itself the first turn is accepted (it enrols). 947 of 1,324 scored clean clips are checked against an enrolment.
Owner's keep rule: clean false drops ≤ 0.3% of caller turns, and text on background-speech clips drops
substantially. Baseline run 4; `--enrol same_call` (default now; the 2026-11-16 method is `--enrol other_clip`).

| Run | Setting | Clean false drops (% of turns) | Text on background-speech clips | Hallucination, non-speech | Fake turns / min | Clean WER | Noisy WER | Verdict |
|---|---|---|---|---|---|---|---|---|
| 4 | off | 0.00% | 73.3% | 10.0% | 3.93 | 9.58% | 35.96% | – |
| 20 | gate 7 dB | 0.52% | 0.0% | 1.7% | 0.13 | 9.89% | 35.96% | fails (drops > 0.3%) |
| **21** | **gate 10 dB** | **0.15%** | **18.3%** | **4.2%** | **1.13** | **9.63%** | **35.96%** | **passes** |
| 22 | gate 13 dB | 0.07% | 33.3% | 5.8% | 1.93 | 9.58% | 35.96% | passes, weaker |
| 23 | gate 16 dB | 0.00% | 53.3% | 8.3% | 2.93 | 9.58% | 35.96% | passes, little effect |
| 24 | voice lock 0.143 | 0.07% | 33.3% | 0.8% | 1.47 | 9.58% | 36.23% | passes the drop rule; TV WER +1.3 pt, STT p90 +6 ms |

- With the fair enrolment the soft / loud collapse is gone (gain WER 55.4% → 11.6%, the baseline's).
- The gate cannot change noisy-set WER: there the caller speaks throughout and the background is mixed relative to
  the caller, so background speech never forms a turn of its own. Its effect is on turns with *only* background
  speech or noise, which is what the rule measures.
- **Recommended: loudness gate 10 dB.** The voice lock does less (33% vs 18% background text) at a cost (TV WER, a
  TitaNet call per turn); not recommended on top.

Echo, live service path (AEC inside the session at 8 kHz; runs 25, 26):

| Run | Setting | Barge-in WER (direct / delayed echo) | Turns merged with echo |
|---|---|---|---|
| 4 | off | 55.7 / 45.9% | 100 / 100 |
| 13 | AEC, offline 16 kHz (2026-11-16) | 36.2 / 29.7% | 98 / 100 |
| **25** | **AEC in the service, 8 kHz stream** | **31.3 / 31.9%** | 100 / 100 |
| 14 | gate with playback reference | 22.1 / 34.1% | 82 / 98 |
| 26 | gate with `agent_speaking` flag only | 52.9 / 43.5% | 66 / 61 |

The live AEC matches the offline result, so the plan holds. The flag-only fallback stops a third of the echo merges but
hardly improves WER; the playback reference is what matters (docs/STT_API.md).

## Adaptive loudness gate (2026-11-17, after a live drop report)

**Symptom (owner, live demo, Bluetooth headset):** partials appeared, then whole sentences vanished. Recorded and
replayed (`scripts/run/live_demo.py --record-debug`, `scripts/run/replay_session.py`; the session audio stays local):
the first turn was unusually loud (-11.7 dBFS, peaks -0.1), the owner's normal speech after it was -22 to -24 dBFS,
and the first-turn gate (10 dB, never updated) dropped 4 of the 5 real sentences (-10.2 to -12.2 dB below). The UI
then removed them without a trace. Mic level itself was fine (speech -16 to -24 dBFS, floor -82 dBFS; the "-62 dB"
on the meter was the silence between sentences).

**Fixes:** (1) dropped turns are never silent: `turn_discarded` carries the words heard, the turn level, the enrolled
level and the gate, and the demo keeps the turn greyed with the reason; (2) `loudness_gate_mode: adaptive`: the
caller's level is the median of the last 5 accepted turns, with a +6 dB wider margin until 3 levels are known (a
very loud or quiet first turn cannot drop the next turns); (3) a max-length cut decodes and gates its own audio (it
reused the speculative text of a longer stretch: repeated words, wrong audio gated). An optional confidence zone
(`gate_keep_conf`) is off: background speech decodes as confidently as the caller (38% -> 57% background text).

Owner's session (36 s, 5 real sentences): gate off 15 words in finals; old gate 5 words (4 sentences dropped);
adaptive 15 words (0 sentences dropped; only 3 stretches with no words dropped).

| Run | Gate | Clean false drops (% of turns) | Text on background-speech clips | Non-speech hallucination | Fake turns / min | Clean WER |
|---|---|---|---|---|---|---|
| 29 | off | 0.00% | 73.3% | 10.0% | 3.93 | 9.57% |
| 30 | old: first turn, 10 dB | 0.15% | 18.3% | 4.2% | 1.13 | 9.62% |
| **37** | **adaptive, 10 dB, warm-up** | **0.07%** | **38.3%** | **8.3%** | **2.33** | **9.57%** |
| 31 | adaptive + confidence zone 0.8 | 0.07% | 56.7% | 9.2% | 3.20 | 9.57% |
| 34 (no-speech only) | adaptive, no warm-up | – | 33.3% | 5.8% | 1.93 | – |

Bench enrolment for the adaptive gate: the caller's earlier turns of the same call (up to 5, each through the clip's
channel), as a live call would have. Noisy-set WER is identical in all runs (the gate acts on background-only turns).
Trade-off: the adaptive gate halves background text (73 -> 38%) instead of cutting it to 18%, because a gate that
keeps a caller whose level swings ~8-12 dB cannot also drop background at that same distance. Owner's rule: missing
customer words is worse than a little extra text.

## End of turn on phone / loudspeaker audio (2026-11-18)

**Symptom (owner, live demo):** a real phone call on loudspeaker into the PC mic. Text was mostly right, but turns did
not end: 18 of 24 turns in three sessions hit the 8 s max length, with up to 4 s of silence inside, and 118
candidate cancellations. Recorded with `--record-debug`, explained with `scripts/run/replay_session.py`.

**Cause (measured):** phone comfort noise is not steady: it drops to near digital silence (-81 dB) between bursts.
The energy floor follows quiet frames fast and loud ones slowly, so it locked onto the dips (floor p50 -67 to
-81 dB); the line noise itself (p50 about -67 dB, p90 about -45 dB) was then 10+ dB above the floor and counted as
speech: 53-60% of the frames Silero VAD calls silent were "speech" to the endpointer. Speech was at -15 to -35 dB.

**Options tested** (turn logic on the sessions, synthetic phone channels, clean clips; then the bench):

| Option | Result |
|---|---|
| Adaptive noise floor (percentile) for the end only | max length 0, but splits real speech (17 turn ends inside speech, cancellations up 118 -> 160): rejected |
| Silero VAD confirms the end (start stays energy) | fixes the sessions, but on its own lost words where Silero is deaf (a distorted loudspeaker voice) and cut soft last words: made safe with the guards below |
| Long pause: end after 0.7 s with nothing within 25 dB of this speaker's level | needed where Silero cannot help (background voices it hears as speech) |

**Chosen (service.yaml `endpointer`):** `end_vad: silero`, `end_vad_silence: 0.7`, `long_pause_s: 0.7`. Safeguards,
each from a failure found on the way: Silero's pause is trusted only if it has heard >= 30% of the turn's energy
speech, or the "turn" is background-level (never on a frame 15 dB above the background); minimum speech is counted by
energy (Silero can never make a turn "too short"); a pause only Silero hears needs 0.7 s, and the usual 0.45 s once
energy agrees; trimming keeps every frame energy still hears (soft last words); a speculative decode taken before
such sound is re-done at the end; the long-pause rule waits while Silero hears speech. Silero costs 0.08 ms per
20 ms of audio; its ONNX session is now loaded once per process (was ~85 ms per call set-up).

**New bench condition** (family `turnend`, `configs/bench.yaml` `variants.line`, `bench.variants.line_channel`): each
locked noisy-set clip with a 1 s pause and a 1.5 s tail, filled with line hiss, phone comfort noise, or a phone call
played on a loudspeaker into a room. The report (`scripts/bench/frontend_report.py`) shows per condition: max-length
turns, turns never ended while streaming, cancellations, end-of-turn time.

| | old (run 39) | **new (run 44)** |
|---|---|---|
| Clean WER | 9.57% | 9.69% (+0.12 pt, limit 0.3) |
| Noisy WER | 35.89% | 35.81% |
| Clean false drops (gate) | 0.07% | 0.07% |
| STT p90, 1 real-time stream | 124.8 ms | 125.4 ms |
| End of turn p90, clean | 450 ms | 495 ms |
| Comfort noise: max-length turns / never ended / cancellations per clip | 6.1% / 86% / 2.55 | **0% / 5% / 0.41** |
| Hiss / loudspeaker: never ended | 0% / 0% | 0% / 0% |
| Owner's 3 sessions (real model): max length / cancellations | 18 / 96 | **2 / 34** |

Comfort-noise WER rises (16 -> 27%) because the old endpointer never ended those turns (one decode of the whole clip)
while the new one ends the turn at the inserted pause, which can fall inside a word; hiss, which always ended there,
has the same WER (29%). Runs 40-43 are the intermediate versions (each failed one rule; fixed above).

**Slots spike (1110 ms):** first use of the place and amount extractors builds their tables (0.3 s + 0.4 s), paid on
the second turn of the first session. Now warmed up at service start (slowest turn's slots: 4 ms).
