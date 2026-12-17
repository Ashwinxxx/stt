"""Amount-unit safety net: a clear near-miss of "crore" / "lakh" right AFTER a number becomes the unit.

    two crows -> two crores      fifty lack -> fifty lakh      ಎರಡು cross -> ಎರಡು crores      5 lacs -> 5 lakhs

Only when the word before is a number: digits ("5", "2.5"), an English or Kannada number word ("two", "fifty",
"hundred", "ಎರಡು", clipped "ಐದ್"), or "half". Without a number before, nothing changes ("the crows", "good luck",
"cross check"). A Kannada suffix glued to the word is kept ("crowsಗೆ" -> "croresಗೆ"). Not a replacement for decoding
with loan-word boosting (since removed): a small, tested rule for the misses seen in real tests
(2026-11-13: crores heard as "crows" after "two", tests/regression/real_mistakes.yaml rm001; 2026-11-04: "four
crows" / "four cross").
"""
import re
import unicodedata

from kanglish_stt.numbers import word_value

# near-miss -> unit (plural forms keep the plural); only these exact spellings, lowercase
NEAR_MISS = {"crows": "crores", "cross": "crores", "cores": "crores", "crow": "crore",
             "lack": "lakh", "luck": "lakh", "lac": "lakh", "lacks": "lakhs", "lucks": "lakhs", "lacs": "lakhs"}
_PUNCT = ".,?!;:\"'()[]…"
_NUM_EXTRA = {"half"}


def _core(word: str) -> tuple[str, str, str]:
    """(leading punctuation, Latin / digit core, rest: Kannada suffix and trailing punctuation)."""
    w = unicodedata.normalize("NFC", word)
    lead = w[: len(w) - len(w.lstrip(_PUNCT))]
    m = re.match(r"([0-9A-Za-z.]*[0-9A-Za-z])(.*)$", w[len(lead):], re.S)
    return (lead, m.group(1), m.group(2)) if m else (lead, "", w[len(lead):])


def is_number(word: str) -> bool:
    w = unicodedata.normalize("NFC", word).strip(_PUNCT).lower()
    if not w:
        return False
    if re.fullmatch(r"\d+([.,]\d+)?", w) or w in _NUM_EXTRA:
        return True
    v = word_value(w)
    if v is None and w.endswith("್"):  # clipped Kannada number: ಐದ್ -> ಐದು
        v = word_value(w[:-1] + "ು")
    return v is not None and v[1] in ("small", "hundred")


def fix_units(text: str) -> tuple[str, int]:
    """(text with near-miss units after a number replaced, number of words changed)."""
    words = (text or "").split()
    n = 0
    for i in range(1, len(words)):
        lead, core, rest = _core(words[i])
        unit = NEAR_MISS.get(core.lower()) if core else None
        if unit and not lead and is_number(words[i - 1]):
            words[i] = unit + rest
            n += 1
    return " ".join(words), n
