"""The period an amount is said for (owner 2026-11-21): "per month" vs "per year", as a small closed grammar, generated
like the amount-unit vocabulary (kanglish_stt.numbers) instead of a cue list.

    period_of("ತಿಂಗಳಿಗೆ ಐವತ್ತು ಸಾವಿರ")        -> "month"
    period_of("ಹೋದ ವರ್ಷ ಎರಡು ಕೋಟಿ turnover")   -> "year"
    period_of("annual turnover 2 crore")      -> "year"
    period_of("ಎರಡು ವರ್ಷದಿಂದ salary 50 ಸಾವಿರ") -> None   (a duration, not a period)
    period_of("monthly 5 lakh, yearly 60 lakh") -> None  (both: unclear, never guessed)

Grammar, per period (month / year):
  - Kannada: the noun stem with its case endings, generated (ತಿಂಗಳು / ತಿಂಗಳಿಗೆ / ತಿಂಗಳ / ತಿಂಗಳಲ್ಲಿ / ತಿಂಗಳಿಂದ;
    ವರ್ಷ / ವರ್ಷಕ್ಕೆ / ವರ್ಷದ / ವರ್ಷದಲ್ಲಿ / ವರ್ಷದಿಂದ), the same in romanised spelling (tingalige, varshakke ...).
    The dative ("for each": ತಿಂಗಳಿಗೆ, ವರ್ಷಕ್ಕೆ) and the Kannada nominative / genitive / locative ("ಹೋದ ವರ್ಷ",
    "ತಿಂಗಳ salary") are a period; English nouns only after "per / a / every" or "last / this"; the ablative
    ("since": ವರ್ಷದಿಂದ) and a noun right after a count ("ಎರಡು ವರ್ಷ", "3 years") are durations, never a period.
  - English: the adjectives (monthly, yearly, annual, annually), "per / a / every / each" + noun, "last / this /
    previous" + noun, and the abbreviations (pm, p.m., pa, p.a., per annum, lpa, ctc).
"""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

# noun stems: (Kannada stem before the case ending, its nominative, romanised stems)
_NOUNS = {"month": ("ತಿಂಗಳ", "ತಿಂಗಳು", ("tingal", "thingal")),
          "year": ("ವರ್ಷ", "ವರ್ಷ", ("varsh", "varush"))}
# Kannada case endings by role. A stem ending in a consonant + inherent a (ವರ್ಷ) takes ಕ್ಕೆ / ದ; ತಿಂಗಳ takes ಿಗೆ / ಿನ.
_KN_CASES = {"month": {"dative": ["ಿಗೆ", "ಿಗ್"], "genitive": ["", "ಿನ"], "locative": ["ಲ್ಲಿ", "ಲಿ"],
                       "ablative": ["ಿಂದ", "ಿಂದಲೂ"]},
             "year": {"dative": ["ಕ್ಕೆ", "ಕ್ಕ್"], "genitive": ["ದ"], "locative": ["ದಲ್ಲಿ", "ದಲಿ"],
                      "ablative": ["ದಿಂದ", "ದಿಂದಲೂ"]}}
_ROMAN_CASES = {"month": {"dative": ["ige", "ig"], "genitive": ["a", "ina"], "locative": ["alli", "ali"],
                          "ablative": ["inda"]},
                "year": {"dative": ["akke", "kke", "ke"], "genitive": ["ada"], "locative": ["adalli", "dalli"],
                         "ablative": ["adinda", "dinda"]}}
_EN_NOUNS = {"month": ("month", "months", "mon"), "year": ("year", "years", "yr", "yrs")}
_EN_ADJ = {"month": ("monthly", "pm", "p.m", "p.m."), "year": ("yearly", "annual", "annually", "pa", "p.a", "p.a.",
                                                               "lpa", "ctc", "per annum", "annum")}
_EN_DISTRIBUTIVE = ("per", "a", "every", "each")
_POINTING = ("ಹೋದ", "ಕಳೆದ", "ಈ", "ಮುಂದಿನ", "hoda", "kaleda", "ee", "last", "this", "previous", "past", "current")


@lru_cache(maxsize=1)
def forms() -> dict:
    """{word: (period, role)}; role: dative (a period by itself) / plain (needs context) / ablative (a duration)."""
    out = {}
    for period, (stem, nom, romans) in _NOUNS.items():
        out[unicodedata.normalize("NFC", nom)] = (period, "plain")
        for role, ends in _KN_CASES[period].items():
            for e in ends:
                w = unicodedata.normalize("NFC", stem + e)
                out.setdefault(w, (period, "dative" if role == "dative" else
                                   "ablative" if role == "ablative" else "plain"))
        for r in romans:
            out.setdefault(r + "u", (period, "plain"))
            out.setdefault(r + "a", (period, "plain"))
            for role, ends in _ROMAN_CASES[period].items():
                for e in ends:
                    out.setdefault(r + e, (period, "dative" if role == "dative" else
                                           "ablative" if role == "ablative" else "plain"))
        for n in _EN_NOUNS[period]:
            out.setdefault(n, (period, "plain"))
        for a in _EN_ADJ[period]:
            out.setdefault(a, (period, "dative"))
    return out


def fold(text: str) -> str:
    """Dotted abbreviations of the grammar ("p.a.", "p.m") -> their plain form ("pa", "pm"), before a text is split
    into clauses at full stops."""
    for w in sorted((w for w in forms() if "." in w), key=len, reverse=True):
        text = re.sub(r"(?<![\w.])" + re.escape(w) + r"(?![\w])", w.replace(".", ""), text, flags=re.IGNORECASE)
    return text


def _is_count(w: str) -> bool:
    """A count before a period noun makes a duration ("ಎರಡು ವರ್ಷ", "3 years"): a number below 100. An amount
    ("150000 ವರ್ಷಕ್ಕೆ") or a unit word ("lakh per annum") does not."""
    from kanglish_stt.numbers import word_value
    if re.fullmatch(r"\d+(?:\.\d+)?", w):
        return float(w) < 100
    v = word_value(w)
    return bool(v) and v[1] == "small" and v[0] < 100


def period_of(text: str) -> str | None:
    """"month" / "year" when the words say the amount is per month / per year (or for last / this month / year);
    None when no period is said, only durations are, or both periods are (unclear: the brain asks, never guesses)."""
    t = unicodedata.normalize("NFC", (text or "").lower())
    t = t.replace("per annum", "per_annum")
    ws = [w.strip(".,?!;:\"'()") for w in t.split()]
    ws = [("per annum" if w == "per_annum" else w) for w in ws if w]
    f = forms()
    found = set()
    for i, w in enumerate(ws):
        hit = f.get(w)
        if hit is None:
            continue
        period, role = hit
        prev = ws[i - 1] if i else ""
        if role == "ablative" or (prev and _is_count(prev)):
            continue                                      # "ವರ್ಷದಿಂದ", "ಎರಡು ವರ್ಷ", "3 years": a duration
        if role == "dative" or prev in _EN_DISTRIBUTIVE or prev in _POINTING:
            found.add(period)
            continue
        if role == "plain" and re.search(r"[ಀ-೿]", w):
            found.add(period)                             # "ವರ್ಷ ಐವತ್ತು ಲಕ್ಷ", "ತಿಂಗಳ salary": no count in front
    return found.pop() if len(found) == 1 else None
