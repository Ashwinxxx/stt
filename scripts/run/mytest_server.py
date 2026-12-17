"""Local voice test tool: record or upload audio, run STT v1 (sv1_D) and the untouched SraVaani-1.0 reference side
by side, with latency, quality and reference-check tags. A test tool, not the final API.

    .venv\\Scripts\\python.exe scripts\\run\\mytest_server.py [--sv1-finetuned a.nemo ...]   then open http://127.0.0.1:8090

- Every model runs in this process (.venv, NeMo) and loads once at start-up. Default cards: the service's model
  (configs/service.yaml) and the untouched SraVaani-1.0 (models/sravaani1_nemo, NeMo fp32) as the reference.
- Every test is saved in data/my_tests/ (git-ignored): the original upload/recording, the 16 kHz wav the models heard,
  and <stamp>_result.json with every tag below (plus the reference and scores once given). /results.csv exports all.
  data/my_tests is never part of train/dev/test (manifests come only from data/raw; a test checks this) and is never
  used for training.
- "Phone quality": original -> 8 kHz -> 16 kHz (the telephone copy the brief trains on); otherwise original -> 16 kHz.
- Cards: raw text, text after clean-up (script filter, domain_terms.yaml spellings, Kannada-script English -> Latin;
  for the untouched SraVaani-1.0 also the learned back-conversion list), and "+ back-translit" cards (raw output
  through back-transliteration, the gate's back-transliteration). A draft the training clean-up would
  reject is still shown cleaned, with the rejection reasons in a badge.
- Latency tags: audio length; preprocessing (decode + resample, shared by all cards); model time split into features /
  encoder / decode (GPU-synced); clean-up time; total and real-time factor (total / audio length); COLD = the first
  time this model sees this exact input length since start-up (CUDA specialises on shapes, so a cold
  run can include one-time compilation; press Transcribe again for the warm number); device, precision, peak GPU
  memory of the model's process during the request (+ what the request added on top of the resident weights).
- Quality tags: average word confidence (max-prob of each emitted token, min over the word's tokens; words under
  LOW_CONF underlined orange), script mix of the final text (% of letters), words converted, rejection reasons.
- Reference check: "What I actually said" scores each card's final text with kanglish_stt.scoring (CER, WER,
  English-in-Latin, CER names-either-script) and shows a word diff on the normalised words.
"""
import argparse
import csv
import difflib
import io
import json
import re
import subprocess
import sys
import threading
import time
import unicodedata
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _d in ("run", "bench", "data", "train", "ops", "tools"):   # scripts import each other across folders
    sys.path.insert(0, str(ROOT / "scripts" / _d))
sys.path.insert(0, str(ROOT / "src"))
import network_audit  # noqa: E402,F401

import uvicorn  # noqa: E402
from fastapi import FastAPI, HTTPException, Request  # noqa: E402
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response  # noqa: E402

from kanglish_stt.audio import load_mono, save_wav16, to_clean16k, to_tel8k_16k, warm_up  # noqa: E402
from kanglish_stt.cleanup import clean, inspect_words  # noqa: E402
from kanglish_stt.placefix import correct as place_correct  # noqa: E402
from kanglish_stt.unitfix import fix_units  # noqa: E402
from kanglish_stt.vad import split as vad_split  # noqa: E402

HOST, PORT = "127.0.0.1", 8090
OUT = ROOT / "data" / "my_tests"
MAX_SECONDS = 120
LOW_CONF = 0.6
STAMP = re.compile(r"\d{8}_\d{6}_\d{3}")
ALLOWED = {".wav", ".m4a", ".mp3", ".ogg", ".opus", ".oga", ".webm", ".mp4", ".aac", ".flac", ".3gp", ".amr"}
CSP = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; "
       "media-src 'self' blob:; img-src 'self' data:; base-uri 'none'; form-action 'none'")


def with_conf(tokens: list[dict], conf: list | None) -> list[dict]:
    """Word confidence onto display tokens (one token per word, same order); left out if the counts differ."""
    if conf and len(conf) == len(tokens):
        for t, c in zip(tokens, conf):
            t["conf"] = c
            t["low"] = c < LOW_CONF
    return tokens


def cleaned(text: str, extra: dict | None = None, conf: list | None = None) -> dict:
    """status/reasons = what training clean-up decides; tokens = cleaned text shown anyway (rejection only matters for
    training labels, not for this view), with problem words flagged for highlighting."""
    c = clean(text, extra_map=extra)
    tokens = inspect_words(text, extra_map=extra)
    return {"status": c.status, "reasons": c.reasons, "fixes": sum(t["changed"] for t in tokens),
            "text": " ".join(t["w"] for t in tokens), "tokens": with_conf(tokens, conf),
            "raw_tokens": with_conf(inspect_words(text, convert=False), conf)}


def back_transliterated(text: str, bt, conf: list | None = None) -> dict:
    """Same shape as cleaned(): back-transliteration output, converted words marked, problem words flagged."""
    out, n = bt.convert(text)
    raw_words, out_words = text.split(), out.split()
    tokens = inspect_words(out, convert=False)
    if len(raw_words) == len(out_words):
        for t, a, b in zip(tokens, raw_words, out_words):
            t["changed"] = a != b
    c = clean(out)
    return {"status": c.status, "reasons": c.reasons, "fixes": n, "text": out, "tokens": with_conf(tokens, conf),
            "raw_tokens": with_conf(inspect_words(text, convert=False), conf)}


def script_mix(text: str) -> dict:
    """% of letters (combining signs included) in Kannada, Latin and any other script."""
    n = {"kannada": 0, "latin": 0, "other": 0}
    for ch in unicodedata.normalize("NFC", text or ""):
        if "ಀ" <= ch <= "೿":
            n["kannada"] += 1
        elif ch.isascii() and ch.isalpha():
            n["latin"] += 1
        elif ch.isalpha() or unicodedata.category(ch) in ("Mn", "Mc"):
            n["other"] += 1
    total = sum(n.values())
    return {k: round(100 * v / total, 1) if total else 0.0 for k, v in n.items()}


def word_diff(ref: str, hyp: str) -> list[dict]:
    """Word diff on the scorer's normalised words. op: same | miss (in what was said, not in the output) |
    extra (in the output, not said) | script (same word, other script/spelling: comparable() keys equal)."""
    from kanglish_stt.scoring import normalise
    from kanglish_stt.translit import comparable

    rw, hw = normalise(ref).split(), normalise(hyp).split()
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, rw, hw, autojunk=False).get_opcodes():
        if op == "equal":
            out += [{"w": w, "op": "same"} for w in rw[i1:i2]]
            continue
        rs, hs = rw[i1:i2], hw[j1:j2]
        for k in range(max(len(rs), len(hs))):
            r, h = (rs[k] if k < len(rs) else None), (hs[k] if k < len(hs) else None)
            if r and h and comparable(r) == comparable(h):
                out.append({"w": h, "op": "script", "ref": r})
                continue
            if r:
                out.append({"w": r, "op": "miss"})
            if h:
                out.append({"w": h, "op": "extra"})
    return out


def score_card(ref: str, hyp: str) -> dict:
    from kanglish_stt.scoring import aggregate, score_pair

    a = aggregate([score_pair(ref, hyp)])
    return {"cer": a["cer"], "wer": a["wer_approx_vs_formal_script"], "english_latin": a["english_word_accuracy_latin"],
            "english_words_in_ref": a["english_words_in_refs"], "cer_names_either_script": a["cer_names_either_script"],
            "diff": word_diff(ref, hyp)}


def quality(card: dict, conf: list | None) -> dict:
    c = card["cleaned"]
    return {"avg_confidence": round(sum(conf) / len(conf), 4) if conf else None,
            "low_confidence_words": [t["w"] for t in c["tokens"] if t.get("low")],
            "script_mix": script_mix(c["text"]), "script_mix_raw": script_mix(card["raw"]),
            "converted_words": c["fixes"]}


CSV_COLUMNS = ["stamp", "file", "audio_seconds", "phone_quality", "card", "model", "device", "precision", "cold",
               "decode_ms", "preprocess_ms", "vad_ms", "utterances", "worst_utterance_ms", "model_ms", "features_ms", "encoder_ms", "decode_ms", "other_ms", "cleanup_ms",
               "total_ms", "rtf", "peak_gpu_mib", "request_gpu_mib", "avg_confidence", "low_confidence_words",
               "kannada_pct", "latin_pct", "other_pct", "converted_words", "status", "reasons", "reference", "cer",
               "wer", "english_latin", "cer_names_either_script", "real_speech_approved", "speaker", "raw", "final"]


def csv_rows(result: dict) -> list[dict]:
    rows = []
    for key in result.get("order", []):
        c = result[key]
        lat, q, s = c["latency"], c["quality"], c.get("scores") or {}
        st = lat["stage_ms"]
        rows.append({
            "stamp": result["stamp"], "file": result["file"], "audio_seconds": result["input_seconds"],
            "phone_quality": result["phone_quality"], "card": c["title"], "model": c["model"],
            "device": lat["device"], "precision": lat["precision"], "cold": lat["cold"],
            "decode_ms": lat.get("decode_ms"), "preprocess_ms": lat["preprocess_ms"], "vad_ms": lat.get("vad_ms"),
            "utterances": len(lat.get("utterances") or []) or 1, "worst_utterance_ms": lat.get("worst_utterance_ms"),
            "model_ms": lat["model_ms"], "features_ms": st.get("features"),
            "encoder_ms": st.get("encoder"), "decode_ms": st.get("decode"), "other_ms": st.get("other"),
            "cleanup_ms": lat["cleanup_ms"], "total_ms": lat["total_ms"], "rtf": lat["rtf"],
            "peak_gpu_mib": lat["peak_gpu_mib"], "request_gpu_mib": lat["request_gpu_mib"],
            "avg_confidence": q["avg_confidence"], "low_confidence_words": " ".join(q["low_confidence_words"]),
            "kannada_pct": q["script_mix"]["kannada"], "latin_pct": q["script_mix"]["latin"],
            "other_pct": q["script_mix"]["other"], "converted_words": q["converted_words"],
            "status": c["cleaned"]["status"], "reasons": " ".join(c["cleaned"]["reasons"]),
            "reference": result.get("reference", ""), "cer": s.get("cer"), "wer": s.get("wer"),
            "english_latin": s.get("english_latin"), "cer_names_either_script": s.get("cer_names_either_script"),
            "real_speech_approved": (result.get("real_speech") or {}).get("approved", False),
            "speaker": (result.get("real_speech") or {}).get("speaker", ""),
            "raw": c["raw"], "final": c["cleaned"]["text"]})
    return rows


def dataset_index() -> tuple[dict, dict]:
    """Every project recording (data/raw, via the audit) -> where it is used: train / dev / test / golden, or
    "project recordings" if in no split. Two indexes: lower-case file name, and decoded-audio sha256 (catches a renamed
    copy). Used to warn when an upload may have been trained or tested on, and to refuse approving it."""
    from kanglish_stt.manifest import read_manifest
    from kanglish_stt.split_guard import AUDIT, audio_hash_index

    use = {}
    for split in ("train", "dev", "test"):
        f = ROOT / f"data/work/manifests/v2/{split}_clean.jsonl"
        if f.exists():
            for e in read_manifest(f):
                use.setdefault(e["source_file"], set()).add(split)
    golden = ROOT / "tests/golden/golden.jsonl"
    golden_names = {json.loads(l)["source_file"].lower() for l in open(golden, encoding="utf-8")
                    if l.strip()} if golden.exists() else set()
    by_name, by_hash = {}, {}
    for path, h in audio_hash_index(ROOT / AUDIT).items():
        name = path.split("/")[-1].lower()
        where = set(use.get(path, set())) | ({"golden"} if name in golden_names else set())
        where = where or {"project recordings"}
        by_name.setdefault(name, set()).update(where)
        by_hash.setdefault(h, set()).update(where)
    return by_name, by_hash


def build_app(sv1_finetuned: list[Path] | None = None) -> FastAPI:
    OUT.mkdir(parents=True, exist_ok=True)
    warm_up()  # PyAV's first import took 7.7 s inside a request's "prep" before this
    from kanglish_stt.models.sravaani1_nemo import SraVaani1Nemo
    print("loading untouched SraVaani-1.0 (NeMo, fp32) ...", flush=True)
    sv1 = SraVaani1Nemo(ROOT / "models/sravaani1_nemo/sravaani1_fp32.nemo", name="sravaani1", dtype="float32")
    svf = {}  # label -> fine-tuned SraVaani-1.0 (NeMo, this process), e.g. sv1_D.nemo -> D
    for nemo in sv1_finetuned or []:
        label = nemo.stem.replace("sv1_", "")
        print(f"loading fine-tuned SraVaani-1.0 {label} ({nemo.name}, NeMo, fp32) ...", flush=True)
        # fp32: in fp16 every new input length costs ~650 ms (cuDNN kernel set-up), fp32 stays ~45 ms (2026-11-05)
        svf[label] = SraVaani1Nemo(nemo, name=nemo.stem, dtype="float32")
    print("indexing project recordings (train / dev / test / golden) ...", flush=True)
    by_name, by_hash = dataset_index()
    bc_path = ROOT / "data/work/labels/backconvert.json"
    backconvert = json.loads(bc_path.read_text(encoding="utf-8")) if bc_path.exists() else {}
    from kanglish_stt.backtranslit import BackTransliterator
    bt = BackTransliterator.from_config()  # tuned on train/dev (configs/backtranslit.yaml); reference models
    # main model (writes English in Latin): + natural Kannada guard (IndicVoices words), so ಹಾಂ / ಒಂದ್ stay Kannada
    bt_main = BackTransliterator.from_config(natural_kannada=True)
    seen = {"sravaani1": set(), **{k: set() for k in svf}}  # lengths seen (COLD/WARM)
    print("warming up (the first few input lengths) ...", flush=True)
    import numpy as np
    for secs in (1.0, 2.0, 4.0, 8.0):
        noise = (0.01 * np.random.default_rng(0).standard_normal(int(16000 * secs))).astype(np.float32)
        sv1.transcribe_detailed(noise)
        for m in svf.values():
            m.transcribe_detailed(noise)
        for s in seen.values():
            s.add(len(noise))
    names = f"{sv1.name} {sv1.version}"
    for label, m in svf.items():
        names += f" | sv1 {label}: {m.name} {m.version}"
    print(f"ready: {names} | back-conversion {len(backconvert)} words", flush=True)

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def csp(request, call_next):
        resp = await call_next(request)
        resp.headers["Content-Security-Policy"] = CSP
        resp.headers["X-Content-Type-Options"] = "nosniff"
        return resp

    @app.get("/", response_class=HTMLResponse)
    def page():
        return PAGE

    def utterance_card(title: str, model: str, runs: list, view, segs: list, shared: dict, device: str,
                       precision: str, shared_with: str | None = None) -> dict:
        """One card from per-utterance runs [(raw text, details, cold)]: view (clean-up / back-translit) applied to
        each utterance, texts joined, latency per utterance and in total."""
        parts, utt_rows = [], []
        total_samples = sum(b - a for a, b in segs) or 1
        for (raw, d, cold), (a, b) in zip(runs, segs):
            conf = d.get("word_confidence")
            t0 = time.perf_counter()
            parts.append(view(raw, conf))
            cleanup_s = time.perf_counter() - t0
            secs = (b - a) / 16000
            prep_share = shared["prep_ms"] * (b - a) / total_samples  # resampling is linear in length
            model_ms = 1000 * (d.get("model_seconds") or 0)
            total = prep_share + model_ms + 1000 * cleanup_s
            utt_rows.append({"start": round(a / 16000, 2), "end": round(b / 16000, 2), "seconds": round(secs, 2),
                             "prep_ms": round(prep_share, 1), "model_ms": round(model_ms, 1),
                             "cleanup_ms": round(1000 * cleanup_s, 1), "total_ms": round(total, 1),
                             "rtf": round(total / 1000 / secs, 3) if secs else None, "cold": cold,
                             "stage_ms": {k: round(1000 * v, 1) for k, v in (d.get("stage_seconds") or {}).items()},
                             "error": d.get("error")})
        tokens, raw_tokens, breaks, raw_breaks = [], [], [], []
        for p in parts:
            breaks.append(len(tokens))
            raw_breaks.append(len(raw_tokens))
            tokens += p["tokens"]
            raw_tokens += p["raw_tokens"]
        status = "rejected" if any(p["status"] == "rejected" for p in parts) else (parts[0]["status"] if parts else "ok")
        c = {"status": status, "reasons": sorted({r for p in parts for r in p["reasons"]}),
             "fixes": sum(p["fixes"] for p in parts), "text": " ".join(p["text"] for p in parts if p["text"]),
             "tokens": tokens, "raw_tokens": raw_tokens, "breaks": breaks, "raw_breaks": raw_breaks}
        stage = {}
        for u in utt_rows:
            for k, v in u["stage_ms"].items():
                stage[k] = round(stage.get(k, 0) + v, 1)
        model_ms = round(sum(u["model_ms"] for u in utt_rows), 1)
        cleanup_ms = round(sum(u["cleanup_ms"] for u in utt_rows), 1)
        total = round(shared["prep_ms"] + shared["vad_ms"] + model_ms + cleanup_ms, 1)
        audio_s = shared["audio_seconds"]
        conf_all = [x for _, d, _ in runs for x in (d.get("word_confidence") or [])]
        conf_ok = bool(conf_all) and all(d.get("word_confidence") is not None for _, d, _ in runs)
        lat = {"audio_seconds": audio_s, "decode_ms": shared["decode_ms"], "preprocess_ms": shared["prep_ms"],
               "vad_ms": shared["vad_ms"], "utterances": utt_rows, "model_ms": model_ms, "stage_ms": stage,
               "cleanup_ms": cleanup_ms, "total_ms": total,
               "rtf": round(total / 1000 / audio_s, 3) if audio_s else None,
               "worst_utterance_ms": max((u["total_ms"] for u in utt_rows), default=None),
               "cold": any(u["cold"] for u in utt_rows), "device": device, "precision": precision,
               "peak_gpu_mib": max((d.get("peak_gpu_mib") or 0 for _, d, _ in runs), default=None),
               "request_gpu_mib": max((d.get("request_gpu_mib") or 0 for _, d, _ in runs), default=None),
               "model_time_shared_with": shared_with}
        errors = [d.get("error") for _, d, _ in runs if d.get("error")]
        out = {"title": title, "model": model, "raw": " ".join(r for r, _, _ in runs if r),
               "error": errors[0] if errors else None, "cleaned": c,
               "word_confidence": conf_all if conf_ok else None, "latency": lat}
        out["quality"] = quality(out, conf_all if conf_ok else None)
        return out

    @app.post("/transcribe")
    async def transcribe(request: Request, filename: str = "recording.webm", phone: int = 0):
        ext = Path(filename).suffix.lower() or ".webm"
        if ext not in ALLOWED:
            raise HTTPException(400, f"unsupported file type {ext}")
        body = await request.body()
        if not body:
            raise HTTPException(400, "empty upload")
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
        original = OUT / f"{stamp}_original{ext}"
        original.write_bytes(body)
        overlap = {}  # is this upload one of the project's recordings? (may have been trained / tested on)
        name_hit = by_name.get(Path(filename).name.lower())
        if name_hit:
            overlap["name"] = sorted(name_hit)
        try:
            from audit_batch import audio_hash
            audio_hit = by_hash.get(audio_hash(original))
            if audio_hit:
                overlap["audio"] = sorted(audio_hit)
        except Exception:  # noqa: BLE001  (undecodable files are reported by the decoder below)
            pass
        t0 = time.perf_counter()
        try:
            samples, sr = load_mono(original)
        except Exception as e:  # noqa: BLE001
            raise HTTPException(400, f"could not decode audio: {type(e).__name__}")
        t1 = time.perf_counter()  # decoding the uploaded file: a test-tool cost (a call streams PCM), shown apart
        seconds = len(samples) / sr if sr else 0
        if seconds > MAX_SECONDS:
            raise HTTPException(400, f"audio is {seconds:.0f} s; this test tool takes up to {MAX_SECONDS} s")
        audio16 = to_tel8k_16k(samples, sr) if phone else to_clean16k(samples, sr)
        t2 = time.perf_counter()
        segs = vad_split(audio16) or [(0, len(audio16))]
        t3 = time.perf_counter()
        shared = {"decode_ms": round(1000 * (t1 - t0), 1), "prep_ms": round(1000 * (t2 - t1), 1),
                  "vad_ms": round(1000 * (t3 - t2), 1), "audio_seconds": round(seconds, 2)}
        wav = OUT / f"{stamp}_{'phone8k' if phone else 'original'}_16k.wav"
        save_wav16(wav, audio16)
        def is_cold(key, n):
            cold = n not in seen[key]
            seen[key].add(n)
            return cold

        def run_local(key, m):
            out = []
            for a, b in segs:
                text, d = m.transcribe_detailed(audio16[a:b])
                out.append((text, d, is_cold(key, b - a)))
            return out

        sv1_runs = run_local("sravaani1", sv1)
        svf_runs = {label: run_local(label, m) for label, m in svf.items()}
        sv1_d = sv1_runs[0][1]
        sv1_m = f"{sv1.name} {sv1.version}"
        cards = {}
        for label, runs in svf_runs.items():  # the main model first: + back-translit (names it left in Kannada script)
            m = svf[label]                    # + place-name post-correction (configs/place_names.yaml)
            cards[f"sv1_{label}"] = utterance_card(f"SraVaani-1.0 fine-tuned {label} + back-translit",
                                                   f"{m.name} {m.version} + back-transliteration + place names + amount "
                                                   f"units",
                                                   runs,
                                                   lambda t, c: back_transliterated(fix_units(place_correct(t)[0])[0],
                                                                                    bt_main, c), segs,
                                                   shared, m.device, runs[0][1]["precision"])
        cards |= {
            # the untouched 1.0 writes English in Kannada script, so the learned back-conversion list applies
            "sravaani1": utterance_card("SraVaani-1.0", sv1_m, sv1_runs, lambda t, c: cleaned(t, backconvert, c),
                                        segs, shared, sv1_d["device"], sv1_d["precision"]),
            "sravaani1_bt": utterance_card("SraVaani-1.0 + back-translit", f"{sv1_m} + back-transliteration",
                                           sv1_runs, lambda t, c: back_transliterated(t, bt, c), segs, shared,
                                           sv1_d["device"], sv1_d["precision"], shared_with="SraVaani-1.0"),
        }
        result = {"stamp": stamp, "file": wav.name, "input_seconds": round(seconds, 2), "input_sample_rate": sr,
                  "phone_quality": bool(phone),
                  "utterances": [[round(a / 16000, 2), round(b / 16000, 2)] for a, b in segs],
                  "order": list(cards), **cards,
                  "network_attempts": len(network_audit.attempts), "low_conf_threshold": LOW_CONF,
                  "upload_name": Path(filename).name, "dataset_overlap": overlap}
        (OUT / f"{stamp}_result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
        return JSONResponse(result)

    def load_result(stamp: str) -> dict:
        p = OUT / f"{stamp}_result.json"
        if not STAMP.fullmatch(stamp) or not p.exists():
            raise HTTPException(404)
        return json.loads(p.read_text(encoding="utf-8"))

    @app.get("/result/{stamp}")
    def get_result(stamp: str):
        return JSONResponse(load_result(stamp))

    @app.post("/score/{stamp}")
    async def score(stamp: str, request: Request):
        result = load_result(stamp)
        body = await request.json()
        ref = unicodedata.normalize("NFC", body.get("reference", "")).strip()
        if len(ref) > 2000:
            raise HTTPException(400, "reference too long")
        result["reference"] = ref
        if "approve" in body:  # real-speech test set: only clips approved here (with a reference) can be added
            speaker = str(body.get("speaker") or "me").strip()
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", speaker):
                raise HTTPException(400, "speaker: letters, digits, _ or - (up to 40)")
            if body["approve"] and result.get("dataset_overlap"):
                raise HTTPException(400, "this clip matches a project recording (" + ", ".join(
                    sorted({w for v in result["dataset_overlap"].values() for w in v})) + "): it may have been trained "
                    "or tested on, so it can't go in the real-speech test set")
            approved = bool(body["approve"]) and bool(ref)
            result["real_speech"] = {"approved": approved, "speaker": speaker,
                                     "at": datetime.now().isoformat(timespec="seconds")}
        for key in result.get("order", []):
            result[key]["scores"] = score_card(ref, result[key]["cleaned"]["text"]) if ref else None
        (OUT / f"{stamp}_result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
        return JSONResponse(result)

    @app.get("/results.csv")
    def results_csv():
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=CSV_COLUMNS)
        w.writeheader()
        for p in sorted(OUT.glob("*_result.json")):
            r = json.loads(p.read_text(encoding="utf-8"))
            if "order" in r:  # results from before the tags were added have no latency/quality blocks
                w.writerows(csv_rows(r))
        return Response("﻿" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": 'attachment; filename="my_tests_results.csv"'})

    @app.get("/audio/{name}")
    def audio(name: str):
        if not re.fullmatch(r"\d{8}_\d{6}_\d{3}_(phone8k|original)_16k\.wav", name) or not (OUT / name).exists():
            raise HTTPException(404)
        return FileResponse(OUT / name, media_type="audio/wav")

    return app


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Kanglish voice test</title>
<style>
 :root{--bg:#fafaf8;--fg:#1d1d1b;--muted:#6b6b66;--card:#fff;--line:#e3e2dc;--accent:#1f5fbf;--warn:#a5531a;
  --red:#c62828;--redbg:#fde3e1;--warnbg:#fbeee2;--orange:#d9730d;--chip:#f1f0eb;--good:#2e7d32;--goodbg:#e3f1e4;--grey:#8a8983;
  --time:#1d4f91;--timebg:#e3edf9;--speed:#0d3c78;--speedbg:#c9dcf5;--hw:#5b3a8c;--hwbg:#eee6f8;
  --mix:#0b6b62;--mixbg:#dff3f0;--conv:#7a5a00;--convbg:#fbf1cc;--score:#8a2c5c;--scorebg:#f8e4ee}
 @media (prefers-color-scheme:dark){:root{--bg:#161615;--fg:#ecebe6;--muted:#a3a29b;--card:#1f1f1d;--line:#34332f;
  --accent:#7aa7ec;--warn:#e0a06a;--red:#ff8a80;--redbg:#4a1f1c;--warnbg:#3d2b1c;--orange:#f0a050;--chip:#2a2a27;
  --good:#81c784;--goodbg:#1f3321;--grey:#8f8e87;
  --time:#9cc2f2;--timebg:#1c2a3d;--speed:#c4dbfa;--speedbg:#24395a;--hw:#c7a8f0;--hwbg:#2c2240;
  --mix:#7fd6cb;--mixbg:#163330;--conv:#ecd27a;--convbg:#3a3116;--score:#f2a3c8;--scorebg:#3d1e2e}}
 *{box-sizing:border-box} body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,sans-serif}
 main{max-width:1500px;margin:0 auto;padding:16px}
 h1{font-size:20px;margin:8px 0 4px} p.note{color:var(--muted);margin:0 0 16px}
 .bar{display:flex;flex-wrap:wrap;gap:10px;align-items:center;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px}
 button,a.btn{font:inherit;padding:8px 14px;border-radius:8px;border:1px solid var(--line);background:var(--card);color:var(--fg);cursor:pointer;text-decoration:none}
 button.primary{background:var(--accent);border-color:var(--accent);color:#fff} button:disabled{opacity:.5;cursor:default}
 #rec.on{background:#c62828;border-color:#c62828;color:#fff}
 .mic{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-top:8px;font-size:13px;color:var(--muted)}
 .meter{width:220px;height:12px;border-radius:6px;background:var(--chip);overflow:hidden;border:1px solid var(--line)}
 .meter>div{height:100%;width:0;background:var(--good);transition:width .05s linear}
 .meter.loud>div{background:var(--warn)} #micwarn{color:var(--warn);font-weight:600}
 label{display:flex;gap:6px;align-items:center} #status{color:var(--muted);flex:1 1 200px}
 .refrow{display:flex;gap:10px;align-items:flex-start;margin-top:10px;flex-wrap:wrap}
 .refrow textarea{flex:1 1 400px;min-height:44px;font:16px/1.5 system-ui,sans-serif;padding:8px;border-radius:8px;border:1px solid var(--line);background:var(--card);color:var(--fg)}
 .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px;margin-top:14px}
 .card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px;min-width:0}
 .card h2{font-size:15px;margin:0 0 2px} .meta{color:var(--muted);font-size:12px;margin-bottom:6px;word-break:break-all}
 .k{font-size:12px;color:var(--muted);text-transform:uppercase;letter-spacing:.04em;margin-top:8px}
 .t{font-size:18px;line-height:1.7;word-wrap:break-word;white-space:pre-wrap} .rej{color:var(--warn);font-size:13px}
 .badge{display:inline-block;font-size:12px;padding:1px 8px;border-radius:10px;background:var(--warnbg);color:var(--warn);margin:4px 0}
 .chips{display:flex;flex-wrap:wrap;gap:4px;margin:4px 0}
 .chip{font-size:12px;padding:1px 7px;border-radius:9px;background:var(--chip);color:var(--fg);white-space:nowrap}
 .chip.cold{background:#1565c0;color:#fff} .chip.warm{background:var(--goodbg);color:var(--good)}
 .chip.time{background:var(--timebg);color:var(--time)} .chip.speed{background:var(--speedbg);color:var(--speed)}
 .chip.hw{background:var(--hwbg);color:var(--hw)} .chip.mixc{background:var(--mixbg);color:var(--mix)}
 .chip.conv{background:var(--convbg);color:var(--conv)} .chip.score{background:var(--scorebg);color:var(--score)}
 .chip.ok{background:var(--goodbg);color:var(--good)} .chip.mid{background:var(--warnbg);color:var(--orange)}
 .chip.bad{background:var(--redbg);color:var(--red)}
 .chip b{font-weight:600}
 .mix{background:var(--redbg);color:var(--red);border-radius:3px;padding:0 2px}
 .oth{color:var(--red);text-decoration:underline wavy var(--red);text-underline-offset:3px}
 .chg{border-bottom:2px solid var(--accent)}
 .low{text-decoration:underline solid var(--orange) 3px;text-underline-offset:5px}
 .d-miss{color:var(--red);background:var(--redbg);border-radius:3px;padding:0 2px;text-decoration:line-through}
 .d-extra{color:var(--grey);font-style:italic}
 .d-script{border-bottom:2px dotted var(--accent)}
 .scores{display:flex;flex-wrap:wrap;gap:4px;margin-top:4px}
 .legend{font-size:12px;color:var(--muted);margin-top:10px}
 table.sum{border-collapse:collapse;width:100%;margin-top:14px;background:var(--card);border:1px solid var(--line);border-radius:10px;overflow:hidden;font-size:14px}
 table.sum th,table.sum td{padding:6px 10px;border-bottom:1px solid var(--line);text-align:left;white-space:nowrap}
 table.sum th{font-size:12px;color:var(--muted);text-transform:uppercase;letter-spacing:.04em;font-weight:500}
 table.sum td.num{text-align:right;font-variant-numeric:tabular-nums}
 .sumwrap{overflow-x:auto}
 .win{display:inline-block;font-size:11px;padding:0 7px;border-radius:9px;background:var(--goodbg);color:var(--good);margin-left:6px}
 audio{width:100%;margin-top:12px}
 .sep{color:var(--muted);padding:0 4px} .chip.up{background:transparent;border:1px dashed var(--line);color:var(--muted)}
 details.utt{font-size:12px;margin-top:6px} details.utt summary{cursor:pointer;color:var(--muted)}
 table.utt{border-collapse:collapse;margin-top:4px;font-variant-numeric:tabular-nums} table.utt td,table.utt th{padding:2px 8px;text-align:right;border-bottom:1px solid var(--line)}
 table.utt th{color:var(--muted);font-weight:500}
 .overlap{margin-top:10px;padding:10px 12px;border-radius:8px;background:var(--redbg);color:var(--red);font-weight:600}
 .approve{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-top:8px;font-size:14px}
 .approve input[type=text]{font:inherit;width:9em;padding:4px 6px;border-radius:6px;border:1px solid var(--line);background:var(--card);color:var(--fg)}
</style></head><body><main>
<h1>Kanglish voice test</h1>
<p class="note">Local only (127.0.0.1). Models untouched unless the card says fine-tuned; "+ back-translit" cards run the same raw output through back-transliteration (isolated words only; mostly-English sentences are left as they are). Long recordings are split into utterances by voice activity, like a call; │ marks a split. Every test is saved with its tags in data/my_tests/ and never used for training.</p>
<div class="bar">
 <button id="rec">● Record</button>
 <label>or upload <input id="file" type="file" accept=".wav,.m4a,.mp3,.ogg,.opus,.oga,.webm,.mp4,.aac,.flac,audio/*"></label>
 <label><input id="phone" type="checkbox"> Phone quality (8 kHz)</label>
 <button id="go" class="primary" disabled>Transcribe</button>
 <a class="btn" href="/results.csv" download>Download all results (CSV)</a>
 <span id="status">Record or choose a file.</span>
</div>
<div class="mic">
 <button id="test">🎙 Test mic</button>
 <span>input: <b id="micname">–</b></span>
 <div class="meter" id="meter" title="live input level (peak over the last 50 ms)"><div></div></div>
 <span id="micdb">– dBFS</span>
 <button id="play" disabled>▶ Play back my recording</button>
 <audio id="mine" hidden></audio>
 <span id="micwarn"></span>
</div>
<div class="refrow">
 <textarea id="ref" placeholder="What I actually said (optional): type it in the style guide's form, e.g. gold loan ಬೇಕು sir"></textarea>
 <button id="score" disabled>Check against reference</button>
</div>
<div class="approve">
 <label><input id="approve" type="checkbox"> Approve this clip for the real-speech test set (needs the reference above; test only, never trained on)</label>
 <label>speaker <input id="speaker" type="text" value="me" maxlength="40" title="letters, digits, _ or -; a new pseudonym for each new speaker (e.g. spk2): it goes into the committed lock file, so never a real name"></label>
</div>
<div id="overlap" class="overlap" hidden></div>
<audio id="player" controls hidden></audio>
<div class="sumwrap" id="sum"></div>
<div class="grid" id="out"></div>
<script>
let rec=null, chunks=[], blob=null, name="", cur=null;
const $=id=>document.getElementById(id), st=m=>$("status").textContent=m;
// live input meter (the browser's own mic stream, before any upload): shows which device the browser uses and
// whether it delivers sound. A recording whose peak stays below SILENT_DB is flagged before it is transcribed.
const SILENT_DB=-50; let mon=null, peakRec=-120;
const dbfs=v=>v>0?20*Math.log10(v):-120;
async function meterStart(s){
  meterStop();
  const ctx=new AudioContext(), src=ctx.createMediaStreamSource(s), an=ctx.createAnalyser();
  an.fftSize=2048; src.connect(an); const buf=new Float32Array(an.fftSize);
  const tr=s.getAudioTracks()[0], set=tr.getSettings?tr.getSettings():{};
  $("micname").textContent=(tr.label||"(unnamed device)")+(set.sampleRate?` · ${set.sampleRate} Hz`:"")+(tr.muted?" · MUTED":"");
  mon={ctx,s,raf:0};
  const tick=()=>{an.getFloatTimeDomainData(buf); let p=0; for(const v of buf){const a=Math.abs(v); if(a>p)p=a;}
    const d=dbfs(p); peakRec=Math.max(peakRec,d);
    $("meter").firstChild.style.width=Math.max(0,Math.min(100,(d+60)/60*100))+"%"; $("meter").classList.toggle("loud",d>-3);
    $("micdb").textContent=(d<=-119?"-inf":d.toFixed(0))+" dBFS";
    mon.raf=requestAnimationFrame(tick);};
  tick();
}
function meterStop(stopTracks){ if(!mon)return; cancelAnimationFrame(mon.raf); mon.ctx.close();
  if(stopTracks)mon.s.getTracks().forEach(t=>t.stop()); mon=null; $("meter").firstChild.style.width="0"; }
$("test").onclick=async()=>{
  if(mon&&!(rec&&rec.state==="recording")){meterStop(true); $("test").textContent="🎙 Test mic"; $("micwarn").textContent=""; return;}
  try{const s=await navigator.mediaDevices.getUserMedia({audio:true}); peakRec=-120; await meterStart(s);
    $("test").textContent="■ Stop test"; $("micwarn").textContent="";
    setTimeout(()=>{ if(mon&&mon.s===s&&peakRec<SILENT_DB) $("micwarn").textContent=
      `No sound from "${s.getAudioTracks()[0].label}" (peak ${peakRec.toFixed(0)} dBFS). Pick another input: Chrome → site settings (padlock left of the address) → Microphone, or Windows → Sound → Input.`;},4000);
  }catch(e){st("Microphone not available: "+e.message);}
};
$("play").onclick=()=>{ if(blob){ $("mine").src=URL.createObjectURL(blob); $("mine").hidden=false; $("mine").controls=true; $("mine").play(); } };
$("rec").onclick=async()=>{
  if(rec&&rec.state==="recording"){rec.stop();return;}
  try{const s=await navigator.mediaDevices.getUserMedia({audio:true});
    peakRec=-120; await meterStart(s); $("micwarn").textContent="";
    rec=new MediaRecorder(s); chunks=[];
    rec.ondataavailable=e=>chunks.push(e.data);
    rec.onstop=()=>{meterStop(); s.getTracks().forEach(t=>t.stop()); blob=new Blob(chunks,{type:rec.mimeType});
      name="recording."+(rec.mimeType.includes("ogg")?"ogg":rec.mimeType.includes("mp4")?"m4a":"webm");
      $("rec").classList.remove("on"); $("rec").textContent="● Record"; $("go").disabled=false; $("play").disabled=false;
      $("test").textContent="🎙 Test mic";
      if(peakRec<SILENT_DB){ $("micwarn").textContent=`This recording is silent (peak ${peakRec.toFixed(0)} dBFS from "${s.getAudioTracks()[0].label}"): `
        +"the models will return nothing. Check the input device (Chrome: site settings → Microphone; Windows: Sound → Input), then record again.";
        st("Recorded, but SILENT. Fix the input first."); }
      else st(`Recorded (peak ${peakRec.toFixed(0)} dBFS). Play it back or press Transcribe.`);};
    rec.start(); $("rec").classList.add("on"); $("rec").textContent="■ Stop"; st("Recording... press Stop when done.");
  }catch(e){st("Microphone not available: "+e.message);}
};
$("file").onchange=()=>{const f=$("file").files[0]; if(f){blob=f; name=f.name; $("go").disabled=false; $("play").disabled=false; st("File ready: "+f.name);}};
const esc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const fmt=(v,d=0)=>v==null?"–":Number(v).toFixed(d), pct=v=>v==null?"–":(100*v).toFixed(1)+"%";
const why={mid_word_switch:"switches script mid-word (rejects a training label)",mixed_script:"Latin + Kannada in one word, not a known suffix"};
function words(toks,breaks){
  const b=new Set((breaks||[]).slice(1));
  return (toks||[]).map((t,i)=>(b.has(i)?`<span class="sep" title="utterance boundary (voice activity)">│</span> `:"")+tokHtml(t)).join(" ");
}
function tokHtml(t){
    const conf=t.conf!=null?` · confidence ${t.conf.toFixed(2)}`:"", low=t.low?" low":"";
    if(!t.flag){
      if(t.changed) return `<span class="chg${low}" title="converted by clean-up${conf}">${esc(t.w)}</span>`;
      return low||conf?`<span class="${low.trim()}" title="${conf.slice(3)}">${esc(t.w)}</span>`:esc(t.w);
    }
    const other=t.flag.startsWith("other_script");
    const tip=(other?"foreign script: "+t.flag.split(":")[1]:why[t.flag])+conf;
    return `<span class="${other?"oth":"mix"}${low}" title="${esc(tip)}">${esc(t.w)}</span>`;
}
function diff(d){
  return (d||[]).map(x=>x.op==="same"?esc(x.w):x.op==="miss"?`<span class="d-miss" title="said, but missing from the output">${esc(x.w)}</span>`
    :x.op==="extra"?`<span class="d-extra" title="in the output, not said">${esc(x.w)}</span>`
    :`<span class="d-script" title="same word in another script/spelling; said: ${esc(x.ref)}">${esc(x.w)}</span>`).join(" ");
}
function chips(r){
  const L=r.latency||{}, Q=r.quality||{}, S=L.stage_ms||{}, m=Q.script_mix||{};
  const stages=Object.entries(S).map(([k,v])=>`${k} ${fmt(v,1)} ms`).join(" · ");
  const shared=L.model_time_shared_with?` (same run as the ${L.model_time_shared_with} card)`:"";
  const lat=[
    `<span class="chip ${L.cold?"cold":"warm"}" title="COLD = first time this model saw this exact input length since start-up; may include one-time graph specialisation. Press Transcribe again for a warm run.">${L.cold?"COLD":"WARM"}</span>`,
    `<span class="chip">audio <b>${fmt(L.audio_seconds,2)} s</b></span>`,
    `<span class="chip time" title="resample${r.phone?" via 8 kHz":""} to 16 kHz, whole recording; shared by all cards">prep ${fmt(L.preprocess_ms,1)} ms</span>`,
    L.vad_ms!=null?`<span class="chip time" title="voice activity detection: split into ${(L.utterances||[]).length} utterance(s)">VAD ${fmt(L.vad_ms,1)} ms · ${(L.utterances||[]).length} utt</span>`:"",
    `<span class="chip time" title="${esc(stages+shared)}">model <b>${fmt(L.model_ms,1)} ms</b></span>`,
    `<span class="chip time" title="clean-up / back-transliteration">clean-up ${fmt(L.cleanup_ms,1)} ms</span>`,
    `<span class="chip speed">total <b>${fmt(L.total_ms,0)} ms</b></span>`,
    `<span class="chip speed" title="real-time factor = total / audio length">RTF <b>${fmt(L.rtf,3)}</b></span>`,
    L.worst_utterance_ms!=null?`<span class="chip speed" title="slowest utterance: its share of prep + model + clean-up (what a caller waits after that utterance ends)">worst utt <b>${fmt(L.worst_utterance_ms,0)} ms</b></span>`:"",
    L.decode_ms!=null?`<span class="chip up" title="decoding the uploaded file (webm/m4a/...): a test-tool cost, not in total; a call streams PCM">upload decode ${fmt(L.decode_ms,0)} ms</span>`:"",
    `<span class="chip hw">${esc(L.device)} · ${esc(L.precision)}</span>`,
    `<span class="chip hw" title="peak GPU memory allocated in this model's process during the request (+ added on top of resident weights)">GPU ${fmt(L.peak_gpu_mib)} MiB (+${fmt(L.request_gpu_mib)})</span>`].join("");
  const lowN=(Q.low_confidence_words||[]).length, ac=Q.avg_confidence;
  const confCls=ac==null?"":ac>=0.8?"ok":ac>=(cur?.low_conf_threshold??0.6)?"mid":"bad";
  const qual=[
    `<span class="chip ${confCls}" title="mean word confidence (min max-prob over each word's tokens)">conf <b>${fmt(Q.avg_confidence,2)}</b></span>`,
    `<span class="chip ${lowN?"mid":"ok"}" title="words under ${cur?.low_conf_threshold??0.6}: ${esc((Q.low_confidence_words||[]).join(", "))}">low-conf ${lowN} word${lowN===1?"":"s"}</span>`,
    `<span class="chip mixc" title="script mix of the final text, % of letters (raw: ಕ ${fmt(Q.script_mix_raw?.kannada,0)}% · Latin ${fmt(Q.script_mix_raw?.latin,0)}% · other ${fmt(Q.script_mix_raw?.other,0)}%)">ಕ ${fmt(m.kannada,0)}% · Latin ${fmt(m.latin,0)}% · other ${fmt(m.other,0)}%</span>`,
    `<span class="chip conv" title="English words written back in Latin by back-transliteration">converted ${Q.converted_words??0}</span>`].join("");
  return `<div class="chips">${lat}</div><div class="chips">${qual}</div>`;
}
function card(r){
  const c=r.cleaned||{}, s=r.scores;
  const badge=c.status==="rejected"
    ?`<div class="badge">rejected for training: ${esc(c.reasons.join(", "))} — shown anyway</div>`:"";
  const sc=s?`<div class="k">vs what was said</div><div class="scores">
      <span class="chip score">CER <b>${pct(s.cer)}</b></span><span class="chip score">WER <b>${pct(s.wer)}</b></span>
      <span class="chip score" title="English words of the reference written in Latin (${s.english_words_in_ref} in reference)">English-in-Latin <b>${pct(s.english_latin)}</b></span>
      <span class="chip score" title="CER where a name counts in either script">CER names-either <b>${pct(s.cer_names_either_script)}</b></span></div>
      <div class="t" style="font-size:16px">${diff(s.diff)}</div>`:"";
  return `<div class="card"><h2>${esc(r.title)}</h2><div class="meta">${esc(r.model)}</div>${chips(r)}
   ${r.error?`<div class="rej">${esc(r.error)}</div>`:""}
   ${uttTable(r.latency)}
   <div class="k">raw output</div><div class="t">${words(c.raw_tokens,c.raw_breaks)}</div>
   <div class="k">after clean-up (${esc(c.status)}${c.fixes?", "+c.fixes+" words converted":""})</div>${badge}
   <div class="t">${words(c.tokens,c.breaks)}</div>${sc}</div>`;
}
function uttTable(L){
  const u=L.utterances||[]; if(u.length<2) return "";
  return `<details class="utt"><summary>per-utterance latency (${u.length})</summary><table class="utt"><tr><th>#</th><th>from–to s</th><th>prep</th><th>model</th><th>clean-up</th><th>total ms</th><th>RTF</th><th>run</th></tr>`
    +u.map((x,i)=>`<tr><td>${i+1}</td><td>${fmt(x.start,1)}–${fmt(x.end,1)}</td><td>${fmt(x.prep_ms,1)}</td><td>${fmt(x.model_ms,0)}</td><td>${fmt(x.cleanup_ms,1)}</td><td><b>${fmt(x.total_ms,0)}</b></td><td>${fmt(x.rtf,3)}</td><td>${x.cold?"COLD":"WARM"}</td></tr>`).join("")+`</table></details>`;
}
function summary(j){
  const rows=j.order.map(k=>j[k]);
  const tot=rows.map(r=>r.latency.total_ms), fastest=Math.min(...tot);
  const cers=rows.map(r=>r.scores?r.scores.cer:null).filter(v=>v!=null), best=cers.length?Math.min(...cers):null;
  const hasRef=best!=null;
  return `<table class="sum"><tr><th>model</th><th>total ms</th><th>RTF</th><th>run</th>${hasRef?"<th>CER</th><th>CER names-either</th><th>English-in-Latin</th>":""}<th>avg conf</th></tr>`
   +rows.map(r=>{const L=r.latency,s=r.scores;
     const lab=(L.total_ms===fastest?`<span class="win">fastest</span>`:"")+(hasRef&&s&&s.cer===best?`<span class="win">most accurate</span>`:"");
     return `<tr><td>${esc(r.title)}${lab}</td><td class="num">${fmt(L.total_ms,0)}</td><td class="num">${fmt(L.rtf,3)}</td><td>${L.cold?"COLD":"WARM"}</td>`
       +(hasRef?`<td class="num">${pct(s?.cer)}</td><td class="num">${pct(s?.cer_names_either_script)}</td><td class="num">${pct(s?.english_latin)}</td>`:"")
       +`<td class="num">${fmt(r.quality.avg_confidence,2)}</td></tr>`;}).join("")+`</table>`;
}
function show(j){
  cur=j; j.order.forEach(k=>j[k].phone=j.phone_quality);
  $("sum").innerHTML=summary(j);
  $("out").innerHTML=j.order.map(k=>card(j[k])).join("")
    +`<div class="legend" style="grid-column:1/-1">tags: <span class="chip time">time per stage</span> <span class="chip speed">total / RTF</span>
      <span class="chip hw">hardware</span> <span class="chip ok">confidence good</span> <span class="chip mid">so-so</span> <span class="chip bad">low</span>
      <span class="chip mixc">script mix</span> <span class="chip conv">converted</span> <span class="chip score">vs what was said</span><br>
      <span class="low">orange underline</span> low confidence (&lt; ${j.low_conf_threshold}) ·
      <span class="mix">red background</span> mixed-script word · <span class="oth">red wavy underline</span> foreign script ·
      <span class="chg">blue underline</span> converted by clean-up · diff: <span class="d-miss">missed</span>
      <span class="d-extra">extra</span> <span class="d-script">same word, other script</span> (normalised words, numbers as digits, as scored) ·
      hover for details</div>`;
  $("player").src="/audio/"+j.file; $("player").hidden=false; $("score").disabled=false;
  if(j.reference!=null&&!$("ref").value) $("ref").value=j.reference;
  const rs=j.real_speech||{}; $("approve").checked=!!rs.approved; if(rs.speaker) $("speaker").value=rs.speaker;
  const ov=j.dataset_overlap||{}, ovw=[...new Set(Object.values(ov).flat())];
  $("overlap").hidden=!ovw.length; $("approve").disabled=!!ovw.length;
  if(ovw.length) $("overlap").textContent=`Warning: this file matches a project recording (${ov.name?"same file name":""}${ov.name&&ov.audio?" and ":""}${ov.audio?"same audio":""}) used in: ${ovw.join(", ")}. The models may have been trained or tested on it, so its scores are not a fair test, and it can't be approved for the real-speech set.`;
  st(`${j.input_seconds} s at ${j.input_sample_rate} Hz · ${(j.utterances||[]).length||1} utterance(s) · ${j.phone_quality?"phone quality (8 kHz)":"original quality"} · saved ${j.stamp}_result.json`+(rs.approved?` · approved for the real-speech set (speaker ${rs.speaker})`:"")+(j.network_attempts?` · WARNING: ${j.network_attempts} blocked network attempts`:""));
}
async function score(){
  if(!cur)return; const r=await fetch(`/score/${cur.stamp}`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({reference:$("ref").value,approve:$("approve").checked,speaker:$("speaker").value})});
  const j=await r.json(); if(!r.ok)throw new Error(j.detail||r.status); show(j);
}
$("score").onclick=()=>score().catch(e=>st("Error: "+e.message));
$("approve").onchange=()=>{if($("approve").checked&&!$("ref").value.trim()){$("approve").checked=false;st("Type what you said first: an approved clip needs a reference.");return;} score().catch(e=>st("Error: "+e.message));};
$("go").onclick=async()=>{
  if(!blob)return; $("go").disabled=true; st("Transcribing with all models...");
  const ph=$("phone").checked?1:0;
  try{const r=await fetch(`/transcribe?filename=${encodeURIComponent(name)}&phone=${ph}`,{method:"POST",body:blob});
    const j=await r.json(); if(!r.ok)throw new Error(j.detail||r.status);
    show(j); if($("ref").value.trim()) await score();
  }catch(e){st("Error: "+e.message);} finally{$("go").disabled=false;}
};
const q=new URLSearchParams(location.search).get("show");  // ?show=<stamp> reopens a saved test
if(q) fetch(`/result/${encodeURIComponent(q)}`).then(r=>r.json()).then(show).catch(e=>st("Error: "+e.message));
</script></main></body></html>"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sv1-finetuned", type=Path, nargs="+", help="fine-tuned SraVaani-1.0 .nemo file(s): a card each")
    args = ap.parse_args()
    if not args.sv1_finetuned:  # default: the service's model (configs/service.yaml, STT v1: sv1_D)
        import yaml
        svc = yaml.safe_load((ROOT / "configs/service.yaml").read_text(encoding="utf-8"))
        args.sv1_finetuned = [p for p in dict.fromkeys(ROOT / f"models/finetuned/{m}.nemo"
                                                       for m in (svc["model"],))
                              if p.exists()]
    app = build_app(args.sv1_finetuned)
    print(f"open http://{HOST}:{PORT}  (Ctrl+C to stop)", flush=True)
    uvicorn.run(app, host=HOST, port=PORT, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
