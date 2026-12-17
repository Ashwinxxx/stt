"""Per-turn language of a transcript, from the scripts of its letters (kanglish_stt.cleanup.script_of; no word lists).

The service's text is post-processed (back-transliteration puts English words in Latin script), so in a final or a
candidate: Kannada script = Kannada, Latin = English, any other script (Devanagari, Tamil, Bengali, ...) = another
language or a model slip.

    turn_language("ನಂಗೆ loan ಬೇಕು") -> {"lang": "kn-en", "lang_confidence": 1.0,
                                        "lang_shares": {"kn": 0.79, "en": 0.21, "other": 0.0}, "other_script": None}

  lang             kn | en | kn-en (both a Kannada and an English word) | other (most letters in another script)
  lang_confidence  share of the turn's letters that support the label (kn: Kannada letters; en: Latin; kn-en: both;
                   other: the other script's letters); 0.0 when the text has no letters (digits only)
  lang_shares      letter shares per script: kn, en, other
  other_script     the most frequent other script's Unicode name (e.g. "Devanagari"), if any letter of one appears
A word counts for the script of most of its letters ("loanಗೆ": English stem, Kannada suffix -> en).
"""
from collections import Counter

from kanglish_stt.cleanup import other_script_name, script_of

LETTER = {"kannada": "kn", "latin": "en", "other": "other"}


def turn_language(text: str) -> dict:
    letters = Counter()
    others = Counter()
    words = Counter()
    for w in (text or "").split():
        wl = Counter()
        for ch in w:
            s = LETTER.get(script_of(ch))
            if s:
                wl[s] += 1
                if s == "other":
                    others[other_script_name(ch)] += 1
        if wl:
            words[wl.most_common(1)[0][0]] += 1
            letters.update(wl)
    n = sum(letters.values())
    shares = {k: round(letters[k] / n, 2) if n else 0.0 for k in ("kn", "en", "other")}
    other_script = others.most_common(1)[0][0] if others else None
    if not n:
        return {"lang": "other", "lang_confidence": 0.0, "lang_shares": shares, "other_script": None}
    if letters["other"] / n > 0.5:
        lang, support = "other", letters["other"]
    elif words["kn"] and words["en"]:
        lang, support = "kn-en", letters["kn"] + letters["en"]
    elif letters["kn"] >= letters["en"]:
        lang, support = "kn", letters["kn"]
    else:
        lang, support = "en", letters["en"]
    return {"lang": lang, "lang_confidence": round(support / n, 2), "lang_shares": shares, "other_script": other_script}
