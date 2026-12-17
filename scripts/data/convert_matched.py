"""Step 4: convert matched transcript lines to STYLE_GUIDE form (kanglish_stt.transcripts.to_style).

    .venv\\Scripts\\python.exe scripts\\data\\convert_matched.py

Input: data/work/labels/transcript_matches.jsonl (train/dev only) + data/work/transcripts/lines.jsonl.
Output: data/work/labels/matched_transcripts.jsonl
  {"id", "split", "side", "duration", "line_id", "text_original", "text", "issues", "usable", "label_source"}
usable = matched, no issues (digits, extraction glitch, lost glyphs, other script, mid-word switch).
Also reports, for test_v2_core, how many clips have a transcript line at their own (conversation, turn, side):
metadata only, no model output on test. Prints counts only.
"""
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from kanglish_stt.manifest import read_manifest  # noqa: E402
from kanglish_stt.transcripts import to_style  # noqa: E402


def main() -> int:
    import argparse

    from kanglish_stt.dryrun import Out
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    Out.add_flag(ap)
    w = Out(ap.parse_args().write)
    lines = [json.loads(l) for l in open(ROOT / "data/work/transcripts/lines.jsonl", encoding="utf-8")]
    # English words the models write in lowercase (>= 3 times): decides lowercasing vs keeping a capitalised name
    latin = Counter()
    for split in ("train", "dev"):
        for l in open(ROOT / f"data/work/drafts/sravaani/{split}.jsonl", encoding="utf-8"):
            latin.update(w for w in json.loads(l)["text"].split() if w.isascii() and w.isalpha() and w.islower())
    vocab = {w for w, n in latin.items() if n >= 3}

    matches = [json.loads(l) for l in open(ROOT / "data/work/labels/transcript_matches.jsonl", encoding="utf-8")]
    rows = []
    for m in matches:
        if m["decision"] != "matched":
            continue
        ln = lines[m["line_id"]]
        text, issues = to_style(ln["text"], vocab)
        if ln["damaged"]:
            issues.append("lost_glyphs")
        rows.append({"id": m["id"], "split": m["split"], "side": m["side"], "duration": m["duration"],
                     "line_id": m["line_id"], "text_original": ln["text"], "text": text, "issues": issues,
                     "usable": not issues, "label_source": "matched_transcript"})
    out = ROOT / "data/work/labels/matched_transcripts.jsonl"
    with w.open(out, "w", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    print(f"English lowercase vocabulary from drafts: {len(vocab)} words")
    print(f"{'split':<6} {'side':<4} {'matched':>8} {'usable':>7} {'hours':>6}  issues (a clip can have several)")
    for split in ("train", "dev"):
        for side in ("A", "C"):
            rs = [r for r in rows if r["split"] == split and r["side"] == side]
            ok = [r for r in rs if r["usable"]]
            print(f"{split:<6} {side:<4} {len(rs):>8} {len(ok):>7} {sum(r['duration'] for r in ok) / 3600:6.2f}  "
                  f"{dict(Counter(i.split(':')[0] for r in rs for i in r['issues']))}")
    changed = sum(r["text"] != r["text_original"] for r in rows)
    print(f"text changed by conversion: {changed} of {len(rows)} (original kept in text_original)")

    own = {(str(l["conversation"]), str(l["turn"]), l["side"]) for l in lines}
    core = read_manifest(ROOT / "data/work/manifests/v2_core/test_clean.jsonl")
    has = [e for e in core if (e["conversation"], e["turn"], e["side"]) in own]
    print(f"test_v2_core: {len(has)} of {len(core)} clips have a transcript line at their own (conversation, turn, side) "
          f"(by batch: {dict(Counter(e['batch'] for e in has))}; metadata only, not verified against audio)")
    print(f"{'saved' if w.write else 'would save'} {out.relative_to(ROOT)}")
    w.done()
    return 0


if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]):   # answer --help without doing any work (tests/unit/test_script_help_safety.py)
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
