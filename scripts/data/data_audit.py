"""Phase 3: audit all clips in data/raw/.

Reports per-clip: filename, duration, sample rate, channels, peak amplitude, RMS,
silence ratio, clipping ratio, and flags (too short, too long, mono/stereo, clipped, mostly silent).
Writes:
  data/work/audit_report.csv   full per-clip table
  data/work/audit_summary.txt  aggregate stats printed to stdout
"""
import csv
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from kanglish_stt.audio import read_audio  # noqa: E402

RAW_DIR = Path("data/raw")
WORK_DIR = Path("data/work")

# Thresholds
MIN_DUR = 0.5     # seconds — shorter clips are flagged
MAX_DUR = 30.0    # seconds — longer clips are flagged
CLIP_THRESH = 0.99  # peak above this fraction of max = clipped
CLIP_RATIO_WARN = 0.001  # more than 0.1% clipped samples = warning
SILENCE_THRESH_DB = -40  # RMS below this = silence
SILENCE_RATIO_WARN = 0.8  # more than 80% silence = warning


def rms_db(samples: np.ndarray) -> float:
    rms = np.sqrt(np.mean(samples.astype(np.float64) ** 2))
    if rms < 1e-10:
        return -100.0
    return 20 * np.log10(rms)


def analyse_clip(path: Path) -> dict:
    data, sr = read_audio(path)
    channels = data.shape[1]
    # Mix to mono for analysis
    mono = data.mean(axis=1) if data.shape[1] > 1 else data[:, 0]
    duration = len(mono) / sr
    peak = float(np.max(np.abs(mono)))
    rms = rms_db(mono)

    # Clipping: samples at or above CLIP_THRESH
    clipped = float(np.mean(np.abs(mono) >= CLIP_THRESH))

    # Silence ratio: sliding 50ms windows
    win = int(0.05 * sr)
    if win > 0 and len(mono) >= win:
        n_wins = len(mono) // win
        trimmed = mono[: n_wins * win].reshape(n_wins, win)
        win_rms = np.sqrt(np.mean(trimmed.astype(np.float64) ** 2, axis=1))
        # Floor before log10 so all-zero windows give -200 dB instead of a divide-by-zero warning
        win_db = 20 * np.log10(np.maximum(win_rms, 1e-10))
        silence_ratio = float(np.mean(win_db < SILENCE_THRESH_DB))
    else:
        silence_ratio = 0.0

    flags = []
    if duration < MIN_DUR:
        flags.append("too_short")
    if duration > MAX_DUR:
        flags.append("too_long")
    if channels > 1:
        flags.append("stereo")
    if clipped > CLIP_RATIO_WARN:
        flags.append("clipped")
    if silence_ratio > SILENCE_RATIO_WARN:
        flags.append("mostly_silent")
    if rms < -35:
        flags.append("very_quiet")

    return {
        "filename": path.name,
        "duration_s": round(duration, 2),
        "n_samples": len(mono),
        "sample_rate": sr,
        "channels": channels,
        "peak": round(peak, 4),
        "rms_db": round(rms, 1),
        "clipped_ratio": round(clipped, 5),
        "silence_ratio": round(silence_ratio, 3),
        "flags": "|".join(flags) if flags else "",
    }


def main():
    import argparse

    from kanglish_stt.dryrun import Out
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    Out.add_flag(ap)
    out = Out(ap.parse_args().write)
    if not RAW_DIR.exists():
        print(f"ERROR: {RAW_DIR} does not exist")
        return 1

    wavs = sorted(RAW_DIR.rglob("*.wav"))
    if not wavs:
        print(f"ERROR: no .wav files in {RAW_DIR}")
        return 1

    out.mkdir(WORK_DIR)
    print(f"Auditing {len(wavs)} clips in {RAW_DIR}/ ...")

    rows = []
    errors = []
    for i, w in enumerate(wavs):
        try:
            row = analyse_clip(w)
            rows.append(row)
        except Exception as e:
            errors.append({"filename": w.name, "error": str(e)})
            print(f"  ERROR {w.name}: {e}")
        if (i + 1) % 50 == 0:
            print(f"  {i + 1}/{len(wavs)} ...")

    # Write CSV
    csv_path = WORK_DIR / "audit_report.csv"
    fields = ["filename", "duration_s", "sample_rate", "channels", "peak", "rms_db",
              "clipped_ratio", "silence_ratio", "flags"]
    with out.open(csv_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)

    # Summary
    if not rows:
        print("No clips could be read.")
        return 1

    durs = [r["duration_s"] for r in rows]
    srs = set(r["sample_rate"] for r in rows)
    chs = set(r["channels"] for r in rows)
    flagged = [r for r in rows if r["flags"]]

    summary_lines = [
        f"Clips: {len(rows)} readable, {len(errors)} errors",
        f"Total duration: {sum(durs):.1f}s = {sum(durs)/60:.1f}min = {sum(durs)/3600:.2f}hr",
        f"Duration range: {min(durs):.2f}s – {max(durs):.2f}s, mean {sum(durs)/len(durs):.2f}s",
        f"Sample rates: {sorted(srs)}",
        f"Channels: {sorted(chs)}",
        f"Flagged clips: {len(flagged)} / {len(rows)}",
    ]

    # Flag breakdown
    flag_counts: dict[str, int] = {}
    for r in rows:
        for f in r["flags"].split("|"):
            if f:
                flag_counts[f] = flag_counts.get(f, 0) + 1
    if flag_counts:
        summary_lines.append("Flag breakdown:")
        for f, c in sorted(flag_counts.items(), key=lambda x: -x[1]):
            summary_lines.append(f"  {f}: {c}")

    # Sample rate distribution
    sr_counts: dict[int, int] = {}
    for r in rows:
        sr_counts[r["sample_rate"]] = sr_counts.get(r["sample_rate"], 0) + 1
    summary_lines.append("Sample rate distribution:")
    for sr, c in sorted(sr_counts.items()):
        summary_lines.append(f"  {sr} Hz: {c} clips")

    # Show 10 flagged clips
    if flagged:
        summary_lines.append("")
        summary_lines.append("Flagged clips (first 10):")
        summary_lines.append(f"  {'filename':<25} {'dur':>5} {'sr':>6} {'rms_db':>6} {'flags'}")
        for r in flagged[:10]:
            summary_lines.append(
                f"  {r['filename']:<25} {r['duration_s']:>5.1f} {r['sample_rate']:>6} {r['rms_db']:>6.1f} {r['flags']}"
            )

    summary = "\n".join(summary_lines)
    print(summary)

    txt_path = WORK_DIR / "audit_summary.txt"
    with out.open(txt_path, "w") as f:
        f.write(summary + "\n")

    print(f"\nSaved: {csv_path}, {txt_path}")
    out.done()
    return 0


if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]):   # answer --help without doing any work (tests/unit/test_script_help_safety.py)
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
