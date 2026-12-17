"""Number words <-> values for Kanglish (Kannada + Indian English), used three ways:

  1. recover digits in script lines: a script number ("45 lakh", "₹2,00,000") is replaced by the SPOKEN words from the
     model draft only when the draft's number words have the same value (the draft decides English vs Kannada;
     the value check guards against a misheard number)
  2. normalise_numbers(): number words and digit expressions -> plain digits, for scoring and matching
  3. number accuracy: compare values, not spellings

Parsing only (no generation), so a form missing from the lexicon just isn't recovered; it can't produce a wrong word.
Lexicon: Kannada 0-99 (tens + unit sandhi: ಇಪ್ಪತ್ತೈದು), hundreds (ಇನ್ನೂರು, ಏಳುನೂರ), ಸಾವಿರ / ಲಕ್ಷ / ಕೋಟಿ,
"-ೂವರೆ" halves (ಒಂದೂವರೆ = 1.5), English one..ninety-nine, hundred, thousand, lakh, crore. Needs native-speaker check.
"""
import re
import unicodedata

_KN_UNITS = {"ಒಂದು": 1, "ಎರಡು": 2, "ಮೂರು": 3, "ನಾಲ್ಕು": 4, "ಐದು": 5, "ಆರು": 6, "ಏಳು": 7, "ಎಂಟು": 8, "ಒಂಬತ್ತು": 9}
_KN_TEENS = {"ಹತ್ತು": 10, "ಹನ್ನೊಂದು": 11, "ಹನ್ನೆರಡು": 12, "ಹದಿಮೂರು": 13, "ಹದಿನಾಲ್ಕು": 14, "ಹದಿನೈದು": 15,
             "ಹದಿನಾರು": 16, "ಹದಿನೇಳು": 17, "ಹದಿನೆಂಟು": 18, "ಹತ್ತೊಂಬತ್ತು": 19}
_KN_TENS = {"ಇಪ್ಪತ್ತು": 20, "ಮೂವತ್ತು": 30, "ನಲವತ್ತು": 40, "ನಲ್ವತ್ತು": 40, "ಐವತ್ತು": 50, "ಅರವತ್ತು": 60,
            "ಎಪ್ಪತ್ತು": 70, "ಎಂಬತ್ತು": 80, "ಎಂಭತ್ತು": 80, "ತೊಂಬತ್ತು": 90, "ತೊಂಭತ್ತು": 90}
_KN_HUNDREDS = {"ನೂರು": 100, "ಇನ್ನೂರು": 200, "ಮುನ್ನೂರು": 300, "ನಾನೂರು": 400, "ನಾನ್ನೂರು": 400, "ಐನೂರು": 500,
                "ಆರುನೂರು": 600, "ಆರ್ನೂರು": 600, "ಏಳುನೂರು": 700, "ಏಳ್ನೂರು": 700, "ಎಂಟುನೂರು": 800,
                "ಎಂಟ್ನೂರು": 800, "ಒಂಬೈನೂರು": 900, "ಒಂಬತ್ತುನೂರು": 900}
_KN_MULT = {"ಸಾವಿರ": 1000, "ಸಾವಿರದ": 1000, "ಸಾವ್ರ": 1000, "ಲಕ್ಷ": 100000, "ಲಕ್ಷದ": 100000, "ಲಕ್ಷಾ": 100000,
            "ಕೋಟಿ": 10000000}
_VOWEL_SIGN = {"ಒ": "ೊ", "ಎ": "ೆ", "ಐ": "ೈ", "ಆ": "ಾ", "ಏ": "ೇ"}

_EN_SMALL = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen "
                                         "fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_EN_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
_EN_MULT = {"thousand": 1000, "lakh": 100000, "lakhs": 100000, "lac": 100000, "lacs": 100000,
            "crore": 10000000, "crores": 10000000}


def _kannada_small() -> dict:
    small = {"ಸೊನ್ನೆ": 0, **_KN_UNITS, **_KN_TEENS, **_KN_TENS, **_KN_HUNDREDS}
    for tens, tv in _KN_TENS.items():
        stem = tens[:-1]  # drop the final ು: ಇಪ್ಪತ್ತು -> ಇಪ್ಪತ್ತ
        for unit, uv in _KN_UNITS.items():
            joined = stem + _VOWEL_SIGN[unit[0]] + unit[1:] if unit[0] in _VOWEL_SIGN else stem + unit
            small[unicodedata.normalize("NFC", joined)] = tv + uv
    for unit, uv in _KN_UNITS.items():  # ಒಂದೂವರೆ = 1.5
        small[unit[:-1] + "ೂ" + "ವರೆ"] = uv + 0.5
    for word, v in list(_KN_HUNDREDS.items()):  # combining form: ಏಳುನೂರ ಐವತ್ತು
        small[word[:-1]] = v
    return small


_KN_SMALL = _kannada_small()
# 2026-11-19: "ಏಳು ನೂರು ಐವತ್ತು" was read 7 + 100 + 50 = 157; ನೂರು / ನೂರ on their own are the hundred multiplier.
# The joined forms (ಏಳುನೂರು, ಏಳ್ನೂರು, ಐನೂರು ...) stay plain values.
_KN_HUNDRED_WORD = {"ನೂರು", "ನೂರ"}


def word_value(word: str):
    """(value, kind) for one number word; kind 'small' (< 1000 incl. hundreds) or 'mult'; None if not a number word."""
    w = unicodedata.normalize("NFC", word.strip(".,?!;:").lower())
    if w in _KN_HUNDRED_WORD:   # a spaced ನೂರು multiplies what comes before it, like "hundred": ಏಳು ನೂರು = 700
        return 100, "hundred"
    if w in _KN_SMALL:
        return _KN_SMALL[w], "small"
    if w in _KN_MULT:
        return _KN_MULT[w], "mult"
    if w in _EN_SMALL:
        return _EN_SMALL[w], "small"
    if w in _EN_TENS:
        return _EN_TENS[w], "small"
    if "-" in w and all(p in _EN_TENS or p in _EN_SMALL for p in w.split("-")):
        return sum(_EN_TENS.get(p, _EN_SMALL.get(p, 0)) for p in w.split("-")), "small"
    if w == "hundred":
        return 100, "hundred"
    if w in _EN_MULT:
        return _EN_MULT[w], "mult"
    return None


def parse_run(words: list[str]):
    """Value of a run of number words (Indian system). Digit-by-digit runs of >= 4 single digits -> digit string."""
    vals = [word_value(w) for w in words]
    if any(v is None for v in vals) or not any(k != "mult" for _, k in vals):
        return None
    if len(vals) >= 4 and all(k == "small" and isinstance(v, int) and v < 10 for v, k in vals):
        return "".join(str(v) for v, _ in vals)  # phone/account number read digit by digit
    total, current = 0.0, 0.0
    for v, k in vals:
        if k == "small":
            current += v
        elif k == "hundred":
            current = (current or 1) * 100
        else:
            total += (current or 1) * v
            current = 0.0
    value = total + current
    return int(value) if value == int(value) else value


def split_run(words: list[str]) -> list[int]:
    """Where a run of number words holds MORE THAN ONE number: the start index of each number after the first.
    In one Indian-system number the multipliers descend (crore > lakh > thousand > hundred: "five lakh fifty thousand"
    is one number). A multiplier that does not descend ("fifty thousand sixty thousand", "two lakh three lakh",
    "ಐವತ್ತು ಸಾವಿರ ಅರವತ್ತು ಸಾವಿರ") starts a second number: the split is before the number words that lead into it.
    2026-11-19: such runs were added up (110000), a wrong amount."""
    vals = [word_value(w) for w in words]
    cuts, last, start = [], None, 0     # last: the smallest multiplier (thousand / lakh / crore) in the current number
    for i, v in enumerate(vals):        # "hundred" is not compared: "two hundred thousand" is one number
        if v is None or v[1] != "mult":
            continue
        if last is not None and v[0] >= last:
            j = i
            while j > start and vals[j - 1] is not None and vals[j - 1][1] in ("small", "hundred"):
                j -= 1                  # the number words leading into this multiplier start the new number
            if j == i:                  # no number words of its own: a repeated unit ("five lakhs ಲಕ್ಷ"), not a
                continue                # second amount (bench run 44, noise:music@5)
            if j > start:
                cuts.append(j)
                start = j
            last = v[0]
            continue
        last = v[0] if last is None else min(last, v[0])
    return cuts


def number_runs(text: str) -> list[tuple[int, int, object]]:
    """[(start_word, end_word_exclusive, value)] for maximal runs of number words in text; a run holding two numbers
    (split_run) gives two entries."""
    words, runs, i = text.split(), [], 0
    while i < len(words):
        if word_value(words[i]) is not None:
            j = i
            while j < len(words) and word_value(words[j]) is not None:
                j += 1
            bounds = [i] + [i + c for c in split_run(words[i:j])] + [j]
            for a, b in zip(bounds, bounds[1:]):
                value = parse_run(words[a:b])
                if value is not None:
                    runs.append((a, b, value))
            i = j
        else:
            i += 1
    return runs


_MULT_WORDS = {**_EN_MULT, **_KN_MULT, "k": 1000}
DIGIT_EXPR = re.compile(r"₹?\s?(\d[\d,]*(?:\.\d+)?)(?:\s+(" + "|".join(sorted(_MULT_WORDS, key=len, reverse=True)) + r")\b)?",
                        re.IGNORECASE)


def digit_expressions(text: str) -> list[tuple[int, int, object]]:
    """[(char_start, char_end, value)] for digit expressions in script text: '45 lakh', '₹2,00,000', '780', phone numbers."""
    out = []
    for m in DIGIT_EXPR.finditer(text):
        digits = m.group(1).replace(",", "")
        mult = m.group(2)
        if not mult and len(digits) >= 6 and "." not in digits and "," not in m.group(1):
            out.append((m.start(), m.end(), digits))  # phone/account number: compared as a digit string
            continue
        v = float(digits) * (_MULT_WORDS[mult.lower()] if mult else 1)
        out.append((m.start(), m.end(), int(v) if v == int(v) else v))
    return out


def recover_digits(script: str, draft: str) -> tuple[str, int, int]:
    """Replace each digit expression in the script line by the draft's spoken number words of the SAME value.
    Returns (text, recovered, unresolved)."""
    exprs = digit_expressions(script)
    if not exprs:
        return script, 0, 0
    dwords = draft.split()
    runs = [(" ".join(dwords[a:b]), v) for a, b, v in number_runs(draft)]
    used, out, last, recovered = set(), [], 0, 0
    for start, end, value in exprs:
        k = next((k for k, (_, v) in enumerate(runs) if k not in used and v == value), None)
        if k is None:
            continue
        used.add(k)
        out.append(script[last:start])
        out.append(" " + (runs[k][0].lower() if runs[k][0].isascii() else runs[k][0]) + " ")
        last = end
        recovered += 1
    out.append(script[last:])
    text = re.sub(r"\s+([.,?!;:])", r"\1", re.sub(r"\s+", " ", "".join(out))).strip()
    return text, recovered, len(exprs) - recovered


def normalise_numbers(text: str) -> str:
    """Number words and digit expressions -> plain digits (₹ and thousands commas removed), for scoring/matching."""
    s = text
    for start, end, value in reversed(digit_expressions(s)):
        s = s[:start] + " " + str(value) + " " + s[end:]
    words = s.split()
    for a, b, value in reversed(number_runs(" ".join(words))):
        words[a:b] = [str(value)]
    return " ".join(words)
