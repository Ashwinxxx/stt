import pytest

from kanglish_stt.cleanup import clean, word_ok
from kanglish_stt.translit import comparable, similarity


@pytest.mark.parametrize("word", ["loan", "ಬೇಕು", "loanಗೆ", "WhatsAppಗೆ", "Runamargaದಿಂದ", "EMIನ", "whatsppಗೆ", "11A"])
def test_allowed_words(word):
    assert word_ok(word)


@pytest.mark.parametrize("word", ["amounಂಟ್", "ನೇame", "ಇನ್ಫಾರ್mಷನ್", "ತುಂಬಥhank", "Sಾಟ್ಸಆಪ್ಗೆ", "ಲೋನ್loan"])
def test_mid_word_switch_rejected(word):
    assert not word_ok(word)


def test_other_script_rejected():
    c = clean("குட் மார்னிங் ಸರ್ ರೋಣಮಾರ್ಲೆಯಿಂದ call ಮಾಡ್ತಿದೀನಿ")
    assert c.status == "rejected" and c.reasons == ["other_script:Tamil"]
    assert clean("होgold loನ್ ಬೇಕು m").reasons[0] == "other_script:Devanagari"


def test_empty_rejected():
    assert clean("  ").status == "rejected" and clean("").reasons == ["empty"]


def test_mid_word_clip_rejected():
    c = clean("ದಾವಣಗೆರೆಯಲ್ಲಿ ಬಿಸಿನೆಸ್ ಲೋನ್ಗೆ ಸಪೋರ್ಟ್ ಮಾಡುತ್ತೇವೆ sir amounಂಟ್ ಎಷ್ಟು ಬೇಕು")
    assert c.status == "rejected" and c.reasons == ["mid_word_switch:1"]


def test_loanwords_converted_with_suffix_kept():
    c = clean("ಹೌದು ಗಗನ್ ಸರ್ ಲೋನ್ ಬಗ್ಗೆ ನಾಳೆ ಮಾತಾಡೋಣ")
    assert c.status == "fixed" and c.text == "ಹೌದು ಗಗನ್ sir loan ಬಗ್ಗೆ ನಾಳೆ ಮಾತಾಡೋಣ" and c.fixes == 2
    assert clean("ಬಿಸಿನೆಸ್ ಲೋನ್ಗೆ ಸಪೋರ್ಟ್").text == "business loanಗೆ support"


def test_latin_variants_are_never_rewritten():
    # regression: "TO" (turnover variant) turned every "to" into "turnover"; lakhs -> lakh changed a spoken word
    assert clean("we want to buy a house which is thirty lakhs").text == "we want to buy a house which is thirty lakhs"
    assert clean("civil score").text == "civil score"
    assert clean("ಹದಿನೈದು lakhs ಬೇಕು").text == "ಹದಿನೈದು lakhs ಬೇಕು"


def test_domain_terms_and_casing():
    assert clean("ಇಎಂಐ ಎಷ್ಟು").text == "EMI ಎಷ್ಟು"
    assert clean("emi ಎಷ್ಟು whatsappಗೆ ಕಳ್ಸಿ").text == "EMI ಎಷ್ಟು WhatsAppಗೆ ಕಳ್ಸಿ"


def test_kannada_word_starting_like_loanword_untouched():
    # ಸರ್ is "sir", but ಸರ್ಕಾರ (government) is a different word: ಕಾರ is not a bound suffix
    c = clean("ಸರ್ಕಾರ ಲೋನ್")
    assert c.text == "ಸರ್ಕಾರ loan" and c.fixes == 1
    assert clean("ಅಂದಾಜು ಹನ್ನೆರಡು ಲಕ್ಷ ಬೇಕು").status == "pass"


def test_inspect_words_converts_and_flags_even_when_rejected():
    from kanglish_stt.cleanup import inspect_words
    text = "hi can you hear homlನ್ ಬೇಕಿತ್ತು ಸರ್ ಮn loanಗೆ நன்றி"
    assert clean(text).status == "rejected"
    toks = inspect_words(text)
    assert [t["flag"] for t in toks] == [None, None, None, None, "mixed_script", None, None, "mid_word_switch", None,
                                         "other_script:Tamil"]
    assert toks[6]["w"] == "sir" and toks[6]["changed"]          # still converted although the line is rejected
    assert [t["w"] for t in inspect_words(text, convert=False)][6] == "ಸರ್"


def test_comparable_and_similarity():
    assert comparable("ಲೋನ್") == "lon"
    assert similarity("gold loan ಬೇಕು sir", "ಗೋಲ್ಡ್ ಲೋನ್ ಬೇಕು ಸರ್") > 0.75
    assert similarity("salary ಎಷ್ಟಿದೆ", "EMI ಎಷ್ಟು ಕಟ್ಟೋಕಾಗುತ್ತೆ") < 0.5
