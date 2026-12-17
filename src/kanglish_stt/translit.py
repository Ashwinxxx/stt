"""Kannada -> rough Latin romanisation, ONLY for comparing texts across scripts (model agreement, script matching).

Never used to produce labels. Deliberately lossy: long/short vowels and retroflex/dental pairs collapse, so that
"ಲೋನ್" ~ "lon" ~ "loan" and two models writing the same word in different scripts compare as close.
"""
import unicodedata

_VOWELS = {"ಅ": "a", "ಆ": "a", "ಇ": "i", "ಈ": "i", "ಉ": "u", "ಊ": "u", "ಋ": "ru", "ಎ": "e", "ಏ": "e",
           "ಐ": "ai", "ಒ": "o", "ಓ": "o", "ಔ": "au"}
_SIGNS = {"ಾ": "a", "ಿ": "i", "ೀ": "i", "ು": "u", "ೂ": "u", "ೃ": "ru", "ೆ": "e", "ೇ": "e", "ೈ": "ai",
          "ೊ": "o", "ೋ": "o", "ೌ": "au"}
_CONS = {"ಕ": "k", "ಖ": "k", "ಗ": "g", "ಘ": "g", "ಙ": "n", "ಚ": "c", "ಛ": "c", "ಜ": "j", "ಝ": "j", "ಞ": "n",
         "ಟ": "t", "ಠ": "t", "ಡ": "d", "ಢ": "d", "ಣ": "n", "ತ": "t", "ಥ": "t", "ದ": "d", "ಧ": "d", "ನ": "n",
         "ಪ": "p", "ಫ": "f", "ಬ": "b", "ಭ": "b", "ಮ": "m", "ಯ": "y", "ರ": "r", "ಱ": "r", "ಲ": "l", "ಳ": "l",
         "ೞ": "l", "ವ": "v", "ಶ": "s", "ಷ": "s", "ಸ": "s", "ಹ": "h"}
_DIGITS = {chr(0x0CE6 + i): str(i) for i in range(10)}
VIRAMA, ANUSVARA, VISARGA = "್", "ಂ", "ಃ"


def romanize(text: str) -> str:
    """Lowercase Latin approximation of mixed Kannada/Latin text."""
    out = []
    pending_a = False  # consonant waiting for its inherent vowel
    for ch in unicodedata.normalize("NFC", text):
        if ch in _CONS:
            if pending_a:
                out.append("a")
            out.append(_CONS[ch])
            pending_a = True
            continue
        if ch in _SIGNS:
            out.append(_SIGNS[ch])
        elif ch == VIRAMA:
            pass
        elif ch in (ANUSVARA,):
            if pending_a:
                out.append("a")
            out.append("m")
        elif ch == VISARGA:
            if pending_a:
                out.append("a")
            out.append("h")
        else:
            if pending_a:
                out.append("a")
            if ch in _VOWELS:
                out.append(_VOWELS[ch])
            elif ch in _DIGITS:
                out.append(_DIGITS[ch])
            elif ch in ("‌", "‍"):
                pass
            else:
                out.append(ch.lower())
        pending_a = False
    if pending_a:
        out.append("a")
    return "".join(out)


def comparable(text: str) -> str:
    """Romanised, letters/digits/spaces only, single spaces: the form both sides are compared in."""
    r = romanize(text)
    r = "".join(c if c.isalnum() else " " for c in r)
    return " ".join(r.split())


def char_error_rate(ref: str, hyp: str) -> float:
    """Levenshtein distance / len(ref) on characters (0 = identical)."""
    if not ref:
        return 0.0 if not hyp else 1.0
    prev = list(range(len(hyp) + 1))
    for i, rc in enumerate(ref, 1):
        cur = [i]
        for j, hc in enumerate(hyp, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (rc != hc)))
        prev = cur
    return prev[-1] / len(ref)


def similarity(a: str, b: str) -> float:
    """Symmetric 0..1 similarity of two texts in any mix of Kannada/Latin script."""
    ca, cb = comparable(a), comparable(b)
    if not ca and not cb:
        return 1.0
    longer, shorter = (ca, cb) if len(ca) >= len(cb) else (cb, ca)
    return max(0.0, 1.0 - char_error_rate(longer, shorter))
