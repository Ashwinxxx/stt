# Training-only background sounds: sources, licences, credits

Downloaded 2026-11-17 with the owner's approval, for sv1_F's background-voice augmentation (`docs/history/plans/sv1_F.md`).
**Training only: never used to build benchmark or test audio.** None of these files is among the benchmark's own
sounds (`docs/BENCHMARK.md`, `data/bench/noise_sources/`); the AFN Naples radio series used by the benchmark is
avoided entirely. Files live in `data/train_noise/` (git-ignored, D:); `data/train_noise/sources.json` holds the
URL, checksum, licence and author of every file. The audio itself is not redistributed.

Licences allowed (owner, 2026-11-17): CC0, public domain, CC BY, CC BY-SA. No NC, no ND.

## DEMAND (CC BY 4.0)

Zenodo 10.5281/zenodo.1227121, 16 kHz zips, channel 1 used; md5 checked against Zenodo.

| Scene | Zip | md5 | Use |
|---|---|---|---|
| PRESTO (restaurant) | PRESTO_16k.zip, 111.3 MB | b98d2e6854eeebb397f29a8ad7457092 | cafe / crowd |
| OMEETING (meeting room) | OMEETING_16k.zip, 82.7 MB | 62f7cfe7fe6d30b7d8a215fe37c2dfd2 | chatter |
| PSTATION (station hall) | PSTATION_16k.zip, 119.4 MB | d7448009f6c2aeb6ba570375df1750a3 | crowd |

Credit: J. Thiemann, N. Ito, E. Vincent, "DEMAND: a collection of multi-channel recordings of acoustic noise in
diverse environments" (2013). https://creativecommons.org/licenses/by/4.0/

## Wikimedia Commons: broadcast speech ("TV")

sha1 checked against Commons.

| File | Licence | Author / credit |
|---|---|---|
| NewsReal Episode 015 (06-28-2019) (IA newsreal015).mp3 | CC0 | Misanthropic_Gods (via Internet Archive) |
| Troxler, Lee - Office of the Press Secretary- Radio Actualities, News Summary (1981-1983) - DPLA - f8947264af9f2a1b4449399f35847e9a.mp3 | Public domain (US federal government work) | White House Office of Records Management (via DPLA) |
| TCLP 2010-05-09 News (IA Tclp2010-05-09News).mp3 | CC BY-SA 3.0 US | Thomas Gideon, "The Command Line Podcast" |
| Gandhi - His Spiritual Message to the World, 17 October 1931.mp3 | Public domain | Mahatma Gandhi |
| Arundhati Roy BBC Radio4 Bookclub 2 Oct 2011 b015brn8.flac | CC BY 3.0 | BBC |
| Mark Carney - Today - 8 Aug 2013.flac | CC BY 3.0 | BBC |

## Wikimedia Commons: music (under the "TV" speech)

| File | Licence | Author / credit |
|---|---|---|
| Sami-ninne-Sri ragam-Ramakrishnamurthy.wav | CC BY 3.0 | Ramakrishnamurthy |
| Ninnukori, Ramakrishnamurthy (.wav; full file title in `data/train_noise/sources.json`) | CC BY 3.0 | Ramakrishnamurthy |
| Desh - Tejas Mallela.wav | CC BY-SA 4.0 | Tejas Mallela |
| Kharaharapriya.wav | CC BY 3.0 | performer (credit in `data/train_noise/sources.json`) |
| Electric Guitar Jaya Bharata Jananiya Tanujate instrumentals.wav | CC0 | Wikimedia user Vishnuvvbvvvvvbbv |
| Flute Music Mithadka Vijeth.wav | CC BY-SA 4.0 | Bharathesha Alasandemajalu |

Licence texts: CC BY 3.0 https://creativecommons.org/licenses/by/3.0/ · CC BY-SA 3.0 US
https://creativecommons.org/licenses/by-sa/3.0/us/ · CC BY-SA 4.0 https://creativecommons.org/licenses/by-sa/4.0/ ·
CC0 https://creativecommons.org/publicdomain/zero/1.0/

## Already local

- **IndicVoices Kannada** (AI4Bharat, CC BY 4.0): Kannada chatter voices and the "TV" Kannada voice. Speakers used
  by the benchmark and dev_natural_kn's speakers are excluded (`docs/history/plans/sv1_F.md`).

**Note on ShareAlike:** CC BY-SA applies to the sound files and adaptations of them (the mixed training audio, kept
local). Whether a model trained on them is an adaptation is unsettled; the model card will credit all sources above.
