import sys
from collections import Counter
from pathlib import Path

for _d in ("run", "bench", "data", "train", "ops", "tools"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / _d))

from finetune_nemo import cap_copies  # noqa: E402


def rows():
    out = [{"id": f"a{i}", "text": "Hello sir, loan.", "conversation": str(i % 3)} for i in range(10)]
    out += [{"id": f"b{i}", "text": "hello sir loan", "conversation": "9"} for i in range(2)]  # same training text
    out += [{"id": "c0", "text": "other line", "conversation": "1"}]
    return out


def test_cap_keeps_at_most_n_per_sentence_and_spreads_conversations():
    kept = cap_copies(rows(), 3, seed=1)
    by_text = Counter(r["text"].lower().replace(",", "").replace(".", "") for r in kept)
    assert by_text["hello sir loan"] == 3 and by_text["other line"] == 1
    convs = {r["conversation"] for r in kept if r["id"][0] in "ab"}
    assert len(convs) == 3  # three copies from three different conversations


def test_cap_is_deterministic_and_keeps_order():
    a, b = cap_copies(rows(), 2, seed=7), cap_copies(rows(), 2, seed=7)
    assert [r["id"] for r in a] == [r["id"] for r in b]
    ids = [r["id"] for r in rows()]
    assert [r["id"] for r in a] == sorted((r["id"] for r in a), key=ids.index)
