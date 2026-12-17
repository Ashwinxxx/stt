# Benchmark licences and credits

Public Kannada benchmarks used by the evaluation gate (`scripts/bench/eval_gate.py`). **Evaluation only: never used for
training.** Every benchmark clip's audio hash is in `data/work/locks/benchmark_audio_hashes.txt`, and the leakage
guard (`kanglish_stt.split_guard`) refuses any training or dev clip with the same audio. Audio and transcripts stay
local in `data/external/benchmarks/` (git-ignored, D:).

Checked on **2026-11-06**. Licence wording is quoted where we could read it; where sources disagree, both are recorded
and the entry is flagged **LEGAL REVIEW**.

| Benchmark | Official SraVaani-1.0 Kannada WER | Status | Licence (short) | Review |
|---|---|---|---|---|
| FLEURS | 21.4 | downloaded | CC BY 4.0 | ok |
| Kathbath (test-known, test-unknown) | 16.6 | downloaded, Kannada extracted | CC0 (packaging) vs CC BY 4.0 vs CC BY-SA 4.0 | LEGAL REVIEW |
| Vaani | 54.1 (English 14.8) | **not downloaded: access refused** | CC BY 4.0 | ok once access works |
| RESPIN-S1.0 | 27.4 | **not downloaded: no direct download found** | CC BY 4.0 (AIKosh) | confirm on the official page |
| IndicTTS Kannada | 17.4 | downloaded (Vistaar split + seeded 1 h subset) | IIT Madras EULA vs CC BY-SA 4.0 | LEGAL REVIEW |

## FLEURS
- Source: https://huggingface.co/datasets/google/fleurs (config `kn_in`, `test` split; `data/kn_in/test.tsv` and
  `data/kn_in/audio/test.tar.gz`, 0.6 GB).
- Licence: **CC BY 4.0** (dataset card metadata `license: cc-by-4.0`), https://creativecommons.org/licenses/by/4.0/
- Credit: Google, FLEURS. Conneau, A. et al. "FLEURS: Few-shot Learning Evaluation of Universal Representations of
  Speech." IEEE SLT 2022 (arXiv:2205.12446).

## Kathbath (AI4Bharat, IndicSUPERB)
- Source: https://github.com/AI4Bharat/IndicSUPERB — clean test audio
  `https://objectstore.e2enetworks.net/indic-superb/kathbath/clean/testkn_audio.tar` (3.4 GB, all languages) and
  `.../testunk_audio.tar` (2.1 GB), transcripts `.../transcripts_n2w.tar` (0.2 GB). Kannada extracted; full archives
  deleted after extraction. Splits: `test_known` and `test` (= test-unknown).
- Licence, as stated by each source (they disagree):
  - IndicSUPERB repository: the dataset packaging is released under **Creative Commons CC0**; AI4Bharat waives
    copyright and related rights to the extent the law allows. Code and models: MIT.
  - Hugging Face `ai4bharat/Kathbath` card metadata: **cc-by-4.0** (its loader text repeats the CC0 statement and
    notes the raw text comes from IndicCorp).
  - AIKosh listings of Kathbath Kannada subsets: **CC BY-SA 4.0**.
  - **LEGAL REVIEW**: three different licences for the same data. Evaluation-only use with attribution is compatible
    with all three; redistribution would need the strictest (CC BY-SA 4.0) to be checked.
- Credit: AI4Bharat, IndicSUPERB / Kathbath. Javed, T. et al. "IndicSUPERB: A Speech Processing Universal
  Performance Benchmark for Indian Languages." AAAI 2023 (arXiv:2208.11761).

## Vaani (ARTPARK / IISc, Project Vaani)
- Source: https://huggingface.co/datasets/ARTPARK-IISc/Vaani-transcription-part — Kannada test (9 parquet files,
  2.9 GiB) and English test (1 file, 0.39 GiB): **3.3 GiB** in total (less than the 5.8 GB estimated earlier, which
  included other splits).
- Licence: **CC BY 4.0** (dataset card metadata; https://vaani.iisc.ac.in states CC-BY-4.0).
- Status 2026-11-06: **not downloaded.** Hugging Face answers for account SharathGR08: "Access to dataset
  ARTPARK-IISc/Vaani-transcription-part is restricted and you are not in the authorized list." The same for
  `ARTPARK-IISc/Vaani`. The terms must be accepted on **Vaani-transcription-part** itself (a separate gated repo),
  and the request may need approval by ARTPARK.
- Credit: ARTPARK and IISc Bengaluru, Project Vaani (funded by Google). https://vaani.iisc.ac.in

## RESPIN-S1.0 (IISc SPIRE Lab)
- Source: https://spiredatasets.ee.iisc.ac.in/respincorpus (NeurIPS 2025 Datasets and Benchmarks). The page is
  rendered in the browser; no direct file link could be read from it, and the RESPIN audio is not on Hugging Face
  (only SPIRE's models: `SpireLab/RESPIN`, `RESPIN/Language_Model_Kannada`).
- Licence: **CC BY 4.0** per the AIKosh listing (https://aikosh.indiaai.gov.in/home/datasets/details/iisc_respin_s1_0_corpus.html).
  To be confirmed on the official download page.
- Status: **not downloaded** (needs the Kannada test-split link from the official page).
- Citation: Kumar, S. (Saurabh) et al. "RESPIN-S1.0: A read speech corpus of 10,000+ hours in dialects of nine Indian
  languages." NeurIPS 2025 Datasets and Benchmarks Track.

## IndicTTS Kannada (IIT Madras; AI4Bharat Vistaar)
- Sources:
  - AI4Bharat Vistaar benchmark split: https://github.com/AI4Bharat/vistaar —
    `https://indicwhisper.objectstore.e2enetworks.net/vistaar_benchmarks/indictts.zip` (197 MB, all languages;
    Kannada: 100 clips, 13.1 min, both speakers). This is a published IndicTTS test split.
  - Hugging Face `SPRINGLab/IndicTTS_Kannada` (2 of 6 shards, 2.4 GB): a **seeded ~1 h subset** built by
    `scripts/bench/eval_gate.py --indictts-subset` (both speakers equally, each sentence once, none of the Vistaar
    sentences). **Not the official split: not directly comparable to the model card's 17.4.**
- Licence, as stated by each source (they disagree):
  - IIT Madras "End User License Agreement" for Indic TTS (https://www.iitm.ac.in/donlab/indictts/downloads/license.pdf;
    read from a copy bundled with the Hugging Face dataset `thennal/indic_tts_ml` because the IITM site timed out),
    clause 2.1: "a perpetual, non-exclusive, worldwide, transferable, sub-licensable, royalty-free license to a) make
    copies ... and data; b) modify copies ... and data to create derivative works". Clause 2.2: third parties to
    whom a derivative work is sold "shall not be allowed to further sell, lease, license, sub-license, decompile,
    disassemble or reverse engineer". Redistributors must retain: "COPYRIGHT 2016 TTS Consortium, TDIL, Meity
    represented by Hema A Murthy & S Umesh, DEPARTMENT OF Computer Science and Engineering and Electrical
    Engineering, IIT Madras. ALL RIGHTS RESERVED". No explicit ban on commercial use was found.
  - AIKosh "Kannada ASR benchmark dataset IndicTTS Kannada" (author listed as Microsoft, Digital India BHASHINI):
    **CC BY-SA 4.0**.
  - `SPRINGLab/IndicTTS_Kannada` card: "subject to the original Indic TTS license terms".
  - Vistaar repository: MIT (its text says the licence applies to the fine-tuned models; no separate data licence).
  - **LEGAL REVIEW**: IITM EULA (with the downstream-resale restriction in 2.2) vs CC BY-SA 4.0.
- Credit: IIT Madras (Speech Technology Consortium, TDIL, MeitY; Hema A Murthy, S Umesh), "Indic TTS: A
  Text-to-Speech Database for Indian Languages", https://www.iitm.ac.in/donlab/indictts/ ; AI4Bharat, Vistaar
  benchmark (Bhogale, K. et al. "Vistaar: Diverse Benchmarks and Training Sets for Indian Language ASR",
  Interspeech 2023, arXiv:2305.15386).

## Our own natural-speech dev set
- `dev_natural_kn`: from **IndicVoices** (AI4Bharat, CC BY 4.0; credit in docs/history/PROGRESS.md), validation split,
  Kannada-only clips. **Possibly seen by the base model**: the SraVaani-1.0 paper lists IndicVoices among its training
  sources, so untouched SraVaani-1.0 (and every model fine-tuned from it) may have trained on these recordings.
