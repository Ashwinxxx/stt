"""Unbiased test set: test_v2_meta = locked test_v2 clips whose script line is found WITHOUT any model output.

    .venv\\Scripts\\python.exe scripts\\data\\make_meta_test.py
    .venv\\Scripts\\python.exe scripts\\data\\lock_test_set.py --name test_v2_meta --split-dir data/work/manifests/v2_meta ...

test_v2_script was selected through SraVaani-0.5-live matches, which favours that model. Here a clip gets its reference from
metadata only: (conversation, turn, side) from the file name, with strict checks:
  - batch Q3 (the only batch where script numbering = audio numbering was shown)
  - the conversation number occurs in exactly ONE block across all script PDFs (no repeated numbering)
  - exactly one script line at (conversation, turn, side); not damaged (lost glyphs); no extraction glitch / other script
  - plausible length: reference characters per second of audio within [MIN_CPS, MAX_CPS] (catches misaligned turns)
Reference = script text in STYLE_GUIDE form (to_style), no draft-derived edits; digits kept (scored by value).
Reference-error estimate: the same rules applied to TRAIN clips, counting how often NEITHER model's draft resembles the line.
"""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from kanglish_stt.manifest import read_manifest  # noqa: E402
from kanglish_stt.transcripts import to_style  # noqa: E402
from kanglish_stt.translit import comparable  # noqa: E402

OUT = ROOT / "data/work/manifests/v2_meta"
MIN_CPS, MAX_CPS = 4.0, 25.0


def build_index(lines):
    blocks, prev = defaultdict(int), None
    for l in lines:  # a block = consecutive lines with the same (doc, conversation)
        key = (l["doc"], l["conversation"])
        if key != prev:
            blocks[l["conversation"]] += 1
            prev = key
    at = defaultdict(list)
    for l in lines:
        at[(str(l["conversation"]), str(l["turn"]), l["side"])].append(l)
    return blocks, at


def pick(entries, blocks, at, vocab):
    rows, why = [], Counter()
    for e in entries:
        if e["batch"] != "Q3":
            why["not_Q3"] += 1
            continue
        if blocks.get(int(e["conversation"]), 0) != 1:
            why["conversation_number_missing_or_repeated"] += 1
            continue
        cand = at.get((e["conversation"], e["turn"], e["side"]), [])
        if len(cand) != 1:
            why["no_or_several_lines"] += 1
            continue
        line = cand[0]
        text, issues = to_style(line["text"], vocab)
        issues = [i for i in issues if i != "digits"] + (["lost_glyphs"] if line["damaged"] else [])
        if issues:
            why["damaged_or_glitch"] += 1
            continue
        cps = len(comparable(text).replace(" ", "")) / max(e["duration"], 0.1)
        if not MIN_CPS <= cps <= MAX_CPS:
            why["implausible_length"] += 1
            continue
        rows.append({**e, "text": text, "text_original": line["text"], "label_source": "matched_transcript",
                     "script_line_id": line["line_id"], "selection": "metadata_only"})
    return rows, why


def main() -> int:
    import argparse

    from kanglish_stt.dryrun import Out
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    Out.add_flag(ap)
    out = Out(ap.parse_args().write)
    lines = [json.loads(l) for l in open(ROOT / "data/work/transcripts/lines.jsonl", encoding="utf-8")]
    blocks, at = build_index(lines)
    latin = Counter()
    for split in ("train", "dev"):  # casing vocabulary from train/dev drafts only
        for l in open(ROOT / f"data/work/drafts/sravaani/{split}.jsonl", encoding="utf-8"):
            latin.update(w for w in json.loads(l)["text"].split() if w.isascii() and w.isalpha() and w.islower())
    vocab = {w for w, n in latin.items() if n >= 3}

    test, why = pick(read_manifest(ROOT / "data/work/manifests/v2/test_clean.jsonl"), blocks, at, vocab)
    test.sort(key=lambda r: r["id"])
    out.mkdir(OUT)
    for variant, folder in (("clean", "data/work/audio/clean16k"), ("tel", "data/work/audio/tel8k16k")):
        out.manifest(OUT / f"test_{variant}.jsonl", [{**r, "audio_filepath": f"{folder}/{r['id']}.wav"} for r in test])
    c = [r for r in test if r["side"] == "C"]
    a = [r for r in test if r["side"] == "A"]
    script_ids = {json.loads(l)["id"] for l in open(ROOT / "data/work/manifests/v2_script/test_clean.jsonl", encoding="utf-8")}
    print(f"test_v2_meta: {len(test)} clips from {len({r['conversation'] for r in test})} conversations "
          f"(C {len(c)} = {sum(r['duration'] for r in c) / 60:.2f} min, A {len(a)} = {sum(r['duration'] for r in a) / 60:.2f} min)")
    print(f"  excluded: {dict(why)}")
    print(f"  overlap with test_v2_script: {len({r['id'] for r in test} & script_ids)} clips; "
          f"new (never selected by any model): {len({r['id'] for r in test} - script_ids)}")

    # reference-error estimate on train (same rules): does either model's draft resemble the metadata line?
    from kanglish_stt.translit import similarity
    train, _ = pick(read_manifest(ROOT / "data/work/manifests/v2/train_clean.jsonl"), blocks, at, vocab)
    drafts = {}
    for m in ("sravaani", "indicconformer", "sravaani1"):
        p = ROOT / f"data/work/drafts/{m}/train.jsonl"
        if p.exists():
            drafts[m] = {json.loads(l)["clip_id"]: json.loads(l)["text"] for l in open(p, encoding="utf-8")}
    best = [max(similarity(d.get(r["id"], ""), r["text"]) for d in drafts.values()) for r in train]
    for t in (0.4, 0.5):
        share = sum(b < t for b in best) / max(len(best), 1)
        print(f"  reference-error estimate (train, same rules, {len(train)} clips): no model draft reaches similarity {t}: {share:.1%}")
    out.done()
    return 0


if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]):   # answer --help without doing any work (tests/unit/test_script_help_safety.py)
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
