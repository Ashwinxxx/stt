"""Step 1 (no human transcription available): test_v2_script = locked test_v2 clips with matched script references.

    .venv\\Scripts\\python.exe scripts\\data\\make_script_test.py
    .venv\\Scripts\\python.exe scripts\\data\\lock_test_set.py --name test_v2_script --split-dir data/work/manifests/v2_script ...

Clips: every test_v2 clip matched to its OWN (conversation, turn, side) script line (scripts/data/match_transcripts.py; SraVaani
draft used only to find the line). Reference text = the script line in STYLE_GUIDE form (to_style), WITHOUT any draft-derived
change (no spoken-form swaps, no number words from the draft), so references don't lean toward SraVaani. Digits stay:
scoring compares numbers by value. Lost glyphs / extraction glitches / other script: excluded.
Labels: WER is "approximate vs formal script" (speakers were colloquial).
"""
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from kanglish_stt.manifest import read_manifest  # noqa: E402
from kanglish_stt.transcripts import to_style  # noqa: E402

OUT = ROOT / "data/work/manifests/v2_script"


def main() -> int:
    import argparse

    from kanglish_stt.dryrun import Out
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    Out.add_flag(ap)
    out = Out(ap.parse_args().write)
    lines = [json.loads(l) for l in open(ROOT / "data/work/transcripts/lines.jsonl", encoding="utf-8")]
    matches = {m["id"]: m for m in (json.loads(l) for l in open(ROOT / "data/work/labels/transcript_matches.jsonl", encoding="utf-8"))
               if m["split"] == "test" and m["decision"] == "matched"}
    latin = Counter()
    for split in ("train", "dev"):  # casing vocabulary from train/dev drafts only
        for l in open(ROOT / f"data/work/drafts/sravaani/{split}.jsonl", encoding="utf-8"):
            latin.update(w for w in json.loads(l)["text"].split() if w.isascii() and w.isalpha() and w.islower())
    vocab = {w for w, n in latin.items() if n >= 3}

    rows, dropped = [], Counter()
    for e in read_manifest(ROOT / "data/work/manifests/v2/test_clean.jsonl"):
        m = matches.get(e["id"])
        if not m:
            continue
        ln = lines[m["line_id"]]
        text, issues = to_style(ln["text"], vocab)
        issues = [i for i in issues if i != "digits"] + (["lost_glyphs"] if ln["damaged"] else [])
        if issues:
            dropped.update(i.split(":")[0] for i in issues)
            continue
        rows.append({**e, "text": text, "text_original": ln["text"], "label_source": "matched_transcript",
                     "script_line_id": m["line_id"], "match_score": m["score"]})
    rows.sort(key=lambda r: r["id"])
    out.mkdir(OUT)
    for variant, folder in (("clean", "data/work/audio/clean16k"), ("tel", "data/work/audio/tel8k16k")):
        out.manifest(OUT / f"test_{variant}.jsonl", [{**r, "audio_filepath": f"{folder}/{r['id']}.wav"} for r in rows])
    c = [r for r in rows if r["side"] == "C"]
    a = [r for r in rows if r["side"] == "A"]
    print(f"test_v2_script: {len(rows)} clips from {len({r['conversation'] for r in rows})} conversations "
          f"(C {len(c)} = {sum(r['duration'] for r in c) / 60:.2f} min, A {len(a)} = {sum(r['duration'] for r in a) / 60:.2f} min); "
          f"batches {dict(Counter(r['batch'] for r in rows))}")
    print(f"  dropped: {dict(dropped)}   references with digits: {sum(any(ch.isdigit() for ch in r['text']) for r in rows)}")
    print(f"  overlap with test_v2_core: {len({r['id'] for r in rows} & {e['id'] for e in read_manifest(ROOT / 'data/work/manifests/v2_core/test_clean.jsonl')})} clips")
    out.done()
    return 0


if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]):   # answer --help without doing any work (tests/unit/test_script_help_safety.py)
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
