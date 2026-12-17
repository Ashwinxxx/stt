# Known limitations, trade-offs and open items (STT + call path)

Kept up to date with every change to the STT, the gateway or the turn logic. Each row: what is limited, how much it
matters, and how it gets fixed. Last update: 2026-11-20 (CP5c). Details live in the linked docs.

## Speech-to-text (stt-v1.0, frozen)

| Item | Impact | Fix path | Source |
|---|---|---|---|
| sv1_D does not pass the evaluation gate (owner decision to release it) | accuracy on new speakers below the gate | real-call data, then a retrain under the rules in `STT_LESSONS.md` | RELEASE_STT_v1.md |
| Real calls untested: every test set is role-play | real-line accuracy unknown | the real-call test (`REAL_CALL_TEST.md`) | RELEASE_STT_v1.md |
| Noisy speech WER 35.96%, background speech 54.4% (bench run 28) | wrong words in noisy calls | noise front end tuning on real calls; retrain with real noise | BENCHMARK.md |
| Public Kannada benchmarks: sv1_D 2–4 points behind the untouched model (Kathbath, FLEURS) | general Kannada slightly worse | mix general data into the next fine-tune | RELEASE_STT_v1.md |
| Loan-word boosting off (adds false loan words, doubles latency) | some loan words missed | re-tune on real calls | configs/service.yaml |
| 8 kHz only through the gateway; wide-band refused | no gain from HD voice | add 16 kHz L16 / Opus when a provider offers it | GATEWAY.md |

## Turn end and latency

| Item | Impact | Fix path | Source |
|---|---|---|---|
| **450 ms end-of-turn rule** (fixed silence), Silero end-confirmation and the 0.7 s long-pause rule | the full reply waits ~450–800 ms after the caller stops (true end p50 667 ms, 30 fake calls); 1.45% wrong early cuts on test | a learned end-of-turn detector retrained on real calls (the current one failed on new speakers: 4.3–4.7% wrong cuts) | TURN_LATENCY.md, GATEWAY.md |
| Candidate at a 100 ms pause | 19.7% of test turns see a cancelled candidate; speculative work wasted | same detector: confidence instead of a fixed pause | TURN_LATENCY.md |
| **Ack mid-sentence** (~300 ms "ಹ್ಞೂ" / "ಸರಿ" / "Okay" at the candidate) | 6 / 30 fake calls heard an ack cut over their own speech; those calls then got no ack at the real end (never twice in a row) | ack only when the detector is confident; measure cut acks per call on real calls | GATEWAY.md |
| **Early-commit cut-off risk** (commit at the candidate for a short, sure answer) | if the caller was not done, the answer is already stored; a correction arrives as a new turn; a later STT final that differs is ignored; the STT is not told | kept narrow (short, exactly the asked field, no "no", no action); measure early commits followed by more speech on real calls; feed the detector | GATEWAY.md, DIALOG_API.md |
| Final time varies ±50–100 ms run to run on the same clips | latency numbers need several runs | report p50 / p90 over 30 calls | GATEWAY.md |
| Fake-call measurement point: the true end of speech is Silero p ≥ 0.5 on the clean clip (no human labels) | absolute numbers may shift ~10–50 ms | hand-labelled ends on a small real-call set | GATEWAY.md |
| Max utterance 8 s cut | a long answer is split | joined finals cover it; revisit with real calls | configs/service.yaml |

## Gateway and call path

| Item | Impact | Fix path | Source |
|---|---|---|---|
| **Jitter buffer fixed at 3 frames (60 ms)** | +40–60 ms on every turn; 2 frames would make frames late under 30 ms jitter | adaptive depth from measured arrival jitter on real provider streams | GATEWAY.md |
| **Mock TTS only** (tone, ~55 ms per character); **placeholder ack clips** (300 ms tones) | first-audio timings exclude real TTS time to first byte; real ack recordings not made | pick the TTS (interface for a streaming one: `speech.py`); record the ack clips and set `ack_clips` (2026-11-24: loader and rotation built) | GATEWAY.md |
| Echo: the barge-in gate is built, off (`frontend.barge_gate`, `aec_when_measured`; 2026-11-25) | without it the agent's echo merges with the caller's turns on a line without echo cancellation; in the first 2 s of playback the gate lets only a loud caller through | test on a real phone line, then decide the default ([ECHO_OPTIONS.md](ECHO_OPTIONS.md)) | ECHO_OPTIONS.md |
| Brain off the audio loop: **fixed 2026-11-20**: each call runs its brain on its own thread (one worker: turn / cancel / commit stay in order); test: a 300 ms brain leaves every clock gap < 100 ms. **2026-11-24:** STT events no longer wait for the brain (barge-in and cancel act at once; results of cancelled candidates are ignored). The running brain call is aborted on a cancel (`brain_abort`, Runamarga-LLM `66deca9`) | - | done | runamarga_gateway/call.py |
| No authentication / TLS | local or trusted LAN only | reverse proxy with auth before exposure | GATEWAY.md |
| Provider-side hang-up and call transfer not wired | handoff cannot reach a person yet | wire per provider (Twilio / Exotel / Plivo / Asterisk) | GATEWAY.md |
| One GPU, one STT service for all calls | latency grows with concurrent calls | load test, then a second GPU / batching | BENCHMARK.md |
| Suppression list (2026-11-25): the dialler itself is not part of this repo | it must ask `POST /v1/outbound/check` before it dials; calls without a number cannot be suppressed by themselves (`suppression.py unresolved`) | wire the dialler; send `number` and `direction` with every call | GATEWAY.md |
| The disclosure can be interrupted (owner 2026-11-25): `spoken` reports how much was heard | the repetition is the brain's part (not in llm-v0.7 yet) | brain: short disclosure before any data is collected | GATEWAY.md |
| Timelines in memory only (last 200 calls) | no history after a restart | store per-call timings with the call record (CP5 database) | GATEWAY.md |

## Brain (rule baseline before the LLM, CP4 synthetic set: 179 / 200 all-right; 169 / 179 without the LLM-expected items)

| Item | Impact | Fix path | Source |
|---|---|---|---|
| Adjacent number words: **fixed 2026-11-19**: ONE number only for a tens word (20-90) then a single digit ("twenty five" = 25); every other adjacent pair before a scale word is a range ("ten twelve", "ಹತ್ತು ಹನ್ನೆರಡು", "fifty sixty", "six seven"): salary / EMI / sales / balance -> "which one?", loan amount -> upper value + confirm. Still open: pairs without a scale word ("fifty sixty" alone) | they go to the unclear-number path (asked again) | data + the LLM extractor (CP5) | runamarga_brain/extract.py `_range` |
| Question turns: **fixed 2026-11-19** with a closed marker set (ಎಷ್ಟು / ಯಾವ / ಯಾಕೆ / ಏನು / what / which / how / why / "?"): answered per intent, no field taken. Open: a question without a marker ("loan approve ಆಗುತ್ತಾ" works only by intent cue; "will my loan be sanctioned" misses the approval cue); an answer that contains a marker word ("what I get is sixty thousand") is not read | a missed answer is asked again | the LLM (CP5) | configs/brain/dialog.yaml `question_markers` |
| Greetings / small talk change fields ("good morning" -> a callback time) | a wrong stored fact | **LLM-expected (CP5)**: no hand-written greeting lists | tests_brain/synthetic (llm_expected) |
| Romanised Hindi not detected (Devanagari is) | Hindi callers are not handed off | **LLM-expected (CP5)**: language ID on text + the LLM | tests_brain/synthetic (llm_expected) |
| STT-style misspellings missed ("personnel loan", "home lone", "e katha", "ಐದು lack", "sixty k") | 7 / 12 missed | **LLM-expected (CP5)**: LLM fallback (`llm_fallback` hook exists); no hand-written misspelling lists | tests_brain/synthetic (llm_expected) |
| "correct" / "ಹ್ಞೂ" not read as yes at a confirmation; comma-split corrections ("not fifty, sixty thousand") | confirmation / correction missed | data + LLM | tests_brain/synthetic |
| Early-commit word cap 6 | longer sure answers ("I need a loan of five lakh") wait the normal 450 ms | tune on real calls | runamarga_brain/manager.py |
| Kanglish templates (3 variants per plan, Bengaluru urban style, `configs/brain/style.yaml`) are **NATIVE_REVIEW_PENDING** | wording may sound unnatural or wrong to callers | native-speaker review; then the same guide for the LLM (CP5) | configs/brain/dialog.yaml |
| Honorific: **fixed 2026-11-20**: sir / madam only from the lead data (start message `honorific`); unknown -> neither. Open: not stored in `dialog_calls` (resent at every start) | a call without lead data sounds slightly less polite | CRM lead feed (CP5 database) | runamarga_brain/manager.py `_fill` |
| Template variants rotate by turn; a variant is skipped only if said in the last 8 agent turns | a plan used more often than 3 times in 8 turns may repeat (not back to back) | more variants, or the LLM | runamarga_brain/manager.py `_variant` |
| LLM reply length: **fixed 2026-11-20 (CP5b)**: 96 tokens for Kannada / Kanglish, 40 for English, 2 sentences / 22 words; a cut reply -> template | - | - | configs/brain/llm.yaml |
| LLM mode: **hybrid by default (2026-11-20)**: jobs B / C on, job A off (templates speak). Job A with Qwen3-4B (Q4_K_M or Q8_0) is not good enough: the guard catches numbers, plan content and names, but not ungrammatical or impolite Kannada (seen: "ಮತ್ತೆ call ಮಾಡಬೇಡ" (ನೀನು form), "ನಿಮ್ಮ time ಗೆ ಕೊಟ್ತೀನಿ", "ಬರುತ್ತೇನi") | job A stays off | QLoRA on the dataset (fine-tune step 2), then native review of a reply sample | docs/LLM.md |
| Guard fallback with the upgraded guard (plan content, sentence by sentence): Q4_K_M 34.7%, Q8_0 31.0%; plan adherence 86.5% / 85.1% | a third of replies would stay on templates | fine-tune; more plan few-shots | docs/LLM.md |
| Job A is checked per sentence while it streams (a bad sentence stops the request) but released only when the whole reply passed: reply p50 625 / p90 1265 ms (Q4_K_M, full GPU) | slower first audio than templates | release checked sentences early once the plan-content checks can run per sentence | docs/LLM.md |
| Job C trigger is a heuristic: values for unasked fields only, or >= 40% Latin words that are not common English (zipf < 3.5); romanised Kannada also triggers it (one extra ~200 ms call) | extra latency; a misread turn the trigger does not catch stays rule-only | learn the trigger from real-call data | runamarga_brain/manager.py `_needs_intent` |
| Cold prompt cache: the first job A call takes > 700 ms (few-shot prefix); an aborted call caches nothing | every call times out until one finishes | `warm_up()` at Manager start (done); jobs pinned to slots (reply 0, extract / intent 1) | runamarga_brain/llm/gateway.py |
| Rate sentences: **fixed 2026-11-20**: the fixed "sir" is the `{hon}` slot (sir / madam / none, owner decision); wording otherwise unchanged | - | - | configs/brain/dialog.yaml (rate_kn) |
| Kannada words and politeness (2026-11-20, CP5e): lexicon word check (an inflection of a known word passes) + grammar rules for the informal register. Open: a real word in the wrong place passes ("ಊರಿನ ಪುರಾವಿನ ಮೇಲೆ": ಪುರಾವಿನ is an inflection of ಪುರಾವೆ); meaning is not checked | job A stays off | native review of replies; the reply bank keeps replies near approved lines | runamarga_brain/llm/guard.py |
| Qwen3-8B on this GPU: 5.03 GB weights do not fit with the desktop: llama-server puts part of it on the CPU (`--fit`); first token p50 328 ms, reply p50 2.0 s; 27% of job A replies and many job B / C calls time out at 700 ms | not usable for live calls here | a larger GPU (>= 12 GB) or the 4B | docs/LLM.md |
| Best-of-N on the RTX 3050: 3 candidates at once push the first token to p50 422 ms and 66% of replies over 700 ms (and starve jobs B / C) | only best-of-1 here | a bigger GPU, or speculative decoding; keep N = 1 | docs/LLM.md |
| Reply bank: 54% of job A replies are a bank line nearly as is (by design); the bank has 20 owner-checked lines, the rest are NATIVE_REVIEW_PENDING templates | little variety until native lines arrive | the native-writing kit + review sheet | runamarga_brain/llm/bank.py |
| Fine-tune dataset (step 1, 2026-11-20) is small and thin: 160 phrasing / 76 extraction / 163 intent examples; 91% of script examples are duplicates (templated scripts); phrasing is mostly ask (78) and callback (57), confirm only 3 (script confirms ask about the purpose, not the value); no other_language / small_talk / greeting intents; script turns are often incoherent (a rate question answered with "you said call in the evening"); Kannada-script names are not detectable (lines giving a name are replaced whole); formal -> spoken rules NATIVE_REVIEW_PENDING; labels are rule-derived (silver) | a weak fine-tune | native-written dialogues per act (confirm, ask_again, ask_which, small talk), real-call agent turns, a native check of a dataset sample | data/work/llm_ft/report.json, scripts/brain/build_llm_dataset.py |
| Consent notice NOT APPROVED (legal review) | `production` mode refuses to start | legal review | DIALOG_API.md |

## Data and operations

| Item | Impact | Fix path | Source |
|---|---|---|---|
| `data/work/locks/heldout_speaker_hashes.txt` emptied (2026-11-19 11:43) | the leakage-guard test fails; training must not start | rebuild the lock before any training | tests/unit/test_data_files.py |
| Main `stt` database not migrated to 0004 (only `stt_test`) | dialog tables missing in the main database | migrate in CP5 | PROJECT_OVERVIEW.md |
| Open licence questions | release terms unclear | answer the questions in `MODELS_AND_LICENCES.md` §7 | MODELS_AND_LICENCES.md |
| `docs/Runamarga_Voice_Agent_PRD_v2.md` not in the repo | requirement references cannot be checked in-repo | add the PRD | PROJECT_OVERVIEW.md |
