"""Scoring against the locked script references (test_v2_script). Headline metrics (decision 2026-11-03):

  number accuracy     reference numbers found in the hypothesis, compared by VALUE (both sides normalised to digits)
  loan-term accuracy  domain terms (configs/domain_terms.yaml) in the reference also present in the hypothesis,
                      any listed spelling in either script
  English-word acc.   reference English (Latin-script) words present in the hypothesis:
                        strict     = written in Latin, as STYLE_GUIDE §4 requires
                        any script = also counted when written in Kannada script (ಲೋನ್ for loan), via clean-up conversion
  CER                 HEADLINE "names either script": reference names (written in Latin by the script; STYLE_GUIDE §6 wants
                      Kannada script) count as correct when the aligned hypothesis word is the same name in either script
                      (romanised similarity >= NAME_SIM); also "without names", strict, and romanised (script-agnostic)
  Headline pair (decision 2026-11-03): English words in Latin script (what fine-tuning must fix) and CER names-either-script.
  WER                 "approximate vs formal script": references are the role-play script, speakers were colloquial
  want / don't want   clips whose reference says want (ಬೇಕು, ಬೇಕಿತ್ತು, ...) or don't want (ಬೇಡ, ಬೇಡಿ, ಬೇಕಿಲ್ಲ, ...): share where
                      the hypothesis says the same (want_polarity); FLIPS (want <-> don't want) counted separately from
                      MISSED (no polarity word). For a loan agent a flip matters more than any CER point (2026-11-04)
  Kannada kept        reference words in Kannada script, aligned to the hypothesis by sound: share still written in
                      Kannada script (kept) and share written in Latin (LATINISED: over-correction, ನಾನು -> "nan");
                      unaligned words count in neither. A script check, not a spelling check (2026-11-04)
All rates are corpus-level (total errors / total reference units). Normalisation for CER/WER: NFC, tags removed,
Latin lowercased, numbers -> digits, punctuation removed (STYLE_GUIDE scoring normalisation).
"""
import random
import re
import unicodedata
from collections import Counter
from functools import lru_cache
from pathlib import Path

import yaml

from kanglish_stt.cleanup import clean, script_of
from kanglish_stt.numbers import digit_expressions, normalise_numbers
from kanglish_stt.translit import comparable, similarity

ROOT = Path(__file__).resolve().parents[2]
TAGS = re.compile(r"\[(unclear|noise|overlap)\]", re.IGNORECASE)


def normalise(text: str, numbers: bool = True) -> str:
    t = TAGS.sub(" ", unicodedata.normalize("NFC", text or ""))
    if numbers:
        t = normalise_numbers(t)
    t = "".join(ch.lower() if script_of(ch) == "latin" else ch for ch in t)
    t = "".join(ch if (ch.isalnum() or script_of(ch) == "kannada" or ch.isspace()) else " " for ch in t)
    return " ".join(t.split())


def edit_distance(a, b) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def numbers_in(text: str) -> Counter:
    return Counter(w for w in normalise(text).split() if re.fullmatch(r"\d+(\.\d+)?", w))


@lru_cache(maxsize=1)
def term_forms() -> dict:
    """term key -> set of normalised surface forms (canonical + variants, both scripts)."""
    cfg = yaml.safe_load((ROOT / "configs/domain_terms.yaml").read_text(encoding="utf-8"))
    out = {}
    for key, t in cfg["terms"].items():
        canon = t["canonical"] if isinstance(t["canonical"], list) else [t["canonical"]]
        forms = {normalise(f, numbers=False) for f in canon + list(t.get("variants") or []) if not re.search(r"\d", str(f))}
        out[key] = {f for f in forms if f}
    return out


def _has(text_norm: str, form: str) -> bool:
    return re.search(r"(^| )" + re.escape(form) + r"( |$)", text_norm) is not None


# Same loan term in English and Kannada (separate entries in domain_terms.yaml): counted as one concept
TERM_CONCEPT = {"laksha": "lakh", "koti": "crore"}


def terms_in(text: str) -> Counter:
    t = normalise(text, numbers=False)  # "45 lakh" must keep "lakh" for term detection
    return Counter({TERM_CONCEPT.get(k, k): 1 for k, forms in term_forms().items() if any(_has(t, f) for f in forms)})


def english_words(text: str, reference: bool = False) -> Counter:
    """Latin-script words, lowercased. In a reference, only lowercase words and acronyms count as English:
    to_style keeps names capitalised (Ravi, Shivamogga), and names are not English words. Digit expressions with
    their multiplier ("45 lakh") are removed from references: numbers are scored by value, and the script's "lakh"
    is often spoken ಲಕ್ಷ."""
    words = TAGS.sub(" ", unicodedata.normalize("NFC", text or ""))
    if reference:
        for start, end, _ in reversed(digit_expressions(words)):
            words = words[:start] + " " + words[end:]
    words = "".join(ch if ch.isalnum() or ch.isspace() else " " for ch in words).split()
    return Counter(w.lower() for w in words if w.isascii() and w.isalpha()
                   and (not reference or w.islower() or (w.isupper() and len(w) > 1)))


NAME_SIM = 0.8


@lru_cache(maxsize=1)
def _brands() -> set:
    from kanglish_stt.cleanup import loanword_maps
    return set(loanword_maps()[1].values())


def is_name(word: str) -> bool:
    """Reference word that is a name: capitalised Latin, not an acronym, not a known brand/term (WhatsApp, Runamarga).
    to_style lowercases common English words, so capitalised Latin words left in a reference are names and places."""
    w = word.strip(".,?!;:\"'()")
    return (w.isascii() and w.isalpha() and w[:1].isupper() and not (w.isupper() and len(w) > 1)
            and w not in _brands())


def name_variants(ref: str, hyp: str) -> tuple[str, str, str, int, int]:
    """(ref with names in the hypothesis's script where they match, ref without names, hyp without the words aligned to
    names, names in ref, names matched in either script)."""
    from kanglish_stt.spoken import align

    rw, hw = ref.split(), hyp.split()
    names = [i for i, w in enumerate(rw) if is_name(w)]
    if not names:
        return ref, ref, hyp, 0, 0
    pairs = dict(align(rw, hw))
    either, hit, drop_h = list(rw), 0, set()
    for i in names:
        j = pairs.get(i)
        if j is not None:
            drop_h.add(j)
            a, b = comparable(rw[i]), comparable(hw[j])
            # names: romanisation can differ by one letter (Acharya / ಆಚಾರ್ಯ -> "acharya" / "acarya"), so allow one edit at >= 3 letters
            if similarity(a, b) >= NAME_SIM or (min(len(a), len(b)) >= 3 and edit_distance(a, b) <= 1):
                either[i], hit = hw[j], hit + 1
    no_names_ref = " ".join(w for i, w in enumerate(rw) if i not in names)
    no_names_hyp = " ".join(w for j, w in enumerate(hw) if j not in drop_h)
    return " ".join(either), no_names_ref, no_names_hyp, len(names), hit


WANT_STEM, DONT_STEM = "ಬೇಕ", "ಬೇಡ"
NEGATED_WANT = ("ಬೇಕಿಲ್ಲ", "ಬೇಕಾಗಿಲ್ಲ", "ಬೇಕಾಗಲ್ಲ")   # "not needed": a don't-want although it starts like ಬೇಕು
NOT_POLARITY = ("ಬೇಡಿಕೆ", "ಬೇಕರಿ")                  # demand (noun), bakery: same start, no want / don't want


def want_polarity(text: str) -> str | None:
    """'dont' if the text says don't want / not needed (ಬೇಡ, ಬೇಡಿ, ಬೇಡ್ರಿ, ಬೇಕಿಲ್ಲ, ...), else 'want' if it says want /
    need (ಬೇಕು, ಬೇಕಿತ್ತು, ಬೇಕಾ, ...), else None. Kannada-script forms only: references and the models write these in
    Kannada; a back-transliteration that turned one into English (ಬೇಡಿ -> beady) correctly counts as lost."""
    words = [w.strip(".,?!;:\"'()[]…-") for w in unicodedata.normalize("NFC", text or "").split()]
    words = [w for w in words if w and not w.startswith(NOT_POLARITY)]
    if any(w.startswith(DONT_STEM) or w.startswith(NEGATED_WANT) for w in words):
        return "dont"
    if any(w.startswith(WANT_STEM) for w in words):
        return "want"
    return None


def kannada_kept(ref: str, hyp: str) -> tuple[int, int, list[tuple[str, str]]]:
    """(Kannada-script reference words, how many are aligned to a Kannada-script hypothesis word, [(ref word, hyp word)]
    for those aligned to a Latin word)."""
    from kanglish_stt.spoken import _core, align

    rw, hw = ref.split(), hyp.split()
    kn = [i for i, w in enumerate(rw) if (c := _core(w)) and all(script_of(ch) in ("kannada", "neutral") for ch in c)
          and any(script_of(ch) == "kannada" for ch in c)]
    if not kn:
        return 0, 0, []
    pairs = dict(align(rw, hw))
    kept, latin = 0, []
    for i in kn:
        j = pairs.get(i)
        if j is None:
            continue
        c = _core(hw[j])
        if any(script_of(ch) == "kannada" for ch in c) and not re.search("[A-Za-z]", c):
            kept += 1
        elif re.search("[A-Za-z]", c):
            latin.append((rw[i], hw[j]))
    return len(kn), kept, latin


def score_pair(ref: str, hyp: str) -> dict:
    r, h = normalise(ref), normalise(hyp)
    pr, ph = want_polarity(ref), want_polarity(hyp)
    either, nn_ref, nn_hyp = (normalise(t) for t in name_variants(ref, hyp)[:3])
    _, _, _, n_names, name_hit = name_variants(ref, hyp)
    hyp_conv = clean(hyp).text if hyp.strip() else ""
    ref_en = english_words(ref, reference=True)
    rn, hn = numbers_in(ref), numbers_in(hyp)
    rt, ht = terms_in(ref), terms_in(hyp) | terms_in(hyp_conv)
    rr, hr = comparable(r).replace(" ", ""), comparable(h).replace(" ", "")
    kn_ref, kn_kept, kn_latin = kannada_kept(ref, hyp)
    return {
        "kn_ref": kn_ref, "kn_kept": kn_kept, "kn_latin": len(kn_latin), "kn_latin_pairs": kn_latin,
        "ref_chars": len(r), "char_err": edit_distance(r, h),
        "ref_chars_ne": len(either), "char_err_ne": edit_distance(either, h),
        "ref_chars_nn": len(nn_ref), "char_err_nn": edit_distance(nn_ref, nn_hyp),
        "ref_names": n_names, "name_hit": name_hit,
        "ref_rom_chars": len(rr), "rom_char_err": edit_distance(rr, hr),
        "ref_words": len(r.split()), "word_err": edit_distance(r.split(), h.split()),
        "ref_numbers": sum(rn.values()), "num_hit": sum((rn & hn).values()),
        "ref_terms": sum(rt.values()), "term_hit": sum((rt & ht).values()),
        "ref_en": sum(ref_en.values()), "en_hit_strict": sum((ref_en & english_words(hyp)).values()),
        "en_hit_any": sum((ref_en & english_words(hyp_conv)).values()),
        "wd_ref": int(pr is not None), "wd_hit": int(pr is not None and ph == pr),
        "wd_flip": int(pr is not None and ph is not None and ph != pr), "wd_missed": int(pr is not None and ph is None),
    }


def aggregate(rows: list[dict]) -> dict:
    s = Counter()
    for r in rows:
        s.update({k: v for k, v in r.items() if isinstance(v, int)})

    def rate(num, den):
        return round(s[num] / s[den], 4) if s[den] else None
    return {
        "clips": len(rows),
        "english_word_accuracy_latin": rate("en_hit_strict", "ref_en"),
        "cer_names_either_script": rate("char_err_ne", "ref_chars_ne"),
        "cer_without_names": rate("char_err_nn", "ref_chars_nn"),
        "name_accuracy_either_script": rate("name_hit", "ref_names"), "names_in_refs": s["ref_names"],
        "number_accuracy": rate("num_hit", "ref_numbers"), "numbers_in_refs": s["ref_numbers"],
        "loan_term_accuracy": rate("term_hit", "ref_terms"), "terms_in_refs": s["ref_terms"],
        "english_word_accuracy_strict": rate("en_hit_strict", "ref_en"),
        "english_word_accuracy_any_script": rate("en_hit_any", "ref_en"), "english_words_in_refs": s["ref_en"],
        "cer": rate("char_err", "ref_chars"), "cer_romanised": rate("rom_char_err", "ref_rom_chars"),
        "wer_approx_vs_formal_script": rate("word_err", "ref_words"),
        "want_dont_accuracy": rate("wd_hit", "wd_ref"), "want_dont_in_refs": s["wd_ref"],
        "want_dont_flips": s["wd_flip"], "want_dont_missed": s["wd_missed"],
        "kannada_kept": rate("kn_kept", "kn_ref"), "kannada_latinised": rate("kn_latin", "kn_ref"),
        "kannada_words_in_refs": s["kn_ref"], "kannada_latinised_words": s["kn_latin"],
    }


def bootstrap_ci(rows: list[dict], groups: list[str], metric: str, n: int = 1000, seed: int = 0) -> tuple:
    """95% interval of a corpus-level metric, resampling whole conversations (groups)."""
    by = {}
    for r, g in zip(rows, groups):
        by.setdefault(g, []).append(r)
    keys = list(by)
    rng = random.Random(seed)
    vals = sorted(v for v in (aggregate([r for _ in range(len(keys)) for r in by[rng.choice(keys)]])[metric]
                              for _ in range(n)) if v is not None)
    return (vals[int(0.025 * len(vals))], vals[int(0.975 * len(vals)) - 1]) if vals else (None, None)
