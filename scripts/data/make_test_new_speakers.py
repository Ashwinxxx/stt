"""test_new_speakers: ~2 h from the held-out Q4 speakers spk03 (F) + spk04 (M), labelled + verified like training.

    .venv\\Scripts\\python.exe scripts\\data\\make_test_new_speakers.py
    .venv\\Scripts\\python.exe scripts\\data\\lock_test_set.py --name test_new_speakers --split-dir data/work/manifests/new_speakers \\
        --label "new speakers (spk03 F, spk04 M), script-labelled + sv1_A-verified" --speakers spk03 spk04

Source: data/work/manifests/q4/verified_heldout_tel.jsonl (scripts/data/label_q4.py: metadata-only reference with the strict
rules, kept only if sv1_A's draft matches its own line above threshold + margin). Unit = one conversation of one
speaker (all its verified clips), chosen without looking at any model's score beyond that keep/drop:
  1. prefer conversations no training speaker recorded (fewer training clips lost to the conversation guard);
  2. round-robin over speaker x loan type, seeded, until each speaker has TARGET_H hours.
Caveat: verification by sv1_A keeps clips sv1_A already recognises roughly: the set is easier for sv1_A-like models
than raw speech would be, and it is scripted speech (reads), not natural conversation.
"""
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from kanglish_stt.manifest import read_manifest  # noqa: E402

TARGET_H = 1.0  # per speaker
OUT = ROOT / "data/work/manifests/new_speakers"


def main() -> int:
    import argparse

    from kanglish_stt.dryrun import Out
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    Out.add_flag(ap)
    out = Out(ap.parse_args().write)
    rows = read_manifest(ROOT / "data/work/manifests/q4/verified_heldout_tel.jsonl")
    train_convs = Counter(r["conversation"] for r in read_manifest(ROOT / "data/work/manifests/q4/verified_train_tel.jsonl"))
    units = defaultdict(list)
    for r in rows:
        units[(r["speaker"], r["conversation"])].append(r)
    rng = random.Random(20261110)
    queues = defaultdict(list)
    for (spk, conv), rs in units.items():
        lt = Counter(r.get("loan_type") or "unknown" for r in rs).most_common(1)[0][0]
        queues[(spk, lt)].append((train_convs.get(conv, 0), rng.random(), conv, rs))
    for q in queues.values():
        q.sort(key=lambda x: (x[0], x[1]))
    chosen, hours = [], Counter()
    while True:
        progressed = False
        for (spk, lt), q in sorted(queues.items()):
            if q and hours[spk] < TARGET_H * 3600:
                _, _, conv, rs = q.pop(0)
                chosen += rs
                hours[spk] += sum(r["duration"] for r in rs)
                progressed = True
        if not progressed:
            break
    chosen.sort(key=lambda r: r["id"])
    for r in chosen:
        r["selection"] = "metadata_only+sv1_A_verified"
    out.manifest(OUT / "test_tel.jsonl", chosen)
    out.manifest(OUT / "test_clean.jsonl", [{**r, "audio_filepath": r["audio_filepath"].replace("/tel8k16k/", "/clean16k/")}
                                               for r in chosen])
    convs = sorted({r["conversation"] for r in chosen})
    rep = {"clips": len(chosen), "hours": round(sum(r["duration"] for r in chosen) / 3600, 2),
           "by_speaker_h": {k: round(v / 3600, 2) for k, v in sorted(hours.items())},
           "by_side_h": {s: round(sum(r["duration"] for r in chosen if r["side"] == s) / 3600, 2) for s in ("A", "C")},
           "by_loan_type_clips": dict(Counter(r.get("loan_type") or "unknown" for r in chosen)),
           "conversations": len(convs),
           "train_q4_clips_in_these_conversations": sum(train_convs.get(c, 0) for c in convs)}
    print(json.dumps(rep, indent=1))
    out.text(OUT / "selection.json", json.dumps(rep, indent=1))
    out.done()
    return 0


if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]):   # answer --help without doing any work (tests/unit/test_script_help_safety.py)
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
