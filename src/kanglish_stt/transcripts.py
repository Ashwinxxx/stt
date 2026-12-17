"""Parse the existing transcripts (Google Docs PDFs in data/raw/transcripts_raw/, read-only) into turn lines.

PDF text extraction (pypdf) has two systematic problems with these files:
  1. one word per line, and Latin/Kannada parts of one word split ("Runamarga" / "ದಿಂದ"): lines are rebuilt from
     the "Conversation N" / "Turn K" / "Agent :" / "Customer :" markers.
  2. Kannada glyphs in visual order: in a conjunct the vowel sign comes before virama+consonant
     ("ನಮಸಾ್ಕರ" for ನಮಸ್ಕಾರ, "ಬೇಕಿತು್ತ" for ಬೇಕಿತ್ತು). repair_kannada() moves it back and NFC recombines
     split vowels (ೆ + ೕ -> ೇ). Missing glyphs come out as NUL and can't be repaired: such lines are marked.
"""
import re
import unicodedata

VIRAMA = "್"
# dependent vowel signs and length marks that the PDF puts before a following virama+consonant
_SIGN = "[ಾ-ೄೆ-ೈೊ-ೌೕೖ]"
_CONS = "[ಕ-ಹೞ]"
_REORDER = re.compile(f"({_SIGN}+)((?:{VIRAMA}{_CONS})+)")


def repair_kannada(text: str) -> str:
    prev = None
    while prev != text:
        prev, text = text, _REORDER.sub(lambda m: m.group(2) + m.group(1), text)
    return unicodedata.normalize("NFC", text)


MARKER = re.compile(r"^(Conversation|Turn|Agent|Customer)$", re.IGNORECASE)


def parse_extracted(text: str, doc: str) -> list[dict]:
    """Tokens (one per line) -> [{doc, conversation, turn, side, text, damaged}] in document order."""
    tokens = [t.strip() for t in text.splitlines()]
    tokens = [t for t in tokens if t and not set(t) <= {"="}]
    rows, conv, turn, side, buf = [], None, None, None, []

    def flush():
        nonlocal buf
        if side and buf:
            raw = " ".join(buf)
            rows.append({"doc": doc, "conversation": conv, "turn": turn, "side": side,
                         "text": _join_tokens(repair_kannada(raw.replace("\x00", ""))), "damaged": "\x00" in raw})
        buf = []

    i = 0
    while i < len(tokens):
        t = tokens[i]
        nxt = tokens[i + 1] if i + 1 < len(tokens) else ""
        m = re.fullmatch(r"(Conversation|Turn)\s*(\d+)?", t, re.IGNORECASE)
        if m:
            num = m.group(2) or (nxt if nxt.isdigit() else None)
            if num is not None:
                flush()
                side = None
                if m.group(1).lower() == "conversation":
                    conv, turn = int(num), 1
                else:
                    turn = int(num)
                i += 1 if m.group(2) else 2
                continue
        m = re.fullmatch(r"(Agent|Customer)\s*:?(.*)", t, re.IGNORECASE)
        if m and (t.endswith(":") or nxt == ":" or ":" in t):
            flush()
            new_side = "A" if m.group(1).lower() == "agent" else "C"
            if side == "C" and new_side == "A":
                turn = (turn or 0) + 1  # Agent right after Customer with no "Turn K" header: next turn
            side = new_side
            rest = m.group(2).strip()
            if rest:
                buf.append(rest)
            i += 2 if (nxt == ":" and not t.endswith(":") and ":" not in t) else 1
            continue
        buf.append(t)
        i += 1
    flush()
    return rows


def to_style(text: str, latin_vocab: set[str]) -> tuple[str, list[str]]:
    """Convert a repaired transcript line to STYLE_GUIDE form. Returns (text, issues); any issue = not usable as a label.

    - Latin word + separate bound Kannada suffix -> joined (WhatsApp ಗೆ -> WhatsAppಗೆ, §5)
    - English words lowercased when the models write them lowercase (latin_vocab); acronyms (all caps) and
      domain-term brands keep their casing; other capitalised words (probably names) are left as they are
    - domain_terms.yaml spellings, Kannada-script loanwords and script checks via kanglish_stt.cleanup.clean
    Issues: digits (spoken form unknown: English or Kannada number words), damaged extraction, other-script / mid-word.
    """
    from kanglish_stt.cleanup import SUFFIXES, clean, loanword_maps, script_of

    issues = []
    if re.search(r"\b(Agent|Customer)\s*:", text) or "+++" in text:
        issues.append("extraction_glitch")
        text = re.sub(r"\+{2,}", "", text)
    if re.search(r"\d", text):
        issues.append("digits")
    _, casing = loanword_maps()
    words = text.split()
    out = []
    for w in words:
        core = w.strip(".,?!;:()\"'")
        if out and w in SUFFIXES and script_of(out[-1][-1]) == "latin":  # previous word ends in a Latin letter
            out[-1] = out[-1] + w
            continue
        if core.isascii() and core.isalpha():
            if core.lower() in casing:
                w = w.replace(core, casing[core.lower()])
            elif not (core.isupper() and len(core) > 1) and core.lower() in latin_vocab:
                w = w.replace(core, core.lower())
        out.append(w)
    c = clean(" ".join(out))
    if c.status == "rejected":
        issues += c.reasons
    return c.text, issues


def _join_tokens(s: str) -> str:
    s = re.sub(r"\s+([.,?!;:])", r"\1", s)             # no space before punctuation
    s = re.sub(r"([₹])\s+", r"\1", s)
    return " ".join(s.split())
