"""Main-pipeline back-translit (natural_kannada=True): colloquial Kannada stays Kannada, English still converts.
Needs data/work/labels/kannada_natural.json (built locally by scripts/data/indicvoices_kn.py --build-guard)."""
import pytest

from kanglish_stt.backtranslit import NATURAL_KANNADA, BackTransliterator

pytestmark = pytest.mark.skipif(not NATURAL_KANNADA.exists(), reason="natural Kannada list not built")


@pytest.fixture(scope="module")
def bt():
    return BackTransliterator.from_config(natural_kannada=True)


@pytest.mark.parametrize("text", ["ಹಾಂ ಸರಿ", "ಒಂದ್ ನಿಮಿಷ", "ನೀವ್ ಬನ್ನಿ", "ಯಾರ್ ಮಾತಾಡ್ತಿರೋದು", "ಅಕ್ಕಿ ಬೇಕು", "ನಮ್ ಮನೆ"])
def test_colloquial_kannada_stays(bt, text):
    # the default list turned these into home / and / new / your / okay / name
    assert bt.convert(text)[0] == text


@pytest.mark.parametrize("text, english", [("ಲೋನ್ ಬೇಕು", "loan"), ("ಡಾಕ್ಯುಮೆಂಟ್ಸ್ ಕಳಿಸಿ", "documents"),
                                           ("ಸ್ಯಾಲರಿ ಸ್ಲಿಪ್", "salary slip")])
def test_english_still_converts(bt, text, english):
    assert english in bt.convert(text)[0]


def test_default_is_the_auto_lexicon():
    # 2026-11-13 (owner): the default protection is the data-driven Kannada lexicon (configs/backtranslit.yaml
    # protection: auto), for every model; common Kannada such as ಹಾಂ ಸರಿ stays Kannada
    bt = BackTransliterator.from_config()
    assert bt.protection.startswith("auto") and bt.kannada_stems == ()
    assert bt.convert("ಹಾಂ ಸರಿ")[0] == "ಹಾಂ ಸರಿ"
