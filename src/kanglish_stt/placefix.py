"""Post-correction of place names (configs/place_names.yaml): "hasur road" -> "Hosur road".

A Latin word, or two neighbouring Latin words written apart ("jaya nagar"), is replaced by the canonical place name when
its phonetic key (kanglish_stt.backtranslit.en_key) equals the place's key, or is one edit away for keys of 6+ letters.
Never touched: Kannada script, the canonical spelling itself, and common English words (wordfreq zipf >= COMMON_ZIPF:
"house", "hose"), unless the word is a place's own spelling variant. Deterministic, no model.
"""
import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMON_ZIPF = 3.5
_LATIN = re.compile(r"^([^A-Za-z]*)([A-Za-z]+)([^A-Za-z]*)$")


def _edit(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


@lru_cache(maxsize=1)
def places() -> dict[str, str]:
    """phonetic key of the place written as one word -> canonical spelling."""
    import yaml

    from kanglish_stt.backtranslit import en_key
    cfg = yaml.safe_load((ROOT / "configs/place_names.yaml").read_text(encoding="utf-8"))
    out = {}
    for names in cfg.values():
        for name in names:
            out.setdefault(en_key(name.replace(" ", "")), name)
    return out


def _match(word: str) -> str | None:
    from kanglish_stt.backtranslit import en_key
    key = en_key(word)
    if len(key) < 4:
        return None
    table = places()
    if key in table:
        return table[key]
    if len(key) >= 6:
        near = [p for k, p in table.items() if abs(len(k) - len(key)) <= 1 and _edit(k, key) <= 1]
        if len(near) == 1:
            return near[0]
    return None


def _common(word: str) -> bool:
    from wordfreq import zipf_frequency
    return zipf_frequency(word.lower(), "en") >= COMMON_ZIPF


def correct(text: str) -> tuple[str, list[tuple[str, str]]]:
    """(text with place names fixed, [(was, now)])."""
    words = (text or "").split()
    canon_lower = {p.lower().replace(" ", "") for p in places().values()}
    out, changes, i = [], [], 0
    while i < len(words):
        m1 = _LATIN.match(words[i])
        if m1:
            m2 = _LATIN.match(words[i + 1]) if i + 1 < len(words) else None
            if m2 and not m1.group(3) and not m2.group(1):  # two words written apart: "jaya nagar"
                joined = m1.group(2) + m2.group(2)
                place = _match(joined)
                if place and joined.lower() not in canon_lower and not (_common(m1.group(2)) and _common(m2.group(2))):
                    out.append(m1.group(1) + place + m2.group(3))
                    changes.append((f"{words[i]} {words[i + 1]}", place))
                    i += 2
                    continue
            core = m1.group(2)
            if core.lower() not in canon_lower and not _common(core):
                place = _match(core)
                if place and " " not in place:
                    out.append(m1.group(1) + place + m1.group(3))
                    changes.append((words[i], place))
                    i += 1
                    continue
        out.append(words[i])
        i += 1
    return " ".join(out), changes
