# Model card: sv1_D

sv1_D is the speech recognition model behind STT v1. It transcribes the caller's side of Kannada-English (Kanglish)
loan-qualification phone calls in real time. It is a fine-tune of SraVaani-1.0. The layout follows the Hugging Face
annotated model card; the numbers come from the evaluation gate (2026-11-13) and bench run 28.

## Model details

| | |
|---|---|
| Developed by | the Runamarga STT team |
| Model type | speech recognition, transducer (RNN-T prediction network with a TDT joint) |
| Languages | Kannada and English, mixed within a sentence; output in two scripts (Kannada words in Kannada script, English words in Latin) |
| Base model | SraVaani-1.0 (ARTPARK, IISc), Hugging Face revision `a7254684e699e464fb70d10ad301e28fa0330cad`, MIT licence |
| Licence of sv1_D | proprietary to Runamarga ([LICENSE](LICENSE)); the MIT notice of SraVaani-1.0 is kept in [NOTICE](NOTICE) |
| Version | trained 2026-11-10, released 2026-11-13 as STT v1 (git tag `stt-v1.0`) |
| File | `models/finetuned/sv1_D.nemo`, 1.7 GB, not in git |
| sha256 | `4813b92da6860809f51f7a4606ee37b1f983ed7c1cb92fd8efcdb26cfae5203d` |
| Status | in service; **does not pass the evaluation gate** (see [Evaluation](#evaluation)) |

### Architecture

SraVaani-1.0 ships as a TorchScript export. `scripts/train/rebuild_sravaani1_nemo.py` rebuilt it as a trainable NeMo
`EncDecRNNTBPEModel` with identical outputs (checked 2026-11-04: every fp32 transcript identical to the export).

| Part | Configuration |
|---|---|
| Features | 16 kHz, 128 mel bands, 25 ms window every 10 ms, per-feature normalisation |
| Encoder | FastConformer-style Conformer: 17 layers, d_model 1024, 8 heads, feed-forward 4096, conv kernel 9, depthwise-striding subsampling ×8, relative positions, full context (not streaming) |
| Prediction network | 1 LSTM layer, 640 |
| Joint | 640, ReLU; 5,000 tokens + blank + 5 durations (TDT, durations 0–4) |
| Tokenizer | SentencePiece BPE, 5,000 pieces, Kannada and Latin |
| CTC head | none |
| Parameters | 443.6 M (61.17 M trained in sv1_D, 382.45 M frozen) |

### Inference settings

Greedy TDT decoding with NeMo's CUDA-graph decoder, fp32, no language model, no word boosting. About 2.0 GB of GPU
memory. fp16 was rejected because each new input length cost about 650 ms on the RTX 3050
([adr/0007](docs/adr/0007-fp32-inference.md)). Software: NVIDIA NeMo 3.0.0, PyTorch 2.9.1, CUDA 12.8.

## Uses

### Intended use

The customer's side of Runamarga's own loan-qualification calls, over 8 kHz telephone audio, in Kanglish or English, as
input to the dialogue component. It runs inside the STT service (`src/kanglish_stt/service/`), behind the endpointer and
the loudness gate, and is followed by post-processing (place names, the amount-unit safety net, back-transliteration).
The dialogue component confirms key values (amounts) with the caller; the model's output alone decides nothing.

### Out-of-scope use

- Other languages. Hindi, Tamil and others come out as wrong Kannada or English text; the call is handed to a person.
- Long-form transcription, subtitles, legal or medical records.
- Identifying or verifying speakers.
- Decisions about a person without a human in the loop.
- Audio recorded without the speaker's consent.
- Streaming with partial results: the encoder needs the whole turn (up to 8 s).

## Training data

2,034 clips, 1.909 h after the 8 s cap and the 3-copies-per-sentence cap (2,118 before):

| Source | Hours | What |
|---|---|---|
| `q4_verified` | 0.958 | role-play recordings, batch Q4, two training speakers, labels verified against sv1_A |
| `script+draft` | 0.236 | earlier role-play recordings, script line matched to a model draft |
| `matched_transcript` | 0.196 | earlier role-play recordings with matched human transcripts |
| `indicvoices_kn` | 0.470 | IndicVoices Kannada (AI4Bharat, CC BY 4.0), 580 speakers, at most 20 clips each |
| `noise_empty` | 0.049 | 33 synthetic clips with an empty label: hold music, noise, hum, line tones, clicks |

30% of the Kanglish clips (451) were replaced by a noisy copy (pink noise or IndicVoices babble, SNR 5–15 dB). 72% of the
training labels contain Latin script. Full datasheet: [DATASET_CARD.md](DATASET_CARD.md).

## Training procedure

Recipe `configs/finetune/sv1_D.yaml`, script `scripts/train/finetune_nemo.py`, full method in
[docs/FINE_TUNING.md](docs/FINE_TUNING.md).

| | |
|---|---|
| Trained | top 2 encoder layers, prediction network, joint; everything else frozen (frozen BatchNorm held in eval mode) |
| Optimiser | AdamW, LR 5e-5, warm-up 100 steps, minimum LR 1e-6, weight decay 1e-3, gradient clip 1.0 |
| Batch | 2 × 16 accumulation = 32 |
| Precision | fp16-mixed |
| Augmentation | SpecAugment: 2 frequency masks (width 27), 2 time masks (width 0.05); the noisy copies above |
| Selection | mean WER of two dev sets, once per epoch; early stop after 4 epochs without gain |
| Run | 18 epochs, best at epoch 12, step 832 (dev mean WER 0.261, from 0.78 / 0.62 before training) |
| Hardware | one NVIDIA GeForce RTX 3050, 6 GB; 63.5 minutes; peak 4,555 MiB allocated, 5,392 MiB reserved |
| Seed | 20261110 |

The leakage guard ran first and compared 2,858 training and dev entries against 5 locked sets, 24,501 benchmark audio hashes
and 9,307 audio hashes of held-out speakers: no overlap.

## Evaluation

### Testing data

| Set | Clips | What |
|---|---|---|
| `test_new_speakers` | 1,051 | two speakers never in training or dev, 1.05 h (one of them 1.00 h) |
| `test_v2_meta` / `test_v2_script` | 203 / 138 | seen speakers; references independent of any model / from the script |
| `dev_natural_kn` | 584 | natural Kannada from IndicVoices speakers not used in training |
| `bench_noisy_v1` | 100 base clips | held-out clips with 8 noise types at 4 SNRs, codecs, gain, pitch, dropouts |
| Kathbath, FLEURS | Kannada test parts | public benchmarks, evaluation only |
| Vaani English | 150 fixed clips | forgetting check, model only |

All our sets are 8 kHz telephone copies run through the whole streaming pipeline, as in the service.

### Metrics

MER (match error rate) on our Kanglish sets, because their references follow a script and the two scripts make WER
fragile; CER; slot accuracy per slot type; WER on the public benchmarks with their own normalisation; latency from the end
of speech.

### Results

Gate v2, 2026-11-13 (`experiments/gate_report_2026-11-13.md`), unless marked.

| Measure | sv1_D | Untouched SraVaani-1.0 |
|---|---|---|
| `test_new_speakers` MER / CER | 8.5% / 4.0% | – |
| English words in Latin script, new speakers | 97.0% | – |
| `test_v2_meta` / `test_v2_script` MER | 13.8% / 12.5% | – |
| Amount slot, `test_v2_meta` / new speakers (target 98%) | 88.5% / 93.2% | – |
| Want / don't want, new speakers / meta / script | 99.5 / 100 / 100% | – |
| Places, new speakers / meta / script | 93.0 / 95.5 / 100% | – |
| `dev_natural_kn` word accuracy / MER | 54.4% / 49.3% | – |
| Kathbath known / unknown, 8 kHz WER | 29.83 / 28.47 | 27.04 / 26.62 |
| FLEURS, 8 kHz WER | 31.36 | 27.69 |
| Vaani English WER, model only | 15.8% | – |
| Hallucination on silence, noise, hold music | 0% | – |
| Model latency p90, 2 warm streams | 56 ms | – |

Benchmark, bench run 28 (whole service, one real-time stream):

| Condition | WER |
|---|---|
| Clean | 9.63% |
| Noisy (8 noises × 4 SNRs) | 35.96% |
| Background speech: TV, chatter, cafe | 54.4% |
| High / low voices (pitch-shifted) | 18.7% / 25.4% |
| STT latency p90, end of speech to text | 129 ms |

The untouched model column is empty where its output is not comparable: it writes English loan words in Kannada script.

### Why sv1_D is in service although it fails the gate

It is 2–4 points behind its base on Kathbath and FLEURS and misses the amount target, but it forgets the least English of
all our fine-tunes (Vaani English 15.8% against 21.0–24.1%), and the owner's real-voice tests favoured it. The comparison
with the other candidates is in [adr/0001](docs/adr/0001-single-model-sv1_D.md).

## Bias, risks and limitations

- **Only role-play recordings so far.** Real calls are untested; real speech is less regular and noisier.
- **Few voices.** The held-out set has two speakers, but 1.00 of its 1.05 h is one male speaker (`spk04`); the female
  speaker (`spk03`) has 0.04 h. The "new speakers" numbers are therefore close to one voice. Training has two Q4 speakers
  plus the earlier batches and IndicVoices. Results may not hold for other ages, accents, handsets or networks.
- **High and low voices differ:** 18.7% and 25.4% WER on pitch-shifted copies against 9.63% clean.
- **English "crore" and "turnover" never occur in the training labels.** A safety net turns "two crows" / "two cross" into
  "two crores" right after a number, and nothing more.
- **Casual Kannada is weak** (54.4% word accuracy).
- **Background speech** (54.4% WER) is the weakest condition; the loudness gate removes only turns made of background alone.
- **Wrong amounts and missed refusals harm the caller.** The dialogue component confirms amounts and treats an unclear "no"
  as a refusal. Do not use the model's text without such checks.

### Recommendations

Confirm every value that matters in the call. Measure on real calls (with consent) before trusting these numbers. Retrain
only with the rules in [docs/STT_LESSONS.md](docs/STT_LESSONS.md): select on English too, keep the Kannada-only share small.

## How to use

The model runs inside the STT service; there is no separate inference script.

```powershell
.venv\Scripts\python.exe -X utf8 scripts\run\serve_stt.py
# then stream 8 kHz PCM16 to ws://127.0.0.1:8091/v1/stream, or:
curl.exe -s -X POST "http://127.0.0.1:8091/v1/transcribe" -H "Content-Type: application/octet-stream" --data-binary "@clip_8k.wav"
```

Protocol: [docs/STT_API.md](docs/STT_API.md). Settings: `configs/service.yaml` (`model: sv1_D`, `dtype: float32`).

## Citation

Cite the base model and the methods it is built on; full list in [CITATIONS.bib](CITATIONS.bib) and
[CITATION.cff](CITATION.cff).

```bibtex
@misc{runamarga_sv1d_2026,
  title        = {sv1\_D: a Kannada-English telephone speech recognition fine-tune of SraVaani-1.0},
  author       = {{Runamarga STT team}},
  year         = {2026},
  note         = {Model card MODEL\_CARD\_sv1\_D.md, git tag stt-v1.0}
}
```

The SraVaani-1.0 entry in [CITATIONS.bib](CITATIONS.bib) gives its arXiv number (2608.08235).
