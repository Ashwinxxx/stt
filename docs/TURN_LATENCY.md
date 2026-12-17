# STT ≤ 150 ms: candidates and end of turn (2026-11-13)

**Goal:** end of speech → usable text, p90 ≤ 150 ms, with ≤ 2% wrong early cuts after cancellation. No model retraining.
- **Scripts:** `scripts/bench/turn_study.py` (GPU, collect), `scripts/bench/turn_analyse.py` (CPU), `scripts/bench/live_latency_check.py` (wall clock).
- **Numbers:** `experiments/2026-11-13_turn_latency/report.json` and `live_check.json`.
- **Code:** `kanglish_stt.service.pipeline` (`turn_mode: candidate`) and `kanglish_stt.service.turn`.

## How it works

| Event | When | Text |
|---|---|---|
| `final_candidate` | after `candidate_silence_ms` of silence | decoded **speculatively** from `candidate_silence_ms − 60 ms` of silence on, so it is ready at the candidate time; tiny gaps between words never trigger a decode |
| `candidate_cancelled` | the speaker goes on before the end of turn | the words stay as the start of the same turn and merge into the next final |
| `end_of_turn` + `final` | after `eot_fallback_ms` of silence (or the turn detector, if enabled) | the candidate's text is reused, with no second decode |

Partials go out every 200 ms of speech, and none during a pause.

## Method

- **Clips:** each clip is one real turn (one side saying one thing). It is fed at 8 kHz through the service endpointer with its own quiet line before and after.
- **Pauses:** every pause inside a turn is a chance to cut it wrongly, and the pause into the padding is the real end.
- **Decode:** at every pause of 50 ms or more, the text so far was decoded with STT v1 (sv1_D, fp32, GPU). The decode time was measured: **p50 47.5 ms, p90 55.7 ms** (about 38 ms + 3 ms per second of audio).
- **Sets:**
  - train: 600 clean training turns, to fit the detector
  - dev_conversations: 156 turns, to choose settings
  - test_new_speakers: 1,051 turns, report only; 1,033 had a turn end seen
- **Saved demo sessions:** 0, and demo sessions keep no audio, so they cannot be replayed.
- **Padding fix:** the end-of-turn padding is now at the clip's 1st-percentile level. At the 10th percentile (used on 2026-11-11), the padding read as speech after quiet stretches, and the turn end was seen in only 716 of 1,051 test clips.

## Results

**Candidates with the end of turn after 450 ms of silence** (recommended fallback; detector off). Test is new speakers, dev is in brackets:

| Candidate silence | Candidate latency p50 / p90 | Wrong early cuts (after cancellation) | Turns with a cancelled candidate | End of turn p50 / p90 |
|---|---|---|---|---|
| 80 ms | 80 / 80 ms | 1.45% (0.0%) | 23.9% (15.4%) | 450 / 450 ms |
| **100 ms** | **100 / 100 ms** | **1.45% (0.0%)** | **19.7% (14.7%)** | **450 / 450 ms** |
| 120 ms | 120 / 120 ms | 1.45% (0.0%) | 15.9% (14.1%) | 450 / 450 ms |
| 150 ms | 150 / 150 ms | 1.45% (0.0%) | 11.7% (13.5%) | 450 / 450 ms |
| *today: no candidate, 400 ms silence* | *text 457 / 466 ms* | *2.03% (1.28%)* | – | *400 / 400 ms* |

**Wrong early cuts by end-of-turn silence**, test (dev): 400 ms 2.03% (1.28%), 425 ms 1.74% (0.64%), **450 ms 1.45% (0.0%)**, 500 ms 0.97% (0%), 600 ms 0.77% (0%).

**Wall clock, live:** the running demo, 20 test turns streamed in real time with 20 ms frames, S = 100 ms, end at 450 ms. **STT p50 133 ms, p90 136 ms** (max 151 ms); end of turn p50 471 ms, p90 486 ms. The overhead over the 100 ms of silence (about 35 ms) is framing, the 10 ms detection step, the network hop and the event loop.

## Turn detector (data-driven, no word lists)

- **(a) Text completeness:** a character-n-gram logistic classifier. It was trained on our transcripts' real turn ends (9,431 whole turns from training labels and script lines, minus dev and test) against 18,226 of the same turns cut at an earlier word.
- **(b) Audio cues:** pause length, energy fall over the last 200 ms, and pitch fall over the last 300 ms.
- **Fitting:** they were combined in a logistic model on the train pauses. The threshold and fallback were chosen on dev, which allows ≤ 2% wrong cuts.

How well each cue separates real turn ends from pauses inside turns (AUC):

| | train | dev | test |
|---|---|---|---|
| text completeness | 0.77 | 0.83 | **0.68** |
| energy fall | 0.62 | 0.52 | 0.54 |
| pitch fall | 0.58 | 0.48 | 0.53 |

**Result: off for now.** The best dev setting (text + silence, S = 100, threshold 0.64, fallback 400) ended turns earlier on dev (p50 290 ms). On new speakers it cut **4.7%** of turns wrongly (text + audio: 4.3%), against 1.45% for 450 ms of silence. Text completeness generalises only partly, and the energy and pitch cues are near chance on telephone audio. It stays available (`eot_detector: silence+text` / `silence+text+audio`, `eot_threshold`). It needs real-call turns to train on.

**(c) Open-source turn models.** I only read their pages; nothing was downloaded.

| Model | Input | Licence | Languages | Notes |
|---|---|---|---|---|
| Pipecat **Smart Turn v3.2** | audio (16 kHz, ≤ 8 s) | BSD-2-Clause | 23, including Hindi, Bengali and Marathi; **not Kannada** | Whisper-Tiny based, ~8 M params, ~10–65 ms on CPU; the best fit to try on Kanglish (audio only, permissive), needs a check on our data |
| LiveKit **turn-detector** | text | LiveKit Model License (not OSI) | 14, including Hindi; **not Kannada** ("undefined" otherwise) | Qwen2.5-0.5B fine-tune, CPU |
| **TEN Turn Detection** | text | Apache-2.0 | English, Chinese | Qwen2.5-7B (8 B params): too large for this latency |
| **Silero VAD** | audio | MIT (one page badge says CC BY-NC 4.0; check the LICENSE file) | language-agnostic | voice activity only, not end of turn |

## GPU cost

- **Partials per stream** (one decode per interval of speech): 150 ms about **33%** of the GPU, **200 ms about 25%**, 300 ms about 16% (RTX-class laptop GPU, sv1_D fp32).
- **Speculative decode:** one per pause of S − 60 ms or more, about 1.6 per turn.

## In calls, through the gateway

Gateway acceptance test, 50 locked new-speaker clips as synthetic phone calls (μ-law, network jitter up to 30 ms, 2%
loss), brain llm-v0.10, 2026-12-01 (`experiments/2026-12-01_gateway_acceptance.json`). Times after the true end of speech:

| | p50 | p90 |
|---|---|---|
| STT candidate at the gateway | 250 ms | 334 ms |
| First sound at the phone (acknowledgement clip or reply, mock TTS) | 421 ms | 746 ms |
| Reply audio at the phone | 792 ms | 918 ms |

The candidate arrives about 150 ms later than on one clean stream (above): the gateway's jitter buffer (60 ms), the
network jitter and the 20 ms frame clock come first.

**The 2026-11-25 numbers were too low** (candidate 158 / 204, first sound 343 / 752 ms). The test script read and
measured each clip (file, resampling, Silero) on the same event loop that sends its 20 ms frames, right before the
clip. The sender fell behind meanwhile and then sent the clip's first frames at once, so the clip reached the gateway
earlier than the moment all stages are measured from: 50-400 ms, more on long clips (some candidates came out
negative). Checked: blocking the sender 300 ms before each clip lowered the measured times by 250-300 ms. The script
now loads every clip before the first call and reports each clip's sender lag (`sender_lag_ms`,
`clips_with_a_harness_stall`; 0 in this run, largest lag 28 ms).

Two call-path fixes of the same day: the gateway built a whole brain on its event loop for every new call and every
`/health` (1.1-4.2 s; all calls' audio paused), now built on a worker thread; and the partials below cost a call's
stream its real time on a busy GPU (a 6.7 s turn fell 3.2 s behind, its end came 3.5 s late), so the gateway opens
its streams with `partials=0`.

## Recommendation (set in `configs/service.yaml`)

- **Candidate after 100 ms of silence:** p90 100 ms in the simulation and 136 ms on the wall clock, leaving headroom under 150 ms. 120 ms halves the cancellations a little (15.9% against 19.7%) but leaves only about 0–15 ms of wall-clock headroom.
- **End of turn after 450 ms of silence:** wrong early cuts 1.45% on test and 0% on dev, both ≤ 2% and better than today's 400 ms (2.03%). The detector stays off (`eot_detector: none`).
- **Partials every 200 ms** (for the demo UI; the call gateway turns them off with `partials=0`, 2026-12-01).
- **Joined finals stay on (1.0 s),** for the rare long pause inside a turn.
- **To switch back:** `turn_mode: silence` restores today's behaviour (`endpointer.min_silence: 0.4`).

**What a consumer must handle:** in about 1 in 5 turns a candidate is cancelled and replaced. The LLM step should start on `final_candidate`, and drop that work on `candidate_cancelled`.
