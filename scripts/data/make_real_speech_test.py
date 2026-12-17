"""Build (and lock) the real-speech test set from voice-tool clips the user approved.

A clip goes in only if its data/my_tests/<stamp>_result.json has real_speech.approved = true AND a typed reference
("What I actually said"): approval is per clip, in the tool. New speakers record through the same tool with their
own speaker name. Long clips stay whole here; scripts/eval_real_speech.py splits them with the same VAD as the tool.

  .venv\\Scripts\\python.exe scripts\\data\\make_real_speech_test.py            # list what would go in (counts only)
  .venv\\Scripts\\python.exe scripts\\data\\make_real_speech_test.py --lock     # write manifests and lock as test_real_v1

Writes (git-ignored): data/work/audio/real_speech/{clean16k,tel8k16k}/<id>.wav, data/work/manifests/real_v1/
test_{clean,tel}.jsonl, data/work/real_speech/files.csv (decoded-audio hashes for the leakage guard). The lock goes
to configs/test_locks.json (committed: hashes, counts and speaker names only, no text). Locks are never overwritten:
more clips later -> a new version (--name test_real_v2 --out real_v2).
"""
import argparse
import csv
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _d in ("run", "bench", "data", "train", "ops", "tools"):   # scripts import each other across folders
    sys.path.insert(0, str(ROOT / "scripts" / _d))
sys.path.insert(0, str(ROOT / "src"))

from audit_batch import audio_hash  # noqa: E402
from kanglish_stt.audio import load_mono, to_clean16k, to_tel8k_16k  # noqa: E402
from kanglish_stt.dryrun import Out  # noqa: E402
from kanglish_stt.split_guard import REAL_SPEECH_HASHES, load_locks  # noqa: E402

MY_TESTS = ROOT / "data" / "my_tests"


def approved() -> list[dict]:
    out = []
    for p in sorted(MY_TESTS.glob("*_result.json")):
        r = json.loads(p.read_text(encoding="utf-8"))
        rs = r.get("real_speech") or {}
        if rs.get("approved") and (r.get("reference") or "").strip():
            stamp = r["stamp"]
            orig = next(MY_TESTS.glob(f"{stamp}_original.*"), None)
            if orig is None:
                print(f"skip {stamp}: original upload missing")
                continue
            out.append({"stamp": stamp, "original": orig, "reference": r["reference"].strip(),
                        "speaker": rs.get("speaker", "me"), "approved_at": rs.get("at")})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lock", action="store_true", help="write the manifests and lock the set")
    ap.add_argument("--name", default="test_real_v1")
    ap.add_argument("--out", default="real_v1", help="folder under data/work/manifests")
    Out.add_flag(ap)
    args = ap.parse_args()
    out = Out(args.write)

    if args.name in load_locks(ROOT / "configs" / "test_locks.json"):
        print(f"REFUSED: {args.name} is already locked; use a new --name / --out for more clips")
        return 1
    clips = approved()
    latin = sum(len(re.findall(r"[A-Za-z]+", c["reference"])) for c in clips)
    words = sum(len(c["reference"].split()) for c in clips)
    speakers = sorted({c["speaker"] for c in clips})
    rows = []
    for c in clips:
        s, sr = load_mono(c["original"])
        rows.append((c, s, sr, len(s) / sr))
    minutes = sum(r[3] for r in rows) / 60
    print(f"{len(clips)} approved clips with a reference, {minutes:.1f} min, speakers {speakers}, "
          f"English (Latin) words {latin}/{words} ({latin / max(words, 1):.0%})")
    if not args.lock:
        print("listing only; --lock writes the manifests and locks the set")
        return 0
    if not clips:
        print("REFUSED: nothing approved yet")
        return 1

    out_dir = ROOT / "data" / "work" / "manifests" / args.out
    out.mkdir(out_dir)
    hashes = []
    manifests = {"clean": [], "tel": []}
    for c, s, sr, dur in rows:
        cid = f"rs_{c['stamp']}"
        for kind, fn, folder in (("clean", to_clean16k, "clean16k"), ("tel", to_tel8k_16k, "tel8k16k")):
            wav = ROOT / "data" / "work" / "audio" / "real_speech" / folder / f"{cid}.wav"
            out.wav(wav, fn(s, sr))
            manifests[kind].append({
                "id": cid, "audio_filepath": wav.relative_to(ROOT).as_posix(), "duration": round(dur, 2),
                "text": c["reference"], "conversation": cid, "turn": "1", "side": "C",
                "speaker": f"rs_{c['speaker']}", "batch": "real_speech", "recorded_at": c["stamp"],
                "source_file": f"my_tests/{c['original'].name}", "notes": "", "label_source": "human",
                "approved_at": c["approved_at"]})
        hashes.append({"path": f"my_tests/{c['original'].name}", "audio_sha256": audio_hash(c["original"])})
    for kind, rs in manifests.items():
        with out.open(out_dir / f"test_{kind}.jsonl", "w", newline="\n") as f:
            for r in rs:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    path = ROOT / REAL_SPEECH_HASHES
    out.mkdir(path.parent)
    old = {}
    if path.exists():
        with open(path, encoding="utf-8") as f:
            old = {r["path"]: r["audio_sha256"] for r in csv.DictReader(f)}
    old.update({h["path"]: h["audio_sha256"] for h in hashes})
    with out.open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["path", "audio_sha256"])
        w.writeheader()
        w.writerows({"path": k, "audio_sha256": v} for k, v in sorted(old.items()))
    label = (f"real speech: natural, unscripted, English-heavy; references typed by the speaker; "
             f"{len(speakers)} speaker(s); headline test")
    cmd = [sys.executable, str(ROOT / "scripts" / "data" / "lock_test_set.py"), "--name", args.name,
           "--split-dir", (out_dir.relative_to(ROOT)).as_posix(), "--label", label,
           "--speakers", *[f"rs_{s}" for s in speakers], *(["--write"] if out.write else [])]
    out.done()
    return subprocess.call(cmd, cwd=str(ROOT))   # its own dry run without --write


if __name__ == "__main__":
    sys.exit(main())
