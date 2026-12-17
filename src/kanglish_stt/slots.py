"""Slot values a loan call needs, read from a transcript (reference or model output), for slot accuracy.

  amount     the largest money value >= 1000 (digits, English or Kannada number words, "three point five crore")
  loan_type  home / gold / personal / vehicle / business / education / mortgage (Latin words; car, bike -> vehicle)
  loan_purpose  what the money is for: education, home (building), renovation, business, vehicle, medical, wedding,
             travel, debt, agriculture (a set: one answer can state several)
  yes_no     "yes" / "no" when the utterance answers (ಹೌದು, yes, okay, ಸರಿ / ಇಲ್ಲ, no, ಬೇಡ alone)
  want       ಬೇಕು / ಬೇಡ polarity (kanglish_stt.scoring.want_polarity)
  place      canonical place names (configs/place_names.yaml), case-insensitive
  phone      runs of 6+ spoken or written digits, as a digit string
A clip counts for a slot when its reference has a value; it is a hit when the hypothesis has the same value.
Names use kanglish_stt.scoring's name accuracy (either script). Deterministic, no model.
"""
import re
import unicodedata

from kanglish_stt.numbers import _EN_MULT, _KN_MULT, split_run, word_value
from kanglish_stt.scoring import normalise, want_polarity

MULT = {"lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "lacs": 1e5, "crore": 1e7, "crores": 1e7, "thousand": 1e3,
        "ಲಕ್ಷ": 1e5, "ಕೋಟಿ": 1e7, "ಸಾವಿರ": 1e3}
LOAN = {"home": "home", "housing": "home", "gold": "gold", "personal": "personal", "vehicle": "vehicle",
        "car": "vehicle", "bike": "vehicle", "business": "business", "education": "education",
        "mortgage": "mortgage", "lap": "mortgage"}
YES = {"yes", "yeah", "okay", "ok", "ಹೌದು", "ಹೌದ್", "ಹೂಂ", "ಸರಿ", "ಆಯ್ತು"}
NO = {"no", "nope", "ಇಲ್ಲ", "ಇಲ್ಲಾ", "ಬೇಡ", "ಬೇಡಾ"}
_PUNCT = ".,?!;:\"'()[]…-"


def _small(word: str) -> float | None:
    """Value of a small number word (< 1000) or a written number, else None."""
    if re.fullmatch(r"\d+(\.\d+)?", word):
        return float(word)
    v = word_value(word)
    return float(v[0]) if v and v[1] == "small" else None


def _words(text: str) -> list[str]:
    return [_canon(w.strip(_PUNCT).lower()) for w in unicodedata.normalize("NFC", text or "").split() if w.strip(_PUNCT)]


# Mid-word script mixing (2026-11-13, "okay home loನಾ" lost the loan type): a token that is not plain Latin is
# romanised as a whole and compared, by phonetic key, with the English words of the slot vocabularies themselves
# (LOAN, YES / NO, PURPOSE): equal keys after dropping trailing vowels (the Kannada final vowel: ಲೋನಾ, loನಾ); one edit
# (keys of 4+ letters) only for mixed-script tokens and for tokens the auto Kannada lexicon marks English. Real Kannada
# words (the same lexicon) and number words never change. Slot matching only; the text is unchanged.
_VOCAB_KEYS: dict | None = None


def _vkey(w: str) -> str:
    from kanglish_stt.backtranslit import en_key
    return re.sub(r"[aeiou]+$", "", en_key(w)) or en_key(w)


def _vocab_keys() -> dict:
    global _VOCAB_KEYS
    if _VOCAB_KEYS is None:
        words = set(LOAN) | {"loan"} | {w for w in YES | NO if w.isascii()}
        words |= {f for forms in PURPOSE.values() for f in forms if f.isascii() and " " not in f}
        _VOCAB_KEYS = {}
        for w in sorted(words):
            _VOCAB_KEYS.setdefault(_vkey(w), w)
    return _VOCAB_KEYS


def _canon(w: str) -> str:
    if not w or w.isascii() or not re.search(r"[a-z]|[ಀ-೿]", w):
        return w
    if not re.search(r"[a-z]", w) and (_kannada_number(w) or _kannada_word(w)):
        return w  # a Kannada word (the data-driven Kannada lexicon) or a number word stays as it is
    from kanglish_stt.backtranslit import _edit
    from kanglish_stt.translit import romanize
    k = _vkey(romanize(w).lower())
    keys = _vocab_keys()
    if k in keys:
        return keys[k]
    mixed = bool(re.search(r"[a-z]", w))
    if len(k) >= 4 and (mixed or _english_word(w)):  # one edit only for mixed tokens and data-marked English ones
        near = [(_edit(k, v), v) for v in keys if abs(len(v) - len(k)) <= 1 and len(v) >= 4]
        near = [x for x in near if x[0] <= 1]
        if len(near) == 1 or (near and sorted(near)[0][0] < sorted(near)[1][0]):
            return keys[min(near)[1]]
    return w


_LEX: dict | None = None


def _kannada_word(w: str) -> bool:
    """Pure Kannada-script token the auto Kannada lexicon (scripts/data/build_kannada_lexicon.py) does NOT mark as English:
    ಬೇಕು stays ಬೇಕು (not "bike"); ಲೋನ್ (mostly tagged English in IndicVoices) may be read as "loan"."""
    global _LEX
    if _LEX is None:
        import json

        import yaml

        from kanglish_stt.backtranslit import AUTO_LEXICON, ROOT as _R
        _LEX = {"words": {}, "min": 2, "share": 0.5}
        if AUTO_LEXICON.exists():
            a = (yaml.safe_load((_R / "configs/backtranslit.yaml").read_text(encoding="utf-8")) or {}).get("auto_lexicon") or {}
            _LEX = {"words": json.loads(AUTO_LEXICON.read_text(encoding="utf-8")), "min": a.get("min_kannada", 2),
                    "share": a.get("max_english_share", 0.5)}
    k, e = _LEX["words"].get(w, (0, 0))
    if k + e == 0:
        return False  # unknown to the data: try the vocabulary match
    return k >= _LEX["min"] and e / (k + e) < _LEX["share"]


def _english_word(w: str) -> bool:
    """The auto lexicon has this Kannada-script token and marks it English (e.g. ಪರ್ಸನಲ್)."""
    _kannada_word(w)  # loads the lexicon
    k, e = _LEX["words"].get(w, (0, 0))
    return k + e > 0 and e / (k + e) >= _LEX["share"]


def _kannada_number(w: str) -> bool:
    try:
        return word_value(w) is not None
    except Exception:  # noqa: BLE001
        return False


# Amount-only spoken forms (2026-11-11). Kept out of scoring.normalise so CER / MER do not move.
_AMOUNT_ALIAS = {"laksha": "lakh", "laksh": "lakh", "lak": "lakh", "laks": "lakhs", "lakhsu": "lakhs",
                 "koti": "crore", "kotis": "crore", "cr": "crore", "crs": "crore", "karod": "crore", "karodu": "crore",
                 "savira": "thousand", "saavira": "thousand", "savra": "thousand", "sāvira": "thousand",
                 "ಹದಿನಂಟು": "ಹದಿನೆಂಟು"}  # spoken 18
_ROMAN_KN_UNITS = frozenset({"laksha", "laksh", "savira", "saavira", "savra", "sāvira", "koti", "kotis"})  # Kannada
_SHORT_UNIT = re.compile(r"(\d+(?:\.\d+)?)\s*(k|l|cr|crs|lac|lacs|lakh|lakhs|crore|crores)$")    # 50k, 5L, 1.5cr
_SHORT_MULT = {"k": "thousand", "l": "lakh", "cr": "crore", "crs": "crore"}
_MULT_ANY = set(MULT) | {"lac", "lacs"} | set(_KN_MULT) | set(_EN_MULT)   # every multiplier of the grammar (ಲಕ್ಷಾ, ಸಾವ್ರ)


def _kn_to_en_mult() -> dict:
    """Each Kannada multiplier of the number grammar (ಕೋಟಿ, ಲಕ್ಷದ, ಸಾವ್ರ ...) -> the English multiplier of the same value,
    for amount() only: digit expressions read English multipliers ("13 ಕೋಟಿ" was missed: the word ends in a vowel sign,
    so the digit regex's word boundary never matched; 2026-11-21 amount matrix)."""
    en = {}
    for w, v in _EN_MULT.items():
        en.setdefault(v, w)
    return {w: en[v] for w, v in _KN_MULT.items() if v in en}


_KN_TO_EN_MULT = _kn_to_en_mult()
_NOT = {"ಅಲ್ಲ", "ಅಲ್ಲಾ", "ಅಲ್ಲ್", "alla"}  # Kannada: negates the amount BEFORE it
_NOT_SUFFIX = ("ಲ್ಲ", "ಅಲ್ಲ")  # "lakhಲ್ಲ", "lakhಲ್ಲಾ" = "not ... lakh"
NOT_MARK = "<not>"


def _amount_words(text: str) -> list[str]:
    """Words for amount(): hyphens split ("4-5", "lakhs-ಗೆ"), a Kannada suffix glued to a Latin or digit word
    dropped ("lakhsಗೆ"), spoken spellings mapped (laksha, koti, savira), clipped Kannada numbers completed
    ("ಐದ್" -> "ಐದು")."""
    out = []
    # a clause break ("ತೊಂಬತ್ತಾರು lakh, ಒಂದ್ EMI miss": not 9600001) ends a number; "5,00,000" / "1.5" stay whole
    text = re.sub(r"[,;.](?=\s)", " <sep> ", text or "")
    for w in _words(text.replace("-", " ").replace("–", " ")):
        if w in _NOT:  # "X lakh ಅಲ್ಲ, Y lakh" (not X, Y): X is dropped
            out.append(NOT_MARK)
            continue
        m = re.fullmatch(r"([0-9a-z.,]+)([ಀ-೿]+)", w)
        if m:
            negated = any(m.group(2).startswith(n) for n in _NOT_SUFFIX)
            w = m.group(1).strip(".,")
            if negated:
                out += [_AMOUNT_ALIAS.get(w, w), NOT_MARK]
                continue
        short = _SHORT_UNIT.fullmatch(w)
        if short:                                           # 50k, 5l, 1.5cr, 5lakh (glued): number + unit
            out += [short.group(1), _SHORT_MULT.get(short.group(2), short.group(2))]
            continue
        if w in _SHORT_MULT and out and re.fullmatch(r"\d+(\.\d+)?", out[-1]):
            out.append(_SHORT_MULT[w])                      # "6 l", "50 k", "1.5 cr" (spaced short form)
            continue
        w = _AMOUNT_ALIAS.get(w, w)
        if w.endswith("್") and word_value(w) is None and word_value(w[:-1] + "ು"):
            w = w[:-1] + "ು"  # virama -> u-sign: ಐದ್ -> ಐದು, ಹತ್ತ್ -> ಹತ್ತು
        if out and re.fullmatch(r"\d+(\.\d+)?", out[-1]):
            w = _KN_TO_EN_MULT.get(w, w)                    # "13 ಕೋಟಿ" -> "13 crore" (digit expression)
        out.append(w)
    return out


def unit_forms(text: str) -> dict:
    """{scale value: "en" | "kn"} for each amount scale said in `text`, by the form used: Kannada script or romanised
    Kannada (ಲಕ್ಷ, ಸಾವ್ರ, laksha, koti) -> "kn"; English (lakh, lac, crore, thousand, 5L, 50k, 1.5 cr) -> "en". The
    brain mirrors an English form in its reply (runamarga_brain.speech.english_units); a scale said both ways: "en"."""
    out = {}
    for w in _words(text.replace("-", " ")):
        m = re.fullmatch(r"([0-9a-z.,]+)([ಀ-೿]+)", w)          # "lakhಗೆ": the Latin word counts
        w = m.group(1).strip(".,") if m else w
        s = _SHORT_UNIT.fullmatch(w)
        if s:
            w = s.group(2)
        w = _SHORT_MULT.get(w, w) if s or w in ("cr", "crs") else w
        canon = _AMOUNT_ALIAS.get(w, w)
        v = word_value(canon)
        if not v or v[1] != "mult":
            continue
        form = "kn" if re.search(r"[ಀ-೿]", canon) or w in _ROMAN_KN_UNITS else "en"
        out[int(v[0])] = "en" if out.get(int(v[0])) == "en" else form
    return out


def _spoken_shapes(ws: list[str]) -> list[str]:
    """Rewrite two spoken shapes the general parser misreads:
    "two and (a) half lakh" -> "2.5 lakh";  a range "ನಾಲ್ಕು ಐದು ಲಕ್ಷ" / "four five lakh" / "4 or 5 lakh" -> the upper
    value "5 lakh" (as "4-5 lakh" already reads), instead of the sum 9."""
    out, i = [], 0
    while i < len(ws):
        a = _small(ws[i])
        if a is not None and i + 3 < len(ws) and ws[i + 1] == "and" and ws[i + 2] in ("half", "a") and \
                (ws[i + 2] == "half" or ws[i + 3] == "half"):
            j = i + 3 if ws[i + 2] == "half" else i + 4
            if j < len(ws) and ws[j] in _MULT_ANY:
                out += [str(a + 0.5), _KN_TO_EN_MULT.get(ws[j], ws[j])]   # digits + a Kannada unit: see _amount_words
                i = j + 1
                continue
        if a is not None and i + 2 < len(ws):
            k = i + 2 if ws[i + 1] in ("or", "to", "ಅಥವಾ") else i + 1
            b = _small(ws[k]) if k < len(ws) else None
            if b is not None and k + 1 < len(ws) and ws[k + 1] in _MULT_ANY and a < b <= a + 5 and b < 10 * max(a, 1) \
                    and not (a >= 20 and a % 10 == 0 and b < 10):  # "twenty five lakh" is 25, not a range
                out += [str(b), _KN_TO_EN_MULT.get(ws[k + 1], ws[k + 1])]
                i = k + 2
                continue
        out.append(ws[i])
        i += 1
    return out


def _merge_compound(vals: list[float]) -> list[float]:
    """Digits in two parts: "5 lakh 50 thousand" -> 500000, 50000 -> 550000 (a crore / lakh value followed by a
    smaller one of a lower group)."""
    out = []
    for v in vals:
        if out and (out[-1] % 1e7 == 0 and 1e3 <= v < 1e7 or out[-1] % 1e5 == 0 and out[-1] >= 1e5 and 1e3 <= v < 1e5):
            out[-1] += v
        else:
            out.append(v)
    return out


def _repeated_multiplier(ws: list[str]) -> bool:
    """Two amounts said back to back with the same multiplier ("fifty thousand sixty thousand", "ಐವತ್ತು ಸಾವಿರ
    ಅರವತ್ತು ಸಾವಿರ"), on one side of a correction: which one is meant is unknown (numbers.split_run)."""
    for side in " ".join(ws).split(NOT_MARK):
        run = []
        for w in side.split() + [""]:
            if word_value(w) is not None:
                run.append(w)
                continue
            if split_run(run):
                return True
            run = []
    return False


def unread_tail(ws: list[str]) -> bool:
    """An amount whose lower part was not understood (owner 2026-11-21: a misheard unit is never guessed): after a
    multiplier, a number followed by neither a smaller multiplier nor a period word ("six lakh fifty thouzon",
    "ಆರು ಲಕ್ಷ ಐವತ್ತು <noise>"): reading only "six lakh" would be a wrong value. `ws`: _spoken_shapes words."""
    from kanglish_stt.periods import forms

    def mult(w):
        v = word_value(w)
        return w in _MULT_ANY or bool(v and v[1] == "mult")
    for i in range(len(ws) - 1):
        if not mult(ws[i]) or _small(ws[i + 1]) is None:
            continue
        j = i + 1
        while j < len(ws) and _small(ws[j]) is not None:
            j += 1                                        # "ಐವತ್ತು ಐದು", "fifty five": one run
        nxt = ws[j] if j < len(ws) else ""
        if not nxt or mult(nxt) or nxt in forms() or nxt in ("hundred", "ನೂರು", "and", "<sep>", NOT_MARK):
            continue                                      # "5 lakh 50" at the end is read as said
        return True
    return False


def amount_info(text: str) -> dict:
    """{"value": the amount or None, "ambiguous": two amounts with no correction (value is None then), "unclear": a
    part of the amount not understood (value None)}. 2026-11-19: such amounts were added up (110000); now never
    guessed."""
    ws = _spoken_shapes(_amount_words(text))
    if _repeated_multiplier(ws):
        return {"value": None, "ambiguous": True, "unclear": False}
    if unread_tail(ws):
        return {"value": None, "ambiguous": False, "unclear": True}
    return {"value": amount(text, _checked=True), "ambiguous": False, "unclear": False}


def amount(text: str, _checked: bool = False) -> float | None:
    """The amount in text (the largest, as said; "X ಅಲ್ಲ Y": Y). None when two amounts are said back to back with
    the same multiplier (amount_info: ambiguous)."""
    ws = _spoken_shapes(_amount_words(text))
    if not _checked and _repeated_multiplier(ws):
        return None
    vals, used = [], set()
    for i in range(len(ws) - 3):  # "three point five crore" (else the general parser reads "five crore")
        if ws[i + 1] == "point" and ws[i + 3] in MULT:
            a, b = _small(ws[i]), _small(ws[i + 2])
            if a is not None and b is not None and b < 10:
                vals.append((a + b / 10) * MULT[ws[i + 3]])
                used.update(range(i, i + 4))
    rest = " ".join(w for i, w in enumerate(ws) if i not in used)
    run = []  # adjacent numbers only: "5 lakh 50 thousand" merges, "5 lakh ... 50 thousand later" does not
    parts = rest.split(NOT_MARK)  # parse each side of a negation apart (the parser would add across it)
    for k, part in enumerate(parts):
        for w in normalise(part).split() + [""]:
            if re.fullmatch(r"\d+(\.\d+)?", w):
                run.append(float(w))
            else:
                merged = _merge_compound(run)
                if k < len(parts) - 1 and w == "" and merged:
                    merged = merged[:-1]  # the number right before "ಅಲ್ಲ" is negated
                vals += merged
                run = []
    vals = [v for v in vals if v >= 1000]
    return max(vals) if vals else None


def loan_type(text: str) -> str | None:
    ws = _words(text)
    for i, w in enumerate(ws):
        if w in LOAN and (w in ("mortgage", "lap") or (i + 1 < len(ws) and ws[i + 1].startswith("loan"))):
            return LOAN[w]
    return None


def yes_no(text: str) -> str | None:
    ws = _words(text)
    if not ws or len(ws) > 4:  # an answer is short
        return None
    if ws[0] in YES or any(w in YES for w in ws) and not any(w in NO for w in ws):
        return "yes"
    if ws[0] in NO or any(w in NO for w in ws):
        return "no"
    return None


PURPOSE = {  # loan purpose (qualification answer), from the role-play script's wording (2026-11-10)
    "education": ("education", "studies", "study", "college", "school", "fees", "ವಿದ್ಯಾಭ್ಯಾಸ", "ಶಿಕ್ಷಣ", "ಫೀಸ್"),
    "home": ("house", "construction", "ಮನೆ ಕಟ್ಟ"),
    "renovation": ("renovation", "repair"),
    "business": ("business", "shop", "machinery", "ವ್ಯಾಪಾರ", "ಬಿಸಿನೆಸ್"),
    "vehicle": ("vehicle", "car", "bike", "scooter", "ಕಾರು", "ಗಾಡಿ", "ಬೈಕ್"),
    "medical": ("medical", "hospital", "surgery", "treatment", "operation", "ಆಸ್ಪತ್ರೆ", "ಚಿಕಿತ್ಸೆ", "ಆಪರೇಷನ್"),
    "wedding": ("wedding", "marriage", "ಮದುವೆ"),
    "travel": ("travel", "trip", "tour", "ಪ್ರವಾಸ"),
    "debt": ("debt", "consolidation"),
    "agriculture": ("agriculture", "farming", "farm", "tractor", "ಕೃಷಿ"),
}


def loan_purpose(text: str) -> frozenset | None:
    """The purposes a sentence states ({"education"}, {"medical", "wedding"}, ...), or None. "<type> loan" names the
    loan type, not its purpose ("business loan" alone is not a purpose answer); ಮನೆ alone (also "at home") does not
    count, only with building (ಮನೆ ಕಟ್ಟ...)."""
    ws = _words(text)
    joined = " " + " ".join(ws) + " "
    found = set()
    for purpose, forms in PURPOSE.items():
        for f in forms:
            f = f.lower()
            for m in re.finditer(r"(?<![\wಀ-೿])" + re.escape(f), joined):
                after = joined[m.end():].split()
                if " " not in f and after and after[0].startswith("loan") and purpose in ("business", "vehicle", "education"):
                    continue  # "business loan" = loan type
                if f.isascii() and not re.match(r"[\s.,ಀ-೿]|$", joined[m.end():m.end() + 1] or " ")                         and not joined[m.end():].startswith(("s ", "es ")):
                    continue  # whole English words only (car != career)
                found.add(purpose)
                break
    return frozenset(found) or None


SAME_PLACE = {"Bangalore": "Bengaluru", "Mangalore": "Mangaluru", "Mysore": "Mysuru"}  # one place, two spellings


def places_in(text: str) -> frozenset:
    """Places in either script (gate v2 fix, 2026-11-10): the models write ಬೆಂಗಳೂರು / ಉಡುಪಿ in Kannada script while
    the references write Bengaluru / Udupi, and the old Latin-substring match scored those as misses (sv1_A 7/35).
    Kannada words are romanised and matched by placefix's phonetic key (one word, or two adjacent words joined);
    common English words are never read as places; alias spellings count as the same place."""
    from kanglish_stt.placefix import _common, _match, places
    from kanglish_stt.translit import romanize
    ws = _words(text)
    t = " " + " ".join(ws) + " "
    found = {p for p in set(places().values()) if f" {p.lower()} " in t}

    def key(w):
        if re.search("[ಀ-೿]", w):
            return romanize(w)
        return None if _common(w) else w
    ks = [key(w) for w in ws]
    for i, k in enumerate(ks):
        if k:
            m = _match(k)
            if m:
                found.add(m)
            if i + 1 < len(ks) and ks[i + 1]:
                m = _match(k + ks[i + 1])
                if m and " " in m:
                    found.add(m)
    return frozenset(SAME_PLACE.get(p, p) for p in found)


def phone(text: str) -> str | None:
    """Digits of a phone number, also partial: digits spoken one by one ("nine eight four ..."), written in groups
    ("98450 12345") or as one number. Generic shape rule (2026-11-16, no word lists): a run of digit tokens is a phone
    when it has >= 10 digits, or >= 6 digits spread over >= 3 tokens. One number token of 6-9 digits on its own
    ("170000", "2200000") is an amount or a PIN code, not a phone (the benchmark found every test-set "phone" was an
    amount read this way)."""
    digits, tokens, best = "", 0, ""
    for w in _words(text):
        x = None if w.isdigit() else _small(w)
        v = w if w.isdigit() else (str(int(x)) if x is not None and x == int(x) and 0 <= x <= 9 else None)
        if v is not None and len(v) <= 10:
            digits += v
            tokens += 1
            if len(digits) >= 10 or (len(digits) >= 6 and tokens >= 3):
                best = max(best, digits, key=len)
        else:
            digits, tokens = "", 0
    return best or None


SLOTS = {"amount": amount, "loan_type": loan_type, "loan_purpose": loan_purpose, "yes_no": yes_no, "want": want_polarity,
         "place": lambda t: places_in(t) or None, "phone": phone}


def slot_hits(ref: str, hyp: str) -> dict:
    """{slot: (counted, hit)} for one clip."""
    out = {}
    for name, f in SLOTS.items():
        r = f(ref)
        out[name] = (r is not None, r is not None and f(hyp) == r)
    return out
