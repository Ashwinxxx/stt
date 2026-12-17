"""Back-translit with the data-driven Kannada lexicon (configs/backtranslit.yaml protection: auto)."""
import pytest

from kanglish_stt.backtranslit import AUTO_LEXICON, BackTransliterator

pytestmark = pytest.mark.skipif(not AUTO_LEXICON.exists(), reason="run scripts/data/build_kannada_lexicon.py first")


@pytest.fixture(scope="module")
def bt():
    return BackTransliterator.from_config().use_auto_lexicon(2, 0.5, False, False)


@pytest.mark.parametrize("text", ["ನಂಗೆ", "ನಂದು", "ನಂಗೆ ಒಂದು ಇಪ್ಪತ್ತು ಲಕ್ಷ", "ಬೇಡ್ sir", "ನಂಗೆ ಬೇಡ", "ಹಾಂ ಸರಿ",
                                  "ನೀವ್ ಎಲ್ಲಿಂದ ಮಾತಾಡ್ತಿರೋದು"])
def test_common_kannada_stays(bt, text):  # tests/regression/real_mistakes.yaml rm003: ನಂಗೆ / ನಂದು never "name"
    assert bt.convert(text) == (text, 0)


@pytest.mark.parametrize("text,want", [("ನಂಗೆ ಲೋನ್ ಬೇಕು", "ನಂಗೆ loan ಬೇಕು"), ("ಡಾಕ್ಯುಮೆಂಟ್ಸ್ ಕಳಿಸಿ", "documents ಕಳಿಸಿ")])
def test_loanword_between_kannada_converts(bt, text, want):
    assert bt.convert(text)[0] == want


def test_clipped_form_inherits_protection(bt):
    assert bt.is_kannada("ಬೇಡ್")  # rare clipped spelling, common full form ಬೇಡ


def test_no_hand_lists_in_auto_mode(bt):
    assert bt.kannada_stems == () and bt.protection.startswith("auto")
