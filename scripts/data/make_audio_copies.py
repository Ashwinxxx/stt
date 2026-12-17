"""Phase 3: write the two 16 kHz model-input copies of every manifest clip.

  data/work/audio/clean16k/<id>.wav   source -> 16 kHz
  data/work/audio/tel8k16k/<id>.wav   source -> 8 kHz -> 16 kHz (telephone bandwidth)

Reads data/work/manifest_all.jsonl, processes one clip at a time (low RAM),
skips outputs that already exist unless --force. data/raw/ is only read.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from kanglish_stt.audio import load_mono, to_clean16k, to_tel8k_16k  # noqa: E402
from kanglish_stt.dryrun import Out  # noqa: E402
from kanglish_stt.manifest import read_manifest  # noqa: E402

OUT_ROOT = Path("data/work/audio")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", default="data/work/manifest_all.jsonl")
    ap.add_argument("--force", action="store_true")
    Out.add_flag(ap)
    args = ap.parse_args()
    out = Out(args.write)

    entries = read_manifest(args.manifest)
    made = skipped = 0
    for i, e in enumerate(entries, 1):
        clean = OUT_ROOT / "clean16k" / f"{e['id']}.wav"
        tel = OUT_ROOT / "tel8k16k" / f"{e['id']}.wav"
        if not args.force and clean.exists() and tel.exists():
            skipped += 1
            continue
        samples, sr = load_mono(e["audio_filepath"])
        out.wav(clean, to_clean16k(samples, sr))
        out.wav(tel, to_tel8k_16k(samples, sr))
        made += 1
        if i % 50 == 0:
            print(f"  {i}/{len(entries)}")
    print(f"Clips: {len(entries)}  written: {made}  skipped (exist): {skipped}")
    print(f"Output: {OUT_ROOT / 'clean16k'}  {OUT_ROOT / 'tel8k16k'}")
    out.done()
    return 0


if __name__ == "__main__":
    sys.exit(main())
