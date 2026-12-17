"""Automatic script clean-up of model drafts (maximum-automation plan, 2026-11-03).

clean(text) -> Cleaned(status, text, reasons, fixes)
  status "rejected": empty draft; any letter in a script other than Kannada/Latin (Tamil, Devanagari, ...);
                     or a word that switches script mid-word, except the STYLE_GUIDE §5 pattern
                     "English stem + Kannada suffix" (loanಗೆ, WhatsAppಗೆ) whose suffix starts with a full letter.
  status "fixed":    Kannada-script English loanwords converted to English (configs/domain_terms.yaml
                     kannada_script_loanwords + Kannada-script variants of domain terms), suffix kept (ಲೋನ್ಗೆ -> loanಗೆ);
                     acronyms/brands cased canonically (emi -> EMI, whatsapp -> WhatsApp).
  status "pass":     nothing to change.
Rejected clips are not used for training. Script-only changes: words are never changed (verbatim principle).
"""
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
TERMS = ROOT / "configs" / "domain_terms.yaml"
PUNCT_STRIP = ".,?!;:\"'()[]{}…-–—"
# Bound endings that may follow a converted loanword (STYLE_GUIDE §5). Anything else after a known spelling means it
# is a different Kannada word (ಸರ್ಕಾರ is not ಸರ್ + ಕಾರ), so it is left alone.
SUFFIXES = {"ಗೆ", "ಕ್ಕೆ", "ಅಲ್ಲಿ", "ಲ್ಲಿ", "ನಲ್ಲಿ", "ನ", "ನ್ನ", "ನ್ನು", "ಅನ್ನು", "ಇಂದ", "ದಿಂದ", "ನಿಂದ", "ಉ", "ಗಳು",
            "ಗಳ", "ಗಳನ್ನು", "ಗಳಿಗೆ", "ಆ", "ಏ", "ಓ", "ದು", "ಅಂತೆ", "ಗಿಂತ"}


def script_of(ch: str) -> str:
    """kannada | latin | digit | other (a letter/mark of another script) | neutral (space, punctuation, ZWJ/ZWNJ)."""
    cp = ord(ch)
    if 0x0C80 <= cp <= 0x0CFF:
        return "digit" if 0x0CE6 <= cp <= 0x0CEF else "kannada"
    if ch.isascii():
        if ch.isalpha():
            return "latin"
        return "digit" if ch.isdigit() else "neutral"
    cat = unicodedata.category(ch)
    if cat.startswith(("L", "M")):
        return "latin" if unicodedata.name(ch, "").startswith("LATIN") else "other"
    if cat == "Nd":
        return "other"
    return "neutral"


def other_script_name(ch: str) -> str:
    return unicodedata.name(ch, "UNKNOWN").split()[0].title()


def _runs(word: str) -> list[tuple[str, str]]:
    runs = []
    for ch in word:
        s = script_of(ch)
        if s in ("neutral", "digit"):
            s = "digit" if s == "digit" else (runs[-1][0] if runs else "neutral")
        if runs and runs[-1][0] == s:
            runs[-1] = (s, runs[-1][1] + ch)
        else:
            runs.append((s, ch))
    return [r for r in runs if r[0] != "neutral"]


def _starts_with_full_letter(kannada: str) -> bool:
    return bool(kannada) and unicodedata.category(kannada[0]) == "Lo"


def word_ok(word: str) -> bool:
    """One script, or English stem + Kannada suffix starting with a full letter (STYLE_GUIDE §5)."""
    runs = [r for r in _runs(word) if r[0] != "digit"]
    if len(runs) <= 1:
        return True
    return (len(runs) == 2 and runs[0][0] == "latin" and runs[1][0] == "kannada"
            and _starts_with_full_letter(runs[1][1]))


@lru_cache(maxsize=1)
def loanword_maps() -> tuple[dict, dict]:
    """(kannada spelling -> English, lowercase Latin -> canonical casing) from domain_terms.yaml."""
    cfg = yaml.safe_load(TERMS.read_text(encoding="utf-8"))
    kn2en, casing = {}, {}
    for en, spellings in (cfg.get("kannada_script_loanwords") or {}).items():
        for s in spellings:
            kn2en[unicodedata.normalize("NFC", s)] = en
    for term in cfg["terms"].values():
        canon = term["canonical"]
        if not isinstance(canon, str) or any(script_of(c) == "kannada" for c in canon):
            continue  # only English-canonical terms (EMI, CIBIL, GST, WhatsApp, Runamarga, ...)
        if " " not in canon:
            # Case only (emi -> EMI). Latin VARIANTS are for matching, never rewriting: "TO" made every "to" a
            # "turnover", and lakhs -> lakh / civil -> CIBIL changed spoken words (verbatim rule). Bug fixed 2026-11-03.
            casing[canon.lower()] = canon
            for v in term.get("variants") or []:
                v = unicodedata.normalize("NFC", v)
                if all(script_of(c) in ("kannada", "neutral") for c in v) and " " not in v:
                    kn2en[v] = canon  # script change only: ಇಎಂಐ -> EMI
    return kn2en, casing


@dataclass
class Cleaned:
    status: str            # pass | fixed | rejected
    text: str
    reasons: list = field(default_factory=list)
    fixes: int = 0


def _convert_word(word: str, kn2en: dict, casing: dict) -> tuple[str, bool]:
    core = word.strip(PUNCT_STRIP)
    if not core:
        return word, False
    runs = _runs(core)
    if len(runs) == 1 and runs[0][0] == "latin":
        fixed = casing.get(core.lower())
        if fixed and fixed != core:
            return word.replace(core, fixed), True
        return word, False
    if runs and runs[0][0] == "kannada" and len(runs) == 1:
        # longest known Kannada-script loanword at the start; the rest must be empty or a known bound suffix
        for n in range(len(core), 0, -1):
            en = kn2en.get(core[:n])
            rest = core[n:]
            if en and (not rest or rest in SUFFIXES):
                return word.replace(core, en + rest), True
    if len(runs) == 2 and runs[0][0] == "latin":  # English stem + suffix: fix stem casing only
        fixed = casing.get(runs[0][1].lower())
        if fixed and fixed != runs[0][1]:
            return word.replace(runs[0][1], fixed, 1), True
    return word, False


def inspect_words(text: str, extra_map: dict | None = None, convert: bool = True) -> list[dict]:
    """Word-by-word view for display (the local test tool), never for labels: every word that can be converted is
    converted (even if the line as a whole would be rejected), and problem words are flagged.
    Flags: "other_script:<Script>"; "mid_word_switch" (what rejects a training label); "mixed_script" (display only:
    Latin + Kannada in one word where the Kannada part is not a known bound suffix, e.g. tomlನ್; loanಗೆ is fine).
    Returns [{"w": word, "flag": None | <flag>, "changed": bool}]."""
    kn2en, casing = loanword_maps()
    if extra_map:
        kn2en = {**extra_map, **kn2en}
    tokens = []
    for w in unicodedata.normalize("NFC", (text or "").strip()).split():
        core = w.strip(PUNCT_STRIP)
        others = sorted({other_script_name(c) for c in w if script_of(c) == "other"})
        runs = [r for r in _runs(core) if r[0] != "digit"]
        if others:
            flag = f"other_script:{','.join(others)}"
        elif not word_ok(core):
            flag = "mid_word_switch"
        elif len(runs) > 1 and runs[1][1] not in SUFFIXES:
            flag = "mixed_script"
        else:
            flag = None
        nw, changed = _convert_word(w, kn2en, casing) if (convert and flag is None) else (w, False)
        tokens.append({"w": nw, "flag": flag, "changed": changed})
    return tokens


def clean(text: str, extra_map: dict | None = None) -> Cleaned:
    """extra_map: additional Kannada-script -> English words (e.g. the learned back-conversion list for IndicConformer).
    Default None keeps the behaviour (and every earlier result) unchanged."""
    text = unicodedata.normalize("NFC", (text or "").strip())
    if not text:
        return Cleaned("rejected", "", ["empty"])
    others = sorted({other_script_name(c) for c in text if script_of(c) == "other"})
    if others:
        return Cleaned("rejected", text, [f"other_script:{s}" for s in others])
    words = text.split()
    bad = [w for w in words if not word_ok(w.strip(PUNCT_STRIP))]
    if bad:
        return Cleaned("rejected", text, [f"mid_word_switch:{len(bad)}"])
    kn2en, casing = loanword_maps()
    if extra_map:
        kn2en = {**extra_map, **kn2en}  # curated list wins over learned entries
    out, fixes = [], 0
    for w in words:
        nw, changed = _convert_word(w, kn2en, casing)
        out.append(nw)
        fixes += changed
    return Cleaned("fixed" if fixes else "pass", " ".join(out), [], fixes)
