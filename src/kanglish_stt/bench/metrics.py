"""Per-response metrics. Every dashboard number is a sum over these per-response counts.

Word level, on the scorer's normalisation (kanglish_stt.scoring.normalise: NFC, tags removed, Latin lower-cased,
numbers to digits, punctuation removed): a minimum-edit alignment gives H (hits), S, D, I.
  WER = (S + D + I) / N            N = reference words = H + S + D   (the gate's "MER", mixed error rate, is this)
  MER = (S + D + I) / (H + S + D + I)   match error rate, 0..1
  CER = (S + D + I) / N            on characters of the normalised text, spaces kept
Kannada vs English: S, D and H are counted by the REFERENCE word's script, I by the HYPOTHESIS word's script.
Gate metrics come from the same functions as scripts/bench/eval_gate.py (score_pair): CER names-either-script, Kannada kept,
English written in Latin.
Slots (kanglish_stt.slots.SLOTS on reference and output): correct, wrong (both found, different), missed (expected,
none found), extra (none expected, one found), none (neither).
"""
from kanglish_stt.cleanup import script_of

BENCH_SLOTS = ("amount", "loan_type", "want", "place", "phone", "loan_purpose", "yes_no")


def align(ref: list, hyp: list) -> list[tuple[str, object, object]]:
    """Minimum-edit alignment: [(op, ref_item, hyp_item)], op '=' hit, 'S', 'D' (hyp None), 'I' (ref None).
    Ties prefer substitution, then deletion, so S/D/I counts are those of the standard Levenshtein path."""
    n, m = len(ref), len(hyp)
    d = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        d[i][0] = i
    for j in range(1, m + 1):
        d[0][j] = j
    for i in range(1, n + 1):
        ri, row, prev = ref[i - 1], d[i], d[i - 1]
        for j in range(1, m + 1):
            row[j] = min(prev[j - 1] + (ri != hyp[j - 1]), prev[j] + 1, row[j - 1] + 1)
    out, i, j = [], n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0 and d[i][j] == d[i - 1][j - 1] + (ref[i - 1] != hyp[j - 1]):
            out.append(("=" if ref[i - 1] == hyp[j - 1] else "S", ref[i - 1], hyp[j - 1]))
            i, j = i - 1, j - 1
        elif i > 0 and d[i][j] == d[i - 1][j] + 1:
            out.append(("D", ref[i - 1], None))
            i -= 1
        else:
            out.append(("I", None, hyp[j - 1]))
            j -= 1
    return out[::-1]


def counts(ops) -> dict:
    c = {"=": 0, "S": 0, "D": 0, "I": 0}
    for op, _, _ in ops:
        c[op] += 1
    return {"hits": c["="], "subs": c["S"], "dels": c["D"], "ins": c["I"], "n": c["="] + c["S"] + c["D"]}


def word_script(w: str) -> str:
    """'kn' when the word has any Kannada letter, 'en' when it has Latin letters, else 'other' (digits)."""
    scripts = {script_of(ch) for ch in w}
    if "kannada" in scripts:
        return "kn"
    if "latin" in scripts:
        return "en"
    return "other"


def by_script(ops) -> dict:
    out = {f"{s}_{k}": 0 for s in ("kn", "en") for k in ("n", "hits", "subs", "dels", "ins")}
    for op, r, h in ops:
        s = word_script(r if r is not None else h)
        if s not in ("kn", "en"):
            continue
        if op == "I":
            out[f"{s}_ins"] += 1
            continue
        out[f"{s}_n"] += 1
        out[f"{s}_{ {'=': 'hits', 'S': 'subs', 'D': 'dels'}[op] }"] += 1
    return out


def slot_outcomes(ref: str | None, hyp: str) -> dict:
    from kanglish_stt.slots import SLOTS

    def val(f, t):
        try:
            v = f(t) if t else None
        except Exception:  # noqa: BLE001  (an extractor must never break a benchmark)
            v = None
        return sorted(v) if isinstance(v, (set, frozenset)) else v

    out = {}
    for name in BENCH_SLOTS:
        f = SLOTS[name]
        got = val(f, hyp)
        if ref is None:
            out[name] = {"expected": None, "got": got, "outcome": "unscored"}
            continue
        exp = val(f, ref)
        if exp is None:
            outcome = "none" if got is None else "extra"
        elif got is None:
            outcome = "missed"
        else:
            outcome = "correct" if got == exp else "wrong"
        out[name] = {"expected": exp, "got": got, "outcome": outcome}
    return out


def score(reference: str | None, output: str) -> dict:
    """All per-response metric columns for bench_responses (reference None: only the slots found)."""
    from kanglish_stt.scoring import normalise, score_pair
    if reference is None:
        return {"slots": slot_outcomes(None, output)}
    r, h = normalise(reference), normalise(output)
    wops = align(r.split(), h.split())
    w = counts(wops)
    c = counts(align(list(r), list(h)))
    sp = score_pair(reference, output)
    return {
        "n_words": w["n"], "hits": w["hits"], "subs": w["subs"], "dels": w["dels"], "ins": w["ins"],
        **by_script(wops),
        "n_chars": c["n"], "c_hits": c["hits"], "c_subs": c["subs"], "c_dels": c["dels"], "c_ins": c["ins"],
        "cer_ne_err": sp["char_err_ne"], "cer_ne_n": sp["ref_chars_ne"],
        "kn_ref": sp["kn_ref"], "kn_kept": sp["kn_kept"], "kn_latinised": sp["kn_latin"],
        "en_ref": sp["ref_en"], "en_latin": sp["en_hit_strict"],
        "alignment": [[op, a, b] for op, a, b in wops],
        "slots": slot_outcomes(reference, output),
    }


def rate(num: float, den: float) -> float | None:
    return None if not den else num / den
