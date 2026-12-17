"""Audit every file under data/raw/ (recursive), read-only.

Same per-clip checks as Phase 3 (data_audit.analyse_clip), plus:
  - file type / decodable or not (WAV via soundfile, .m4a via PyAV)
  - audio_sha256 of decoded int16 samples, compared against ALL clips and against the
    original source folder of the first 307 clips (REF_DIR), so moved copies are recognised
  - whether the filename matches the Phase 3 naming pattern (manifest.FILENAME)

data/raw/ is never modified. Outputs (data/work/audit_batch2/):
  files.csv      one row per file
  summary.txt    printed summary
Filenames of non-audio files are not printed (may contain personal names).
"""
import csv
import hashlib
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from data_audit import analyse_clip  # noqa: E402
from kanglish_stt.audio import read_audio  # noqa: E402
from kanglish_stt.manifest import parse_filename  # noqa: E402

RAW_DIR = Path("data/raw")
REF_DIR = Path("THE SH 01-20261102T084424Z-1-001/THE SH 01")
OUT_DIR = Path("data/work/audit_batch2")
AUDIO_EXT = {".wav", ".wav_", ".m4a"}


def audio_hash(path: Path) -> str:
    # float32 is exact for 16/24-bit PCM, so WAV duplicates are found exactly; .m4a is hashed as decoded
    data, sr = read_audio(path)
    h = hashlib.sha256()
    h.update(str(sr).encode())
    h.update(data.tobytes())
    return h.hexdigest()


def main() -> int:
    import argparse

    from kanglish_stt.dryrun import Out
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    Out.add_flag(ap)
    out = Out(ap.parse_args().write)
    out.mkdir(OUT_DIR)

    ref = {}
    if REF_DIR.exists():
        for w in sorted(REF_DIR.glob("*.wav")):
            ref[audio_hash(w)] = w.name
    print(f"Reference (original 307-clip source): {len(ref)} unique audio hashes")

    files = sorted(p for p in RAW_DIR.rglob("*") if p.is_file())
    rows = []
    for i, p in enumerate(files):
        rel = p.relative_to(RAW_DIR).as_posix()
        ext = p.suffix.lower()
        if ext not in AUDIO_EXT:  # never record names of non-audio files (may be personal documents)
            rel = f"{rel.split('/')[0]}/<non-audio file {i}>{ext}" if "/" in rel else f"<non-audio file {i}>{ext}"
        row = {"path": rel, "folder": rel.split("/")[0], "ext": ext, "bytes": p.stat().st_size,
               "decodable": False, "audio_sha256": "", "in_ref": "", "old_pattern": False,
               "error": ""}
        if ext not in AUDIO_EXT:
            row["error"] = "not_audio"
        else:
            row["old_pattern"] = parse_filename(p.name) is not None
            try:
                row.update(analyse_clip(p))
                row["filename"] = p.name
                row["audio_sha256"] = audio_hash(p)
                row["decodable"] = True
                row["in_ref"] = ref.get(row["audio_sha256"], "")
            except Exception as e:  # noqa: BLE001
                row["error"] = type(e).__name__
        rows.append(row)
        if (i + 1) % 500 == 0:
            print(f"  {i + 1}/{len(files)} ...")

    by_hash = defaultdict(list)
    for r in rows:
        if r["audio_sha256"]:
            by_hash[r["audio_sha256"]].append(r["path"])
    for r in rows:
        r["dup_group_size"] = len(by_hash[r["audio_sha256"]]) if r["audio_sha256"] else 0

    fields = ["path", "folder", "ext", "bytes", "decodable", "error", "duration_s", "n_samples", "sample_rate",
              "channels", "peak", "rms_db", "clipped_ratio", "silence_ratio", "flags",
              "audio_sha256", "dup_group_size", "in_ref", "old_pattern"]
    with out.open(OUT_DIR / "files.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)

    lines = [f"Files under {RAW_DIR}/: {len(files)}"]
    for folder in sorted({r["folder"] for r in rows}):
        fr = [r for r in rows if r["folder"] == folder]
        dec = [r for r in fr if r["decodable"]]
        uniq = {r["audio_sha256"] for r in dec}
        new_uniq = {r["audio_sha256"] for r in dec if not r["in_ref"]}
        dur_all = sum(r["duration_s"] for r in dec)
        seen, dur_uniq = set(), 0.0
        for r in dec:
            if r["audio_sha256"] not in seen:
                seen.add(r["audio_sha256"])
                dur_uniq += r["duration_s"]
        lines += [
            f"\n[{folder}] {len(fr)} files  ext={dict(Counter(r['ext'] for r in fr))}",
            f"  decodable: {len(dec)}   not decodable: {dict(Counter(r['error'] for r in fr if not r['decodable']))}",
            f"  duration (decodable, all files): {dur_all/60:.1f} min",
            f"  unique audio: {len(uniq)}  ({dur_uniq/60:.1f} min)   identical to an original 307-clip: {len(uniq) - len(new_uniq)}",
            f"  sample rates: {dict(Counter(r['sample_rate'] for r in dec))}",
            f"  channels: {dict(Counter(r['channels'] for r in dec))}",
            f"  flags: {dict(Counter(f for r in dec for f in r['flags'].split('|') if f))}",
            f"  names matching old pattern: {sum(r['old_pattern'] for r in fr)} / {sum(r['ext'] in AUDIO_EXT for r in fr)}",
        ]

    dup_groups = [v for v in by_hash.values() if len(v) > 1]
    cross = [v for v in dup_groups if len({p.split('/')[0] for p in v}) > 1]
    lines += [
        f"\nExact-duplicate groups (same decoded audio): {len(dup_groups)}, "
        f"extra copies: {sum(len(v) - 1 for v in dup_groups)}, groups spanning folders: {len(cross)}",
    ]
    for v in dup_groups[:10]:
        lines.append(f"  {v}")

    summary = "\n".join(lines)
    print(summary)
    out.text(OUT_DIR / "summary.txt", summary + "\n")
    print(f"\n{'Saved' if out.write else 'Would save'} {OUT_DIR / 'files.csv'}, {OUT_DIR / 'summary.txt'}")
    out.done()
    return 0


if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]):   # answer --help without doing any work (tests/unit/test_script_help_safety.py)
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
