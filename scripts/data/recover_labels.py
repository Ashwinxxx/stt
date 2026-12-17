"""Steps 2a-2c: recover more train/dev labels from the matched role-play script.

    .venv\\Scripts\\python.exe scripts\\data\\recover_labels.py --examples 20

For every train/dev clip matched (or ambiguous) to its own script line (scripts/data/match_transcripts.py):
  base   script line in STYLE_GUIDE form (kanglish_stt.transcripts.to_style); original kept
  2a     digits -> the draft's spoken number words of the same value (kanglish_stt.numbers.recover_digits)
  2b     formal -> spoken Kannada forms from a substitution table learned over train/dev (kanglish_stt.spoken),
         applied only where this clip's draft has the spoken form
  2c     ambiguous clips re-scored with the same table + number normalisation applied to BOTH the own line and the rival
         line (adapting only the own line would bias the score); accepted if score >= threshold and margin >= 0.05
IndicConformer as helper (decision 2026-11-03; its train/dev drafts only, never test):
  tie-break  SraVaani-ambiguous or below-threshold Q3 clips are accepted ("matched_by_agreement") when IndicConformer's
             draft matches the own line on its own (same threshold + margin, scripts/data/match_transcripts.py --model
             indicconformer) AND SraVaani doesn't contradict (its own line scores >= the rival line). Q3 only: Q2/Q1 show
             no script correspondence.
  digits     unresolved numbers also tried against IndicConformer's draft (value-checked)
  spoken     a table swap is confirmed by either model's draft
  names      Latin names -> IndicConformer's Kannada spelling where the script line supports it (kanglish_stt.spoken.apply_names)
label_source: "matched_transcript" (script only) or "script+draft" (any draft-derived change). Test clips are not touched.
Writes data/work/labels/script_labels.jsonl and data/work/labels/spoken_table.json. --examples prints texts (digits masked).
--evidence sv1_A (2026-11-05): the fine-tuned model's drafts and matches (transcript_matches.sv1_A.jsonl) are the primary
evidence instead of SraVaani-0.5's; same thresholds; writes script_labels.sv1_A.jsonl / spoken_table.sv1_A.json.
"""
import argparse
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from kanglish_stt.numbers import normalise_numbers, recover_digits  # noqa: E402
from kanglish_stt.cleanup import clean  # noqa: E402
from kanglish_stt.dryrun import Out  # noqa: E402
from kanglish_stt.spoken import apply_names, apply_spoken, build_table  # noqa: E402
from kanglish_stt.translit import similarity  # noqa: E402
from kanglish_stt.transcripts import to_style  # noqa: E402

LABELS = ROOT / "data/work/labels"
DIGITS = re.compile(r"[0-9೦-೯]{4,}")
THRESHOLD = {"C": 0.65, "A": 0.70}
MARGIN = 0.05


def load(path):
    return {r["clip_id"]: r for r in (json.loads(l) for l in open(path, encoding="utf-8") if l.strip())}


def table_form(text: str, table: dict) -> str:
    """Apply the substitution table everywhere (no per-clip check): used only to re-score fairly in 2c."""
    return " ".join(table.get(w.strip(".,?!;:"), w) for w in text.split())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--examples", type=int, default=20)
    ap.add_argument("--evidence", default="sravaani", help="whose drafts and matches are the primary evidence")
    Out.add_flag(ap)
    args = ap.parse_args()
    out = Out(args.write)

    lines = [json.loads(l) for l in open(ROOT / "data/work/transcripts/lines.jsonl", encoding="utf-8")]
    suffix = "" if args.evidence == "sravaani" else f".{args.evidence}"
    matches = [json.loads(l) for l in open(LABELS / f"transcript_matches{suffix}.jsonl", encoding="utf-8")]
    for m in matches:  # the matcher records below-threshold as decision "no_match" with why "below_threshold"
        if m["decision"] == "no_match" and m["why"] == "below_threshold":
            m["decision"] = "below_threshold"
    matches = [m for m in matches if m["split"] in ("train", "dev") and m["decision"] in ("matched", "ambiguous", "below_threshold")]
    ic_path = LABELS / "transcript_matches.indicconformer.jsonl"
    ic_match = {r["id"]: r for r in (json.loads(l) for l in open(ic_path, encoding="utf-8"))} if ic_path.exists() else {}
    evidence, sv_raw, ic_raw, latin = {}, {}, {}, Counter()
    for split in ("train", "dev"):
        raw = load(ROOT / f"data/work/drafts/{args.evidence}/{split}.jsonl")
        cl = load(ROOT / f"data/work/drafts/{args.evidence}/{split}.clean.jsonl")
        for cid, d in raw.items():
            evidence[cid] = cl[cid]["text"] if cl[cid]["status"] != "rejected" else d["text"]
            sv_raw[cid] = d["text"]
            latin.update(w for w in d["text"].split() if w.isascii() and w.isalpha() and w.islower())
        ic_file = ROOT / f"data/work/drafts/indicconformer/{split}.jsonl"
        if ic_file.exists():
            ic_raw.update({cid: d["text"] for cid, d in load(ic_file).items()})
    vocab = {w for w, n in latin.items() if n >= 3}
    draft_freq = Counter(w.strip(".,?!;:") for t in evidence.values() for w in t.split())
    backconvert = json.loads((LABELS / "backconvert.json").read_text(encoding="utf-8")) if (LABELS / "backconvert.json").exists() else {}
    ic_ev = {cid: clean(t, extra_map=backconvert).text for cid, t in ic_raw.items()}

    style_cache = {}

    def style(line_id):
        if line_id not in style_cache:
            style_cache[line_id] = to_style(lines[line_id]["text"], vocab)
        return style_cache[line_id]
    styled = {m["id"]: style(m["line_id"]) for m in matches}
    import yaml
    rejected = {tuple(p) for p in yaml.safe_load((ROOT / "configs/spoken_forms.yaml").read_text(encoding="utf-8"))["rejected"]}
    table = build_table([(styled[m["id"]][0], evidence[m["id"]]) for m in matches if m["decision"] == "matched"], draft_freq,
                        rejected)
    out.text(LABELS / f"spoken_table{suffix}.json", json.dumps(table, ensure_ascii=False, indent=1))

    rows = []
    for m in matches:
        decision, line_id = m["decision"], m["line_id"]
        icm = ic_match.get(m["id"])
        if (decision in ("ambiguous", "below_threshold") and m["batch"] == "Q3" and icm and icm["decision"] == "matched"
                and m["margin"] is not None and m["margin"] >= 0):  # tie-break by agreement
            decision, line_id = "matched_by_agreement", icm["line_id"]
        text, issues = style(line_id)
        if decision == "ambiguous" and m["alt_line_id"] is not None:  # 2c
            own = normalise_numbers(table_form(text, table))
            alt = normalise_numbers(table_form(to_style(lines[m["alt_line_id"]]["text"], vocab)[0], table))
            ev = normalise_numbers(evidence[m["id"]])
            s_own, s_alt = similarity(ev, own), similarity(ev, alt)
            decision = "matched_after_retry" if s_own >= THRESHOLD[m["side"]] and s_own - s_alt >= MARGIN else "ambiguous"
        if decision in ("ambiguous", "below_threshold"):
            continue
        recovered, recovered_ic = 0, 0
        if "digits" in issues:  # 2a: SraVaani's draft, then IndicConformer's for what is left
            text, recovered, unresolved = recover_digits(text, evidence[m["id"]])
            if unresolved and m["id"] in ic_raw:
                text, recovered_ic, unresolved = recover_digits(text, ic_raw[m["id"]])
            if unresolved == 0:
                issues = [i for i in issues if i != "digits"]
        swaps = []
        for draft in (ic_raw.get(m["id"], ""), evidence[m["id"]]):  # 2b: confirmed by either model's draft
            text, s = apply_spoken(text, draft, table)
            swaps += s
        text, names, names_dis = apply_names(text, ic_raw.get(m["id"], ""), sv_raw.get(m["id"], ""))
        if lines[line_id]["damaged"]:
            issues = issues + ["lost_glyphs"]
        rows.append({"id": m["id"], "split": m["split"], "side": m["side"], "duration": m["duration"],
                     "decision": decision, "line_id": line_id, "text_original": lines[line_id]["text"],
                     "text_script": style(line_id)[0], "text": text, "digits_recovered": recovered + recovered_ic,
                     "digits_from_ic": recovered_ic, "swaps": swaps, "names_from_ic": names, "names_disagreed": names_dis,
                     "issues": issues, "usable": not issues,
                     "label_source": "script+draft" if (recovered or recovered_ic or swaps or names) else "matched_transcript"})
    with out.open(LABELS / f"script_labels{suffix}.jsonl", "w", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    with_digits = [r for r in rows if "digits" in to_style(r["text_original"], vocab)[1]]
    print(f"spoken-form table: {len(table)} formal->spoken pairs learned from {sum(m['decision'] == 'matched' for m in matches)} matched clips")
    print(f"  most used: {Counter(s for r in rows for s in r['swaps']).most_common(8)}")
    print(f"2a digits: {len(with_digits)} clips had digits; fully recovered {sum(1 for r in with_digits if 'digits' not in r['issues'])}, "
          f"still unresolved {sum(1 for r in with_digits if 'digits' in r['issues'])}; number expressions recovered {sum(r['digits_recovered'] for r in rows)}")
    print(f"2b spoken forms: {sum(1 for r in rows if r['swaps'])} clips changed, {sum(len(r['swaps']) for r in rows)} words")
    print(f"2c ambiguous retried: {sum(m['decision'] == 'ambiguous' for m in matches)}, now matched "
          f"{sum(r['decision'] == 'matched_after_retry' for r in rows)}")
    tb = [r for r in rows if r["decision"] == "matched_by_agreement"]
    was = {m["id"]: m["decision"] for m in matches}
    print(f"tie-break by IndicConformer agreement (Q3): {len(tb)} clips "
          f"(from ambiguous {sum(was[r['id']] == 'ambiguous' for r in tb)}, from below-threshold {sum(was[r['id']] == 'below_threshold' for r in tb)}); "
          f"usable {sum(r['usable'] for r in tb)}, {sum(r['duration'] for r in tb if r['usable']) / 3600:.2f} h")
    print(f"digits recovered with IndicConformer's draft: {sum(r['digits_from_ic'] for r in rows)}")
    print(f"names -> IndicConformer's Kannada spelling: {sum(r['names_from_ic'] for r in rows)} names in "
          f"{sum(1 for r in rows if r['names_from_ic'])} clips; SraVaani's word disagreed for {sum(r['names_disagreed'] for r in rows)}")
    print(f"{'split':<6} {'side':<4} {'labelled':>9} {'hours':>6} {'script only':>12} {'script+draft':>13} {'not usable':>11}")
    for split in ("train", "dev"):
        for side in ("A", "C"):
            rs = [r for r in rows if r["split"] == split and r["side"] == side]
            ok = [r for r in rs if r["usable"]]
            print(f"{split:<6} {side:<4} {len(ok):>9} {sum(r['duration'] for r in ok) / 3600:6.2f} "
                  f"{sum(r['label_source'] == 'matched_transcript' for r in ok):>12} {sum(r['label_source'] == 'script+draft' for r in ok):>13} "
                  f"{len(rs) - len(ok):>11} {dict(Counter(i.split(':')[0] for r in rs for i in r['issues']))}")

    if args.examples:
        sd = [r for r in rows if r["usable"] and r["label_source"] == "script+draft"]
        rng = random.Random(11)
        picks = rng.sample(sd, min(args.examples, len(sd)))
        print(f"\n{len(picks)} random 'script+draft' examples (train/dev):")
        m_ = lambda s: DIGITS.sub("####", s)  # noqa: E731
        for k, r in enumerate(sorted(picks, key=lambda r: r["id"]), 1):
            what = (["digits " + str(r["digits_recovered"])] if r["digits_recovered"] else []) + \
                   [f"{a}->{b}" for a, b in r["swaps"]] + ([f"names {r['names_from_ic']}"] if r["names_from_ic"] else []) + \
                   ([r["decision"]] if r["decision"] != "matched" else [])
            print(f"{k:>2}. {r['id']:<15} {r['side']}  [{'; '.join(what)}]")
            print(f"      SraVaani      : {m_(evidence[r['id']])}")
            print(f"      IndicConformer: {m_(ic_raw.get(r['id'], ''))}")
            print(f"      script: {m_(r['text_script'])}")
            print(f"      label : {m_(r['text'])}")
    out.done()
    return 0


if __name__ == "__main__":
    sys.exit(main())
