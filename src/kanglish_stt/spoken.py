"""Formal script word -> spoken (colloquial) form, learned from model drafts. Step 2b of the automation plan.

The role-play script is written formally (ತಿಳಿಸುತ್ತೇವೆ); speakers say it colloquially (ತಿಳಿಸ್ತೇವೆ). STYLE_GUIDE §3 wants the spoken form.
Per-clip word swaps would also copy the model's mistakes (e.g. truncated last words: ಬೇಕು -> ಬೇಕ), so:
  1. align script and draft words (dynamic programming on cross-script word similarity)
  2. build a TABLE over many clips: accept script->draft pairs that are Kannada-only, similar (>= MIN_SIM), frequent
     (>= MIN_COUNT), a substantial share of that script word's alignments (>= MIN_SHARE), and real draft words
  3. in one clip, swap a script word only when THIS clip's draft has the accepted spoken form at that position
Built from train/dev only; never applied to test references.
"""
from collections import Counter

from kanglish_stt.translit import comparable, similarity

MIN_SIM, MIN_COUNT, MIN_SHARE, MIN_WORD_FREQ = 0.6, 3, 0.3, 3
PUNCT = ".,?!;:\"'()"


def _core(w: str) -> str:
    return w.strip(PUNCT)


def kannada_only(w: str) -> bool:
    c = _core(w)
    return bool(c) and all(0x0C80 <= ord(ch) <= 0x0CFF or ch in "‌‍" for ch in c)


def align(script_words: list[str], draft_words: list[str], gap: float = 0.6) -> list[tuple[int, int]]:
    """Index pairs (i, j) of aligned script/draft words (substitutions only), minimum-cost alignment."""
    n, m = len(script_words), len(draft_words)
    sim = [[similarity(_core(a), _core(b)) for b in draft_words] for a in script_words]
    cost = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        cost[i][0] = i * gap
    for j in range(1, m + 1):
        cost[0][j] = j * gap
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            cost[i][j] = min(cost[i - 1][j - 1] + (1 - sim[i - 1][j - 1]), cost[i - 1][j] + gap, cost[i][j - 1] + gap)
    pairs, i, j = [], n, m
    while i > 0 and j > 0:
        if abs(cost[i][j] - (cost[i - 1][j - 1] + 1 - sim[i - 1][j - 1])) < 1e-9:
            pairs.append((i - 1, j - 1))
            i, j = i - 1, j - 1
        elif abs(cost[i][j] - (cost[i - 1][j] + gap)) < 1e-9:
            i -= 1
        else:
            j -= 1
    return pairs[::-1]


def build_table(examples: list[tuple[str, str]], draft_word_freq: Counter, rejected: set | None = None) -> dict:
    """examples: (script_text, draft_text). Returns {script_word: spoken_form} accepted by the rules above.
    rejected: {(formal, spoken)} pairs a human ruled out (configs/spoken_forms.yaml)."""
    rejected = rejected or set()
    pair_n, word_n = Counter(), Counter()
    for script, draft in examples:
        s_words, d_words = script.split(), draft.split()
        for i, j in align(s_words, d_words):
            s, d = _core(s_words[i]), _core(d_words[j])
            if kannada_only(s):
                word_n[s] += 1
                if kannada_only(d) and d != s:
                    pair_n[(s, d)] += 1
    table = {}
    for (s, d), n in pair_n.most_common():
        if (s, d) in rejected or s in table or n < MIN_COUNT or n / word_n[s] < MIN_SHARE or draft_word_freq[d] < MIN_WORD_FREQ:
            continue
        if similarity(s, d) >= MIN_SIM and len(comparable(d)) >= 0.6 * len(comparable(s)):
            table[s] = d
    return table


def apply_names(label: str, ic_draft: str, sv_draft: str = "") -> tuple[str, int, int]:
    """Names in Kannada script from IndicConformer (decision 2026-11-03: it is much better at names).

    A Latin name in the label (scoring.is_name) is replaced by IndicConformer's aligned word when that word is pure
    Kannada and is the same name (romanised similarity >= 0.8, or <= 1 letter apart for >= 3 letters): the script line
    supports it. Only in Kannada sentences (more Kannada than Latin non-name words), per STYLE_GUIDE §6.
    Returns (text, names replaced, of which SraVaani's aligned word disagreed with IndicConformer's)."""
    from kanglish_stt.scoring import edit_distance, is_name

    words = label.split()
    names = [i for i, w in enumerate(words) if is_name(w)]
    others = [w for i, w in enumerate(words) if i not in names]
    if not names or sum(kannada_only(w) for w in others) < sum(_core(w).isascii() and _core(w).isalpha() for w in others):
        return label, 0, 0
    ic_words, sv_words = ic_draft.split(), sv_draft.split()
    ic_pairs, sv_pairs = dict(align(words, ic_words)), dict(align(words, sv_words)) if sv_words else {}
    replaced = disagreed = 0
    for i in names:
        j = ic_pairs.get(i)
        if j is None or not kannada_only(ic_words[j]):
            continue
        a, b = comparable(_core(words[i])), comparable(_core(ic_words[j]))
        if similarity(a, b) >= 0.8 or (min(len(a), len(b)) >= 3 and edit_distance(a, b) <= 1):
            k = sv_pairs.get(i)
            disagreed += k is None or comparable(_core(sv_words[k])) != b
            words[i] = words[i].replace(_core(words[i]), _core(ic_words[j]))
            replaced += 1
    return " ".join(words), replaced, disagreed


def apply_spoken(script: str, draft: str, table: dict) -> tuple[str, list[tuple[str, str]]]:
    """Swap script words for their spoken form where this clip's draft has it. Returns (text, [(formal, spoken)])."""
    s_words, d_words = script.split(), draft.split()
    swaps = []
    for i, j in align(s_words, d_words):
        s, d = _core(s_words[i]), _core(d_words[j])
        if table.get(s) == d:
            s_words[i] = s_words[i].replace(s, d)
            swaps.append((s, d))
    return " ".join(s_words), swaps
