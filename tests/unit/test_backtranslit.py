from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(not Path("data/work/transcripts/lines.jsonl").exists() or
                                not Path("configs/backtranslit.yaml").exists(), reason="script data / tuned config not built")


@pytest.fixture(scope="module")
def bt():
    pytest.importorskip("wordfreq")
    from kanglish_stt.backtranslit import BackTransliterator
    return BackTransliterator.from_config()


@pytest.mark.parametrize("kn, en", [("ಪ್ಲೀಸ್", "please"), ("ಫಿಫ್ಟೀನ್", "fifteen"), ("ಥೌಸಂಡ್", "thousand"),
                                    ("ಪರ್ಸನಲ್", "personal"), ("ಡಾಕ್ಯುಮೆಂಟ್", "document"), ("ಲಾಕ್ಸ್", "lakhs")])
# 2026-11-13: ಕೆನ್ -> can dropped (owner: an ad-hoc case; only the old hand map knew it)
def test_english_in_kannada_script_back_to_latin(bt, kn, en):
    assert bt.convert(kn)[0] == en


@pytest.mark.parametrize("kn", ["ನನಗೆ", "ಬೇಕು", "ಮಾಡ್ತೀನಿ", "ಹೇಗೆ", "ಬೇಕಾಗಿತ್ತು", "ಲಕ್ಷ", "ನಮಸ್ಕಾರ", "ಇದ್ಯಾ", "ಬೈ"])
def test_real_kannada_is_never_converted(bt, kn):
    assert bt.convert(kn) == (kn, 0)


# regression 2026-11-04: ಬೇಡಿ ("don't") became "beady" in the voice tool. Before the stem guard
# (configs/kannada_lexicon.yaml) these also flipped: ಬೇಡಾ bidar, ಬೇಡ್ರಿ berry, ಬೇಡ್ bed, ಬೇಕೂ bike, ಬೇಕ್ bike,
# ಬೇಕಾದರೆ secondary. Want / don't want must survive every form, alone, with a suffix, and in a sentence.
WANT_DONT = ["ಬೇಕು", "ಬೇಕ", "ಬೇಕಾ", "ಬೇಕೇ", "ಬೇಕೂ", "ಬೇಕ್", "ಬೇಕಿತ್ತು", "ಬೇಕಾಗಿತ್ತು", "ಬೇಕಾಗಿದೆ", "ಬೇಕಾದ್ರೆ",
             "ಬೇಕಾದರೆ", "ಬೇಕಲ್ಲ", "ಬೇಕಿಲ್ಲ", "ಬೇಕಾಗಿಲ್ಲ", "ಬೇಕಂತೆ", "ಬೇಡ", "ಬೇಡಿ", "ಬೇಡಾ", "ಬೇಡ್", "ಬೇಡವಾ", "ಬೇಡ್ವಾ",
             "ಬೇಡವೇ", "ಬೇಡಪ್ಪ", "ಬೇಡ್ರಿ", "ಬೇಡವಿತ್ತು", "ಬೇಡಂತೆ", "ಬೇಡಲ್ಲ"]


@pytest.mark.parametrize("kn", WANT_DONT)
def test_want_and_dont_want_never_become_english(bt, kn):
    assert bt.convert(kn) == (kn, 0)
    assert bt.convert(kn + "ಗೆ") == (kn + "ಗೆ", 0)


def test_dont_want_sentence_keeps_meaning(bt):
    out, n = bt.convert("ಇಲ್ಲ ಲೋನ್ ಬೇಡಿ ಥ್ಯಾಂಕ್ಸ್")
    assert out.split()[2] == "ಬೇಡಿ" and "loan" in out and "beady" not in out


def test_suffix_kept_and_sentence(bt):
    assert bt.convert("ಲೋನ್ಗೆ")[0] == "loanಗೆ"
    out, n = bt.convert("ನನಗೆ ಈಗ ಲೋನ್ ಬೇಕು ಪ್ಲೀಸ್")
    assert out == "ನನಗೆ ಈಗ loan ಬೇಕು please" and n == 2


def test_runs_of_english_words_convert_again(bt):
    # the "isolated words only" guard is off (it removed most correct conversions on scripted Kanglish)
    out, n = bt.convert("ನನಗೆ ಈಗ ಪರ್ಸನಲ್ ಲೋನ್ ಬೇಕು ಪ್ಲೀಸ್")
    assert out == "ನನಗೆ ಈಗ personal loan ಬೇಕು please" and n == 3


# rare brand names (ಸ್ಕೋಡಾ -> skoda) are weak evidence too: they need the curated map to convert
@pytest.mark.parametrize("kn", ["ಮಾಡ್ತೇನೆ", "ಈವರ", "ಮೋಂಥ", "ಕನ", "ಲಾಕ್ಡೌನ್", "ಸ್ಕೋಡಾ"])
def test_weak_matches_stay_in_kannada_script(bt, kn):
    # from a natural 33 s test: these came out as martini / ivory / manta / canoe / lockdown. Weak evidence (rare
    # English word, or a close rival) -> left as written instead of guessed
    assert bt.convert(kn) == (kn, 0)


def test_colloquial_naan_is_kannada(bt):
    assert bt.convert("ನಾನ್ ಬಂದೆ") == ("ನಾನ್ ಬಂದೆ", 0)


def test_lone_word_converts(bt):
    assert bt.convert("ಲೋನ್") == ("loan", 1)


def test_never_outputs_offensive_words(bt):
    from kanglish_stt.backtranslit import NEVER_OUTPUT
    assert not (NEVER_OUTPUT & set(bt.zipf))
    bt.strong_sim = bt.strong_margin = bt.strong_zipf = 0.0  # even with the old, weak-match rule
    out, _ = bt.convert("ನೇಗ ಕಮತ್")  # a name: came out as a slur before
    assert "nigga" not in out.lower()
