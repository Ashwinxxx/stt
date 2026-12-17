"""Match existing transcript lines (data/work/transcripts/lines.jsonl) to train/dev clips. Metadata first.

    .venv\\Scripts\\python.exe scripts\\data\\match_transcripts.py --explore     # own-line vs random-conversation scores
    .venv\\Scripts\\python.exe scripts\\data\\match_transcripts.py --show 20     # decisions + 20 random matches

Why metadata first: line-only matching mostly hit generic lines repeated across the script, and whole-conversation
alignment was too flat (templated conversations). But for batch Q3 the line at the clip's OWN (conversation, turn, side)
is far closer to the clip's SraVaani draft than a line from a random conversation (customer median 0.77 vs 0.33), so the
transcript numbering = the audio numbering there. Q1/Q2 show no such signal (own = random), so they get no match.

Per clip: evidence = cleaned SraVaani draft (raw if clean-up rejected it).
  own     = transcript lines at the clip's (conversation, turn, side); several if the number repeats in the PDF
  alt     = best-scoring line elsewhere (TF-IDF top-40 same side, then exact similarity) whose text differs from own
  matched   own exists, score(own) >= threshold (C 0.65, A 0.70), and score(own) - score(alt) >= margin (0.05)
  ambiguous own passes the threshold but not the margin
  no_match  no own line, or below threshold, or empty draft
Test clips (decision 2026-11-03): matched the same way when test drafts exist (--test-for-matching); the reference text
comes from the script, never from the draft. --show samples train/dev only.
Numbers are normalised to digits on both sides before comparing (kanglish_stt.numbers). --show prints texts with 4+ digit runs masked.
"""
import argparse
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from kanglish_stt.dryrun import Out  # noqa: E402
from kanglish_stt.manifest import read_manifest  # noqa: E402
from kanglish_stt.numbers import normalise_numbers  # noqa: E402
from kanglish_stt.translit import comparable, similarity as _similarity  # noqa: E402

DIGITS = re.compile(r"[0-9೦-೯]{4,}")
TOP_K = 40


def similarity(a: str, b: str) -> float:
    "Cross-script similarity after number normalisation (spoken `ನಲವತ್ತೈದು ಲಕ್ಷ` == script `45 lakh`)."
    return _similarity(normalise_numbers(a), normalise_numbers(b))


def load(path):
    return {r["clip_id"]: r for r in (json.loads(l) for l in open(path, encoding="utf-8") if l.strip())}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-score-c", type=float, default=0.65)
    ap.add_argument("--min-score-a", type=float, default=0.70)
    ap.add_argument("--margin", type=float, default=0.05)
    ap.add_argument("--explore", action="store_true")
    ap.add_argument("--show", type=int, default=0)
    ap.add_argument("--model", default="sravaani", help="whose drafts are the evidence (indicconformer: tie-break helper)")
    Out.add_flag(ap)
    args = ap.parse_args()
    w = Out(args.write)
    threshold = {"C": args.min_score_c, "A": args.min_score_a}

    lines = [json.loads(l) for l in open(ROOT / "data/work/transcripts/lines.jsonl", encoding="utf-8")]
    comp = [comparable(normalise_numbers(l["text"])) for l in lines]
    own_idx = defaultdict(list)
    for i, l in enumerate(lines):
        own_idx[(str(l["conversation"]), str(l["turn"]), l["side"])].append(i)

    clips = []
    for split in ("train", "dev", "test"):
        if not (ROOT / f"data/work/drafts/{args.model}/{split}.jsonl").exists():
            continue
        draft = load(ROOT / f"data/work/drafts/{args.model}/{split}.jsonl")
        clean = load(ROOT / f"data/work/drafts/{args.model}/{split}.clean.jsonl")
        for e in read_manifest(ROOT / f"data/work/manifests/v2/{split}_clean.jsonl"):
            c = clean[e["id"]]
            ev = c["text"] if c["status"] != "rejected" else draft[e["id"]]["text"]
            clips.append({**e, "split": split, "evidence": ev, "draft": draft[e["id"]]["text"]})

    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), sublinear_tf=True).fit(comp)
    L = vec.transform(comp)
    side_idx = {s: np.array([i for i, l in enumerate(lines) if l["side"] == s]) for s in ("A", "C")}
    rng = random.Random(20261103)
    results = []
    for side in ("A", "C"):
        cs = [c for c in clips if c["side"] == side]
        sims = (vec.transform([comparable(normalise_numbers(c["evidence"])) for c in cs]) @ L[side_idx[side]].T).tocsr()
        for row, c in enumerate(cs):
            base = {**c, "line_id": None, "score": None, "alt_score": None, "alt_line_id": None, "margin": None, "control": None}
            own = own_idx.get((c["conversation"], c["turn"], side), [])
            if not comparable(c["evidence"]):
                results.append({**base, "decision": "no_match", "why": "empty_draft"})
                continue
            if not own:
                results.append({**base, "decision": "no_match", "why": "no_own_line"})
                continue
            s_own, i_own = max((similarity(c["evidence"], lines[i]["text"]), i) for i in own)
            own_texts = {comp[i] for i in own}
            r = sims.getrow(row).toarray().ravel()
            top = side_idx[side][np.argsort(-r)[:TOP_K]]
            s_alt, i_alt = max(((similarity(c["evidence"], lines[i]["text"]), int(i)) for i in top if comp[i] not in own_texts),
                               default=(0.0, None))
            # control: the same turn/side in a random other conversation number (for --explore)
            rk = rng.choice(list(own_idx))
            ctrl = [i for i in own_idx[rk] if lines[i]["side"] == side and rk[0] != c["conversation"]]
            s_ctrl = max((similarity(c["evidence"], lines[i]["text"]) for i in ctrl), default=None)
            if s_own < threshold[side]:
                decision, why = "no_match", "below_threshold"
            elif s_own - s_alt < args.margin:
                decision, why = "ambiguous", "margin"
            else:
                decision, why = "matched", ""
            results.append({**base, "decision": decision, "why": why, "line_id": int(i_own), "score": round(s_own, 3),
                            "alt_score": round(s_alt, 3), "alt_line_id": i_alt, "margin": round(s_own - s_alt, 3),
                            "control": None if s_ctrl is None else round(s_ctrl, 3)})

    if args.explore:
        for b in ("Q1", "Q2", "Q3"):
            for side in ("A", "C"):
                rs = [r for r in results if r["batch"] == b and r["side"] == side and r["score"] is not None and r["control"] is not None]
                if rs:
                    o = np.array([r["score"] for r in rs]); k = np.array([r["control"] for r in rs])
                    print(f"{b} {side}: n={len(rs):>4}  own line median {np.median(o):.2f}, >= {threshold[side]}: {np.mean(o >= threshold[side]):5.1%}"
                          f"   | random conversation median {np.median(k):.2f}, >= {threshold[side]}: {np.mean(k >= threshold[side]):5.1%} (false-accept rate if the own line were wrong)")
        return 0

    out = ROOT / ("data/work/labels/transcript_matches.jsonl" if args.model == "sravaani"
                  else f"data/work/labels/transcript_matches.{args.model}.jsonl")
    with w.open(out, "w", newline="\n") as f:
        for r in results:
            f.write(json.dumps({k: r[k] for k in ("id", "split", "batch", "side", "conversation", "turn", "duration",
                                                  "decision", "why", "score", "alt_score", "alt_line_id", "margin", "line_id")},
                               ensure_ascii=False) + "\n")
    print(f"rule: own (conversation, turn, side) line, score >= C {args.min_score_c} / A {args.min_score_a}, "
          f"margin >= {args.margin} over the best different line elsewhere")
    print(f"{'split':<6} {'side':<4} {'clips':>6} {'matched':>8} {'hours':>6} {'ambiguous':>10} {'no match':>9}  no-match reasons")
    for split in ("train", "dev", "test"):
        for side in ("A", "C"):
            rs = [r for r in results if r["split"] == split and r["side"] == side]
            if not rs:
                continue
            n = Counter(r["decision"] for r in rs)
            h = sum(r["duration"] for r in rs if r["decision"] == "matched") / 3600
            print(f"{split:<6} {side:<4} {len(rs):>6} {n['matched']:>8} {h:6.2f} {n['ambiguous']:>10} {n['no_match']:>9}  "
                  f"{dict(Counter(r['why'] for r in rs if r['decision'] == 'no_match'))}")
    print("matched by batch:", dict(Counter(r["batch"] for r in results if r["decision"] == "matched")))
    if args.show:
        rng = random.Random(7)
        picks = rng.sample([r for r in results if r["decision"] == "matched" and r["split"] != "test"], args.show)
        print(f"\n{args.show} random matches (train/dev only; seed 7):")
        for k, r in enumerate(sorted(picks, key=lambda r: r["id"]), 1):
            ln = lines[r["line_id"]]
            print(f"{k:>2}. {r['id']:<15} {r['side']} score {r['score']:.2f} (best other {r['alt_score']:.2f})")
            print(f"      draft     : {DIGITS.sub('####', r['draft'])}")
            print(f"      transcript: {DIGITS.sub('####', ln['text'])}")
    print(f"saved {out.relative_to(ROOT)}")
    w.done()
    return 0


if __name__ == "__main__":
    sys.exit(main())
