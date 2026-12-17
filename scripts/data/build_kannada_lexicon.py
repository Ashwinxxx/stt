"""Data-driven Kannada lexicon for back-transliteration: every Kannada-script word we have, with how often it is used as
Kannada and how often the data marks it as an English word. Regenerate whenever the data changes:

    .venv\\Scripts\\python.exe -X utf8 scripts\\data\\build_kannada_lexicon.py

Sources (CPU, text only):
  iv      IndicVoices Kannada TRAIN split (data/external/indicvoices_kn/kannada/train-*.parquet; dev_natural_kn comes
          from the separate valid split). Kannada uses: words of `verbatim`. English uses: IndicVoices tags an English
          word in `unsanitized_normalized` as "ಆರ್ಡರ್ [order]"; a tag counts only when it sounds like the word before it
          (or that word's stem before a Kannada case suffix: "ಲೋನ್ಗೆ [loan]")
          (phonetic similarity >= GLOSS_SIM, so noise tags such as [noise] / [uhh] never count), and that word is
          then moved from the Kannada to the English count.
  labels  our training labels (data/work/manifests/auto_v6/train_tel.jsonl, one per clip id; leakage-guarded). The
          STYLE_GUIDE writes English in Latin, so a Kannada-script word here is used as Kannada.
  script  role-play script lines (data/work/transcripts/lines.jsonl) EXCEPT every line whose text is a reference of a
          locked test set or of a dev set (tuning and test words must not come from their own references).
No hand-written list is read. Output: data/work/labels/kannada_lexicon_auto.json (git-ignored: built from transcripts)
{word: [kannada_uses, english_uses]}; counts only to experiments/<today>_kannada_lexicon.json.
"""
import json
import re
import sys
import unicodedata
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from kanglish_stt.backtranslit import _edit, en_key, kn_key  # noqa: E402
from kanglish_stt.cleanup import PUNCT_STRIP, SUFFIXES, script_of  # noqa: E402
from kanglish_stt.manifest import read_manifest  # noqa: E402
from kanglish_stt.scoring import normalise  # noqa: E402
from kanglish_stt.split_guard import load_locks  # noqa: E402

OUT = ROOT / "data/work/labels/kannada_lexicon_auto.json"
IV = ROOT / "data/external/indicvoices_kn/kannada"
TAGGED = re.compile(r"(\S+)\s+\[([A-Za-z][A-Za-z' .-]*)\]")
GLOSS_SIM = 0.5
DEVS = [ROOT / "data/work/manifests/auto_v2/dev_script_tel.jsonl",
        ROOT / "data/work/manifests/external/dev_natural_kn_tel.jsonl"]


def kn_word(w: str) -> str | None:
    c = unicodedata.normalize("NFC", w).strip(PUNCT_STRIP)
    return c if c and not c.isdigit() and all(script_of(ch) in ("kannada", "neutral") for ch in c) \
        and any("ಀ" <= ch <= "೿" for ch in c) else None


def sounds_like(kn: str, en: str) -> bool:
    """The tag is this word, or this word's stem before a Kannada case suffix (ಲೋನ್ಗೆ [loan])."""
    b = en_key(re.sub(r"[^a-z]", "", en.lower()))
    for w in [kn] + [kn[:-len(s)] for s in SUFFIXES if kn.endswith(s) and len(kn) > len(s)]:
        a = kn_key(w)
        if a and b and 1 - _edit(a, b) / max(len(a), len(b)) >= GLOSS_SIM:
            return True
    return False


def main() -> int:
    import argparse

    from kanglish_stt.dryrun import Out
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    Out.add_flag(ap)
    out = Out(ap.parse_args().write)
    import pyarrow.parquet as pq
    kn, en = Counter(), Counter()
    src = Counter()
    for f in sorted(IV.glob("train-*.parquet")):
        for r in pq.read_table(f, columns=["verbatim", "unsanitized_normalized"]).to_pylist():
            words = [w for w in (kn_word(x) for x in (r["verbatim"] or "").split()) if w]
            kn.update(words)
            src["iv"] += len(words)
            vset = Counter(words)
            for m in TAGGED.finditer(r["unsanitized_normalized"] or ""):
                w = kn_word(m.group(1))
                if w and sounds_like(w, m.group(2)):
                    en[w] += 1
                    src["iv_english_tags"] += 1
                    if vset[w] > 0:  # the verbatim occurrence was the English word: not a Kannada use
                        vset[w] -= 1
                        kn[w] -= 1
    seen = set()
    for r in read_manifest(ROOT / "data/work/manifests/auto_v6/train_tel.jsonl"):
        if r["id"] in seen:
            continue
        seen.add(r["id"])
        words = [w for w in (kn_word(x) for x in r["text"].split()) if w]
        kn.update(words)
        src["labels"] += len(words)
    held = set()
    for lock in load_locks().values():
        held |= {normalise(e["text"]) for e in read_manifest(ROOT / lock["split_dir"] / "test_tel.jsonl")}
    for d in DEVS:
        held |= {normalise(e["text"]) for e in read_manifest(d)}
    dropped = 0
    for l in open(ROOT / "data/work/transcripts/lines.jsonl", encoding="utf-8"):
        t = json.loads(l)["text"]
        if normalise(t) in held:
            dropped += 1
            continue
        words = [w for w in (kn_word(x) for x in t.split()) if w]
        kn.update(words)
        src["script"] += len(words)
    lex = {w: [max(0, kn[w]), en[w]] for w in set(kn) | set(en) if kn[w] > 0 or en[w] > 0}
    out.mkdir(OUT.parent)
    out.text(OUT, json.dumps(lex, ensure_ascii=False))
    summary = {"words": len(lex), "word_tokens_by_source": dict(src), "script_lines_dropped_as_dev_or_test": dropped,
               "words_with_english_tags": sum(1 for v in lex.values() if v[1]),
               "words_by_min_kannada_uses": {t: sum(1 for v in lex.values() if v[0] >= t) for t in (1, 2, 3, 5, 10, 20, 50)},
               "gloss_sim": GLOSS_SIM}
    out.text(ROOT / f"experiments/{date.today().isoformat()}_kannada_lexicon.json", json.dumps(summary, indent=1))
    print(json.dumps(summary, indent=1))
    out.done()
    return 0


if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]):   # answer --help without doing any work (tests/unit/test_script_help_safety.py)
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
