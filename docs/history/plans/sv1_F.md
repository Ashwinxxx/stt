# Plan: sv1_F (prepared, NOT started; 2026-11-17)

> **Outcome (2026-11-17): trained, failed, not promoted.** The best epoch was 6 (686 steps). Results:
> - background speech: 54.4 → 52.5% (only −2 pt);
> - clean WER: +0.74 pt;
> - Vaani English: 21.5% (limit 18%);
> - the gate fails.
>
> Owner decision: STT training experiments are stopped, and sv1_D + loudness gate 10 dB stays STT v1. See
> `docs/STT_LESSONS.md`. The plan below is kept as it was run.

**Goal.** Fix in the model what the front end could not (`docs/NOISE_FRONTEND.md`): speech in the background
(TV, Kannada chatter, cafe: 54.4% WER on the bench vs 24.9% for non-speech backgrounds) and high / female voices
(about twice the WER). Recipe = sv1_D's, unchanged; only the data changes.

## Recipe (= sv1_D, `configs/finetune/sv1_F.yaml`, draft)

From the verified SraVaani-1.0 rebuild; top 2 encoder layers + decoder + joint; LR 5e-5; effective batch 32
(2 × 16); fp16 mixed; 8 s clip cap; 88% GPU memory limit; repeat cap 3 per sentence; selection on the mean of the
scripted dev and dev_natural_kn; early stop after 4 epochs without improvement.
**One addition:** keep every epoch's weights and run the Vaani English check (`scripts/vaani_en_check.py`, 150
fixed clips) on each, as for sv1_E2. sv1_E showed that more optimiser steps cost English (18.8 → 45.0%), and sv1_F
has ~1.5× sv1_D's steps per epoch.

## Data

| Part | Hours (train, after caps) | Source | Note |
|---|---|---|---|
| sv1_D's training data, unchanged | 1.91 | `auto_v3/train_tel.jsonl` (2,034 clips after the cap) | Q4 spk02 / spk05 (sv1_A-verified), script labels, IndicVoices 0.47 h, empty clips; its 30% pink / babble copies stay |
| **+ background-voice copies** | **+0.70** | 50% of the Kanglish clips (~750), each mixed once with one of: TV / radio speech + music (1/3), Kannada chatter (3 voices, 1/3), cafe / crowd (1/3); SNR uniform 0–15 dB | label = the caller's words only, so the model learns to ignore the background; the clean originals stay |
| **+ high / female voice weight** | **+0.25–0.35** | the clips we already have: Kanglish clips with median F0 ≥ 220 Hz (measured; 200 Hz would mostly double spk05, a high-voiced male at a median 207 Hz) get one extra copy (within the 3-per-sentence cap); the IndicVoices share is re-drawn to **~40% female by hours** (owner, 2026-11-17; gender from IndicVoices' own metadata: 363 h female / 1,133 speakers in the train pool; IndicVoices is CC BY 4.0), same 0.47 h; the Kannada-chatter backgrounds are also ~40% female voices | all 5 Q4 training speakers (spk01/02/05/06/07) are male, and spk03, the one female Q4 speaker, is test-only. So female voice here comes from IndicVoices (labelled) and any high-F0 Q1/Q3 script clips (gender not labelled). Real female callers (recording sheet / real calls) are the proper fix. |
| **Total** | **≈ 2.9 h** | | vs 1.91 h for sv1_D |

**Separate from the locked noisy test set (`bench_noisy_v1`).**
- *IndicVoices speakers (owner, 2026-11-17):* the bench draws babble from the whole IndicVoices train pool. The
  builder lists every IndicVoices clip the bench used (regenerated from the locked seeds of every babble condition,
  noisy and no-speech), and **excludes those speakers from all of sv1_F**: the chatter backgrounds *and* the
  IndicVoices speech share (plus dev_natural_kn's speakers, as before). sv1_D's own IndicVoices clips from those
  speakers are re-drawn.
- *TV and cafe:* the bench used DEMAND PCAFETER and 3 Wikimedia radio files + 3 music files. Training uses
  **different recordings** (below). The builder checks every noise file's sha256 against `variants.json`.
- The leakage guard still checks every clip against all locked test sets, the benchmark hashes and the held-out
  speakers.

**Downloads (approved in principle 2026-11-17: other DEMAND scenes, CC BY 4.0; Wikimedia radio / music with CC0 /
CC BY / CC BY-SA only, no NC / ND). Exact list for the final OK; nothing downloaded yet.** None of these files is in
the bench (`data/bench/noise_sources/`); the bench's AFN Naples series is avoided entirely (same newsreaders).

*DEMAND (Zenodo 10.5281/zenodo.1227121, CC BY 4.0, Thiemann, Ito & Vincent 2013), 16 kHz zips, channel 1 used:*

| File | Size | md5 (Zenodo) | Use |
|---|---|---|---|
| PRESTO_16k.zip (restaurant) | 111.3 MB | b98d2e6854eeebb397f29a8ad7457092 | cafe / crowd |
| OMEETING_16k.zip (meeting room) | 82.7 MB | 62f7cfe7fe6d30b7d8a215fe37c2dfd2 | chatter |
| PSTATION_16k.zip (station hall) | 119.4 MB | d7448009f6c2aeb6ba570375df1750a3 | crowd |

*Wikimedia Commons, speech for "TV" (checked 2026-11-17 via the Commons API; sha1 recorded at download):*

| File | Size | Licence | Author |
|---|---|---|---|
| NewsReal Episode 015 (06-28-2019) (IA newsreal015).mp3 | 63.7 MB | CC0 | Misanthropic_Gods |
| Troxler, Lee - Office of the Press Secretary- Radio Actualities, News Summary (1981-1983) - DPLA - f8947264af9f2a1b4449399f35847e9a.mp3 | 66.6 MB | Public domain | White House Office of Records Management |
| TCLP 2010-05-09 News (IA Tclp2010-05-09News).mp3 | 31.3 MB | CC BY-SA 3.0 US | Thomas Gideon |
| Gandhi - His Spiritual Message to the World, 17 October 1931.mp3 | 6.7 MB | Public domain | Mahatma Gandhi |
| Arundhati Roy BBC Radio4 Bookclub 2 Oct 2011 b015brn8.flac | 3.1 MB | CC BY 3.0 | BBC |
| Mark Carney - Today - 8 Aug 2013.flac | 1.9 MB | CC BY 3.0 | BBC |

*Wikimedia Commons, music under the "TV" speech (Indian music, unlike the bench's Western pieces):*

| File | Size | Licence | Author |
|---|---|---|---|
| Sami-ninne-Sri ragam-Ramakrishnamurthy.wav | 43.2 MB | CC BY 3.0 | Ramakrishnamurthy |
| Ninnukori, Ramakrishnamurthy (.wav; full file title in `data/train_noise/sources.json`) | 33.4 MB | CC BY 3.0 | Ramakrishnamurthy |
| Kharaharapriya.wav | 32.5 MB | CC BY 3.0 | performer (credit in `data/train_noise/sources.json`) |
| Desh - Tejas Mallela.wav | 32.7 MB | CC BY-SA 4.0 | Tejas Mallela |
| Electric Guitar Jaya Bharata Jananiya Tanujate instrumentals.wav | 37.1 MB | CC0 | Vishnuvvbvvvvvbbv |
| Flute Music Mithadka Vijeth.wav | 38.9 MB | CC BY-SA 4.0 | Bharathesha Alasandemajalu |

Total: DEMAND 313.4 MB + Wikimedia speech 173.3 MB + music 217.8 MB = **≈ 705 MB** (D:, `data/train_noise/`,
git-ignored; training use only, never the bench). Kannada speech for "TV" comes from IndicVoices (local), so the TV
mix is: one louder English or Indian-English broadcast voice *or* one IndicVoices Kannada voice, + music at −9 dB.
CC BY / CC BY-SA attribution goes in `docs/BENCHMARK_LICENCES.md`-style credits (`docs/TRAINING_SOURCES.md`); the
audio is not redistributed (only the trained model), and ShareAlike applies to the sound files themselves.

## Time (RTX 3050)

- Build the data: ~20 min CPU (mixing ~750 copies, F0 of ~1,500 clips, IndicVoices re-draw).
- Training: sv1_D took **63.5 min** for 1.91 h × 17 epochs (≈ 3.7 min per epoch, best at epoch 12). With 2.9 h:
  ≈ 5.7 min per epoch → **≈ 1.6 h** expected (17 epochs), at most ≈ 2.4 h (25 epochs).
- Checks: Vaani English per epoch (~2 min each, ~35 min), full gate ~1.5 h, benchmark run ~25 min.
- **Total ≈ 4–4.5 h**, overnight-safe; nothing else on the GPU meanwhile (live demo stopped).

## Pass conditions (owner, 2026-11-17)

1. **Vaani English (model only, 150 clips) ≤ 18%.** sv1_D: 15.8%. An epoch above 18% cannot be chosen.
2. **Clean WER not worse than sv1_D:** bench clean 9.58%, test_new_speakers 8.61% (paired bootstrap over
   conversations, as the gate does; reported with its interval).
3. Reported, the reason for the run: bench noisy WER by background type (speech bg 54.4%, non-speech 24.9%), text on
   background-speech clips (73%), WER by pitch band and gender, slots under noise; codecs; latency unchanged
   (same model size).
4. The full gate is reported as for sv1_D (gate v2); promotion stays an owner decision.

## Order of work (after your OK)

1. You approve the downloads (or the reduced, no-download version).
2. Write `scripts/build_sv1_F_data.py` (sv1_D's builder + the copies above), dry run, show the composition.
3. Smoke test, then train → per-epoch Vaani English → gate → benchmark run → report. No promotion, no commit
   without review.
