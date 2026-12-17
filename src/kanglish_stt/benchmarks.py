"""Public Kannada benchmarks for the evaluation gate, scored the way the SraVaani-1.0 paper describes (arXiv 2608.08235:
"lowercasing, punctuation removal ... standard jiwer convention"): NFC, zero-width characters removed, lower case,
every Unicode punctuation/symbol character -> space, whitespace collapsed; corpus WER = word edits / reference words.
Digits are kept as written (the paper does not normalise numbers). jiwer itself is not installed: wer() is the same
Levenshtein word alignment.

Loaders return [{"id", "audio" (path), "text", "gender"?, "speaker"?}] from local copies under data/external/benchmarks/
(git-ignored). Files missing -> [] (the gate reports the benchmark as not available).
"""
import csv
import re
import tarfile
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / "data/external/benchmarks"
ZW = re.compile("[​‌‍⁠﻿]")


def normalise_official(text: str) -> str:
    t = ZW.sub("", unicodedata.normalize("NFC", text or "")).lower()
    t = "".join(" " if unicodedata.category(c)[0] in "PS" else c for c in t)
    return " ".join(t.split())


def word_edits(ref: list[str], hyp: list[str]) -> int:
    prev = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        cur = [i]
        for j, h in enumerate(hyp, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (r != h)))
        prev = cur
    return prev[-1]


def wer(refs: list[str], hyps: list[str]) -> dict:
    edits = words = 0
    per = []
    for r, h in zip(refs, hyps):
        rw, hw = normalise_official(r).split(), normalise_official(h).split()
        e = word_edits(rw, hw)
        edits, words = edits + e, words + len(rw)
        per.append((e, len(rw)))
    return {"wer": round(100 * edits / words, 2) if words else None, "ref_words": words, "utterances": len(refs),
            "per_utterance": per}


def fleurs_kn() -> list[dict]:
    d = BENCH / "fleurs_kn/data/kn_in"
    tsv, tgz = d / "test.tsv", d / "audio/test.tar.gz"
    if not tsv.exists() or not tgz.exists():
        return []
    wav_dir = d / "audio/test"
    if not wav_dir.exists():
        with tarfile.open(tgz) as t:
            t.extractall(d / "audio", filter="data")
    rows = []
    with open(tsv, encoding="utf-8") as f:
        for r in csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
            if len(r) < 7:
                continue
            p = wav_dir / r[1]
            if p.exists():
                rows.append({"id": f"fleurs_{r[0]}_{Path(r[1]).stem}", "audio": p, "text": r[2],
                             "gender": r[6].lower(), "speaker": None})
    return rows


def kathbath_speaker(key: str) -> str | None:
    parts = Path(key).stem.split("-")
    return parts[1] if len(parts) == 3 else None


def kathbath_kn(split: str) -> list[dict]:
    """split: test_known | test_unknown. Audio and transcripts extracted (Kannada only) by scripts/bench/eval_gate.py
    --prepare-benchmarks into data/external/benchmarks/kathbath/kannada/<split>/."""
    d = BENCH / "kathbath/kannada" / split
    tr = d / "transcription_n2w.txt"
    if not tr.exists():
        return []
    rows = []
    for line in tr.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        key, _, text = line.partition("\t") if "\t" in line else line.partition(" ")
        p = d / "audio" / f"{Path(key).stem}.m4a"
        if not p.exists():
            p = next(iter(sorted((d / "audio").glob(f"{Path(key).stem}.*"))), None)
        if p is not None:
            g = Path(key).stem.rsplit("-", 1)[-1]  # file names end in -f / -m
            rows.append({"id": f"kathbath_{split}_{Path(key).stem}", "audio": p, "text": text,
                         # names are <utterance>-<speaker>-<f|m>: the MIDDLE part is the speaker (gate v2 fix: the
                         # first part made every utterance its own "speaker", 2199 of them)
                         "gender": {"f": "female", "m": "male"}.get(g), "speaker": kathbath_speaker(key)})
    return rows


def indictts_vistaar() -> list[dict]:
    """AI4Bharat Vistaar's IndicTTS Kannada test split (100 clips; the published IndicTTS benchmark)."""
    import json
    d = BENCH / "vistaar"
    m = d / "indictts/kannada/manifest.json"
    if not m.exists():
        return []
    rows = []
    for line in m.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        p = d / r["audio_filepath"]
        if p.exists():
            rows.append({"id": f"indictts_vistaar_{p.stem}", "audio": p, "text": r["text"],
                         "gender": "female" if "female" in p.stem else "male"})
    return rows


def indictts_subset() -> list[dict]:
    """Seeded ~1 h subset of SPRINGLab/IndicTTS_Kannada (scripts/bench/eval_gate.py --prepare-benchmarks). NOT the official
    split: not directly comparable to the model card's 17.4."""
    import json
    m = BENCH / "indictts_kn/subset_1h/manifest.jsonl"
    if not m.exists():
        return []
    return [{**r, "audio": BENCH / "indictts_kn/subset_1h" / r["audio"]}
            for r in (json.loads(l) for l in m.read_text(encoding="utf-8").splitlines())]


_TAG = re.compile(r"</?[^>]+>|\[[^\]]*\]")
_GLOSS = re.compile(r"\{([^}]*)\}")


def vaani_refs(transcript: str) -> tuple[str, str | None]:
    """(official reference, Latin-English reference or None). Noise tags <...> and markers [...] removed. Vaani writes
    an English word in Kannada script followed by its Latin form in braces: "ಕಂಪ್ಯೂಟರ್ {computer}". Official: braces
    dropped (Kannada script, as the model card scores it). Latin-English (our style): the last n Kannada words before
    a Latin gloss of n words replaced by the gloss. Braces holding Kannada (a corrected spelling) are dropped in both."""
    t = _TAG.sub(" ", transcript or "")
    official = " ".join(_GLOSS.sub(" ", t).split())
    words, latin_used = [], False
    for tok in re.split(r"(\{[^}]*\})", t):
        m = _GLOSS.fullmatch(tok)
        if not m:
            words += tok.split()
            continue
        g = m.group(1).strip()
        if g and re.search(r"[A-Za-z]", g) and not re.search(r"[\u0c80-\u0cff]", g):
            n = len(g.split())
            if len(words) >= n:
                words = words[:-n] + g.split()
                latin_used = True
    return official, (" ".join(words) if latin_used else official)


def vaani(language: str) -> list[dict]:
    """Vaani-transcription-part test split for Kannada or English (ARTPARK / IISc, CC BY 4.0). Audio is written to
    data/external/benchmarks/vaani/wavs/<language>/ on first use (CPU)."""
    import io
    import json
    import pyarrow.parquet as pq
    import soundfile as sf
    d = BENCH / "vaani"
    files = sorted((d / "audio" / language).glob("test-*.parquet"))
    if not files:
        return []
    wav_dir, index = d / "wavs" / language, d / "wavs" / f"{language}.jsonl"
    if not index.exists():
        wav_dir.mkdir(parents=True, exist_ok=True)
        rows = []
        for f in files:
            pf = pq.ParquetFile(f)
            for g in range(pf.num_row_groups):
                for i, r in enumerate(pf.read_row_group(g).to_pylist()):
                    off, lat = vaani_refs(r["transcript"])
                    if not off:
                        continue
                    name = f"{f.stem}_{g}_{i}.wav"
                    x, sr = sf.read(io.BytesIO(r["audio"]["bytes"]), dtype="float32")
                    sf.write(wav_dir / name, x, sr, subtype="PCM_16")
                    rows.append({"id": f"vaani_{language}_{f.stem}_{g}_{i}", "audio": f"{language}/{name}",
                                 "text": off, "text_latin": lat, "gender": (r.get("gender") or "").lower() or None,
                                 "district": r.get("district")})
        with open(index, "w", encoding="utf-8", newline="\n") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    return [{**r, "audio": d / "wavs" / r["audio"]}
            for r in (json.loads(l) for l in index.read_text(encoding="utf-8").splitlines())]


BENCHMARKS = {
    "kathbath_test_known": lambda: kathbath_kn("test_known"),
    "kathbath_test_unknown": lambda: kathbath_kn("test_unknown"),
    "fleurs": fleurs_kn,
    "indictts_vistaar": indictts_vistaar,
    "indictts_subset_1h": indictts_subset,
    "vaani_kannada": lambda: vaani("Kannada"),
    "vaani_english": lambda: vaani("English"),
}
