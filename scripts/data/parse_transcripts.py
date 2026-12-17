"""Extract and parse the existing transcripts (data/raw/transcripts_raw/*.pdf, read-only) into turn lines.

    .venv\\Scripts\\python.exe scripts\\data\\parse_transcripts.py

Writes data/work/transcripts/<doc>.extracted.txt (raw pypdf text) and data/work/transcripts/lines.jsonl:
  {"line_id", "doc", "conversation", "turn", "side", "text" (glyph-repaired), "damaged"}
See kanglish_stt.transcripts for the extraction problems and the repair. Prints counts only.
"""
import json
import sys
from collections import Counter
from pathlib import Path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from kanglish_stt.transcripts import parse_extracted  # noqa: E402

RAW = ROOT / "data/raw/transcripts_raw"
OUT = ROOT / "data/work/transcripts"


def main() -> int:
    import argparse

    from kanglish_stt.dryrun import Out
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    Out.add_flag(ap)
    out = Out(ap.parse_args().write)
    out.mkdir(OUT)
    rows = []
    for pdf in sorted(RAW.glob("*.pdf")):
        extracted = OUT / f"{pdf.stem}.extracted.txt"
        if not extracted.exists() or extracted.stat().st_mtime < pdf.stat().st_mtime:
            txt = "\n".join(p.extract_text() or "" for p in PdfReader(str(pdf)).pages)
            out.text(extracted, txt)                 # a dry run parses the text it would have saved
        else:
            txt = extracted.read_text(encoding="utf-8")
        doc_rows = parse_extracted(txt, pdf.stem)
        print(f"{pdf.name}: {len(doc_rows)} lines (A {sum(r['side'] == 'A' for r in doc_rows)}, "
              f"C {sum(r['side'] == 'C' for r in doc_rows)}), {len({r['conversation'] for r in doc_rows})} conversations, "
              f"damaged (lost glyphs) {sum(r['damaged'] for r in doc_rows)}")
        rows += doc_rows
    for i, r in enumerate(rows):
        r["line_id"] = i
    with out.open(OUT / "lines.jsonl", "w", newline="\n") as f:
        for r in rows:
            f.write(json.dumps({"line_id": r["line_id"], **{k: r[k] for k in r if k != "line_id"}}, ensure_ascii=False) + "\n")
    keys = Counter((r["conversation"], r["turn"], r["side"]) for r in rows)
    print(f"total {len(rows)} lines; (conversation, turn, side) keys {len(keys)}, keys with >1 line {sum(n > 1 for n in keys.values())}")
    print(f"{'saved' if out.write else 'would save'} {(OUT / 'lines.jsonl').relative_to(ROOT)}")
    out.done()
    return 0


if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]):   # answer --help without doing any work (tests/unit/test_script_help_safety.py)
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
