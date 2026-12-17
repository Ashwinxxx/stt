"""IndicVoices (AI4Bharat, CC BY 4.0), Kannada only: list, download, and turn into Kannada-only 8 kHz training data.

    .venv\\Scripts\\python.exe scripts\\data\\indicvoices_kn.py --list          # Kannada files and sizes (no download)
    .venv\\Scripts\\python.exe scripts\\data\\indicvoices_kn.py --download      # Kannada files only -> data/external/indicvoices_kn
    .venv\\Scripts\\python.exe scripts\\data\\indicvoices_kn.py --prepare       # filter + 8 kHz copies + manifests + hashes

Source: https://huggingface.co/datasets/ai4bharat/IndicVoices (gated; terms accepted by the project owner; HF_TOKEN in
.env, never printed or written anywhere). Licence CC BY 4.0: credit in docs/history/PROGRESS.md.
This is the ONE script allowed to reach the network (huggingface.co only, for --list / --download); it does not load
the socket guard. --prepare runs offline under the guard.
Downloads go to D: (data/external/, git-ignored). Refuses to download if the Kannada files need more than
MAX_DOWNLOAD_GB or would leave less than 20 GB free on the drive.
"""
import argparse
import ast
import hashlib
import io
import json
import os
import random
import re
import shutil
import sys
import unicodedata
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPO = "ai4bharat/IndicVoices"
OUT = ROOT / "data/external/indicvoices_kn"
MAX_DOWNLOAD_GB = 50


def token() -> str:
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("HF_TOKEN="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit("HF_TOKEN not found in .env")


def kannada_files() -> list[tuple[str, int]]:
    from huggingface_hub import HfApi
    api = HfApi(token=token())
    info = api.dataset_info(REPO, files_metadata=True)
    return sorted((s.rfilename, s.size or 0) for s in info.siblings if "kannada" in s.rfilename.lower())


MIN_SEC, MAX_SEC = 0.3, 20.0
DEV_CLIPS, DEV_PER_SPEAKER = 600, 5
ENGLISH_TAG = re.compile(r"\[[^\]]+\]")  # unsanitized_normalized: "ಆರ್ಡರ್ [order]" marks an English word
MANIFESTS = ROOT / "data/work/manifests/external"


def reasons(row: dict, bt) -> list[str]:
    """Why a clip is NOT a Kannada-only training clip (rule fixed 2026-11-05 before the train split was read)."""
    out = []
    if ENGLISH_TAG.search(row.get("unsanitized_normalized") or ""):
        out.append("english_tag")
    v = row.get("verbatim") or ""
    if not v.strip():
        out.append("empty")
    if re.search(r"[A-Za-z]", v):
        out.append("latin_letters")
    if re.search(r"[0-9೦-೯]", v):
        out.append("digits")
    if not out and bt.convert(v)[1]:
        out.append("english_by_back_translit")
    if not MIN_SEC <= (row.get("duration") or 0) <= MAX_SEC:
        out.append("duration")
    try:
        if ast.literal_eval(row.get("verification_report") or "{}").get("decision") != "excellent":
            out.append("not_excellent")
    except (ValueError, SyntaxError):
        out.append("no_verification")
    return out


def hash_like_audit(data_2d, sr: int) -> str:
    """scripts/audit_batch.audio_hash on in-memory audio: sha256(str(sr) + float32 (frames, channels) bytes)."""
    h = hashlib.sha256()
    h.update(str(sr).encode())
    h.update(data_2d.tobytes())
    return h.hexdigest()


def build_guard(out) -> int:
    """Kannada words seen 2+ times in IndicVoices TRAIN clips that carry no English tag and no Latin letters or digits
    -> data/work/labels/kannada_natural.json (back-translit guard for the main pipeline; decision 2026-11-06)."""
    import pyarrow.parquet as pq
    sys.path.insert(0, str(ROOT / "src"))
    from kanglish_stt.backtranslit import NATURAL_KANNADA, PUNCT_STRIP
    vocab = Counter()
    for f in sorted((OUT / "kannada").glob("train-*.parquet")):
        for r in pq.read_table(f, columns=["verbatim", "unsanitized_normalized"]).to_pylist():
            v = r["verbatim"] or ""
            if ENGLISH_TAG.search(r["unsanitized_normalized"] or "") or re.search(r"[A-Za-z0-9೦-೯]", v):
                continue
            vocab.update(unicodedata.normalize("NFC", w.strip(PUNCT_STRIP)) for w in v.split())
    words = sorted(w for w, n in vocab.items() if n >= 2 and w and not re.search(r"[A-Za-z0-9]", w))
    out.mkdir(NATURAL_KANNADA.parent)
    out.text(NATURAL_KANNADA, json.dumps(words, ensure_ascii=False))
    print(f"{len(words)} natural Kannada words -> {NATURAL_KANNADA.relative_to(ROOT)}")
    out.done()
    return 0


def prepare(out) -> int:
    for _d in ("run", "bench", "data", "train", "ops", "tools"):   # scripts import each other across folders
        sys.path.insert(0, str(ROOT / "scripts" / _d))
    sys.path.insert(0, str(ROOT / "src"))
    import network_audit  # noqa: F401  (offline from here on)
    import numpy as np
    import pyarrow.parquet as pq
    import soundfile as sf
    from audit_batch import audio_hash
    from kanglish_stt.audio import to_tel8k_16k
    from kanglish_stt.backtranslit import BackTransliterator

    bt = BackTransliterator.from_config(natural_kannada=True)  # combined filter (2026-11-06): tag + bigger guard
    audio_dir = OUT / "tel8k16k"
    out.mkdir(audio_dir)
    out.mkdir(MANIFESTS)
    stats = {s: {"clips": 0, "hours": 0.0, "kept_clips": 0, "kept_hours": 0.0, "speakers": set(),
                 "kept_speakers": set(), "why": Counter(), "scenario_all_h": Counter(), "scenario_kept_h": Counter()}
             for s in ("train", "valid")}
    kept = {"train": [], "valid": []}
    checked_hash = False
    cols = ["audio_filepath", "duration", "scenario", "verbatim", "unsanitized_normalized", "verification_report",
            "speaker_id"]
    for f in sorted((OUT / "kannada").glob("*.parquet")):
        split = "valid" if f.name.startswith("valid") else "train"
        st = stats[split]
        pf = pq.ParquetFile(f)
        for g in range(pf.num_row_groups):
            for row in pf.read_row_group(g, columns=cols).to_pylist():
                dur = row["duration"] or 0
                st["clips"] += 1
                st["hours"] += dur / 3600
                st["speakers"].add(row["speaker_id"])
                st["scenario_all_h"][row["scenario"]] += dur / 3600
                why = reasons(row, bt)
                if why:
                    st["why"].update(why)
                    continue
                data, sr = sf.read(io.BytesIO(row["audio_filepath"]["bytes"]), dtype="float32", always_2d=True)
                h = hash_like_audit(data, sr)
                if not checked_hash:  # same hash as the audit's function on the same file (needs a temporary file)
                    if out.write:
                        tmp = OUT / "_hash_check.flac"
                        out.bytes(tmp, row["audio_filepath"]["bytes"])
                        assert audio_hash(tmp) == h, "hash differs from audit_batch.audio_hash"
                        out.unlink(tmp)
                    checked_hash = True
                mono = data.mean(axis=1) if data.shape[1] > 1 else data[:, 0]
                cid = f"ivkn_{Path(row['audio_filepath']['path']).stem}"
                wav = audio_dir / f"{cid}.wav"
                if not wav.exists():
                    out.wav(wav, to_tel8k_16k(np.ascontiguousarray(mono), sr))
                text = " ".join(unicodedata.normalize("NFC", row["verbatim"]).split())
                kept[split].append({
                    "id": cid, "audio_filepath": wav.relative_to(ROOT).as_posix(), "duration": round(dur, 2),
                    "text": text, "conversation": f"ivkn_{row['speaker_id']}", "turn": "1", "side": "C",
                    "speaker": f"ivkn_{row['speaker_id']}", "batch": "indicvoices_kn", "recorded_at": "",
                    "source_file": f"external/indicvoices_kn/{row['audio_filepath']['path']}", "notes": "",
                    "label_source": "indicvoices_kn", "scenario": row["scenario"], "audio_sha256": h})
                st["kept_clips"] += 1
                st["kept_hours"] += dur / 3600
                st["kept_speakers"].add(row["speaker_id"])
                st["scenario_kept_h"][row["scenario"]] += dur / 3600
            print(f"  {f.name} group {g + 1}/{pf.num_row_groups}: kept {st['kept_clips']} / {st['clips']}", flush=True)

    def write(name, rows):
        with out.open(MANIFESTS / name, "w", newline="\n") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    write("indicvoices_kn_train_tel.jsonl", kept["train"])
    write("indicvoices_kn_valid_tel.jsonl", kept["valid"])
    # IndicVoices' own train and valid splits share speakers (142 of the 146 in dev_natural_kn): training uses this
    # file, without any valid-split speaker, so dev_natural_kn stays unseen speakers for every model
    valid_speakers = {r["speaker"] for r in kept["valid"]}
    write("indicvoices_kn_train_nodevspk_tel.jsonl", [r for r in kept["train"] if r["speaker"] not in valid_speakers])
    rng = random.Random(20261105)  # dev_natural_kn: a speaker-spread sample of the Kannada-only validation clips
    pool = kept["valid"][:]
    rng.shuffle(pool)
    per, dev = Counter(), []
    for r in pool:
        if len(dev) < DEV_CLIPS and per[r["speaker"]] < DEV_PER_SPEAKER:
            dev.append(r)
            per[r["speaker"]] += 1
    write("dev_natural_kn_tel.jsonl", sorted(dev, key=lambda r: r["id"]))

    report = {"source": {"dataset": REPO, "licence": "CC BY 4.0", "url": f"https://huggingface.co/datasets/{REPO}"},
              "rule": "no English [tag] in unsanitized_normalized; no Latin letters or digits in verbatim; back-"
                      "transliteration (with the natural-Kannada guard) finds no English word; 0.3-20 s; verification decision excellent; label = verbatim",
              "splits": {s: {"clips": v["clips"], "hours": round(v["hours"], 2), "speakers": len(v["speakers"]),
                             "kept_clips": v["kept_clips"], "kept_hours": round(v["kept_hours"], 2),
                             "kept_speakers": len(v["kept_speakers"]),
                             "not_kept_reasons": dict(v["why"].most_common()),
                             "hours_by_scenario": {k: round(x, 2) for k, x in v["scenario_all_h"].items()},
                             "kept_hours_by_scenario": {k: round(x, 2) for k, x in v["scenario_kept_h"].items()}}
                         for s, v in stats.items()},
              "dev_natural_kn": {"clips": len(dev), "hours": round(sum(r["duration"] for r in dev) / 3600, 2),
                                 "speakers": len(per), "max_per_speaker": DEV_PER_SPEAKER},
              "network_attempts": len(network_audit.attempts)}
    exp = ROOT / "experiments" / f"{date.today().isoformat()}_indicvoices_kn"
    out.mkdir(exp)
    out.text(exp / "report.json", json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))
    rng = random.Random(7)
    print("\n20 random kept training clips (Kannada-only, label = verbatim):")
    for r in sorted(rng.sample(kept["train"], min(20, len(kept["train"]))), key=lambda r: r["id"]):
        print(f"  {r['id'][:30]:30} {r['scenario'][:5]:5} {r['duration']:5.1f}s  {r['text']}")
    out.done()
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--list", action="store_true")
    g.add_argument("--download", action="store_true")
    g.add_argument("--prepare", action="store_true")
    g.add_argument("--build-guard", action="store_true")
    ap.add_argument("--write", action="store_true",
                    help="make the changes (default: a dry run that only lists what it would write or download)")
    args = ap.parse_args()
    sys.path.insert(0, str(ROOT / "src"))
    from kanglish_stt.dryrun import Out
    out = Out(args.write)
    if args.build_guard:
        return build_guard(out)
    if args.prepare:
        return prepare(out)
    files = kannada_files()
    total = sum(s for _, s in files)
    free = shutil.disk_usage(ROOT).free
    print(f"{len(files)} Kannada files, {total / 2**30:.1f} GiB; free on drive: {free / 2**30:.0f} GiB")
    for f, s in files:
        print(f"  {s / 2**20:9.1f} MiB  {f}")
    if args.list:
        return 0
    if total > MAX_DOWNLOAD_GB * 2**30:
        print(f"REFUSED: Kannada needs {total / 2**30:.1f} GiB, more than the {MAX_DOWNLOAD_GB} GB agreed")
        return 2
    if free - total < 20 * 2**30:
        print("REFUSED: would leave less than 20 GiB free")
        return 2
    if not out.write:
        print(f"DRY RUN: would download the {len(files)} files above to {OUT}; nothing downloaded. "
              "Run again with --write (downloads need the owner's approval first).")
        return 0
    out.mkdir(OUT)
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    os.environ["HF_HOME"] = str(ROOT / "models" / ".hf_home")  # any hub / xet cache stays on D: (C: is full)
    os.environ["HF_XET_CACHE"] = str(OUT / ".xet_cache")
    from huggingface_hub import hf_hub_download
    for f, s in sorted(files, key=lambda x: "valid" not in x[0]):  # validation first (inspect it while train loads)
        hf_hub_download(REPO, f, repo_type="dataset", token=token(), local_dir=str(OUT))  # no second cache copy
        print(f"  done {f}", flush=True)
    out.text(OUT / "SOURCE.json", json.dumps({
        "dataset": REPO, "url": f"https://huggingface.co/datasets/{REPO}", "licence": "CC BY 4.0",
        "language": "Kannada", "files": [f for f, _ in files], "bytes": total}, indent=1))
    print(f"downloaded to {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
