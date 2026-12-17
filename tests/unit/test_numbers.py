import pytest

from kanglish_stt.numbers import digit_expressions, normalise_numbers, parse_run, recover_digits, word_value


@pytest.mark.parametrize("words, value", [
    ("ನಲವತ್ತೈದು ಲಕ್ಷ", 4500000), ("ಇಪ್ಪತ್ತೊಂದು", 21), ("ಇಪ್ಪತ್ತಮೂರು", 23), ("ತೊಂಬತ್ತೊಂಬತ್ತು", 99),
    ("ಏಳುನೂರ ಐವತ್ತು", 750), ("ಎರಡು ಲಕ್ಷ", 200000), ("ಒಂದೂವರೆ ಕೋಟಿ", 15000000), ("ಇಪ್ಪತ್ತೈದು ಸಾವಿರ", 25000),
    ("forty five lakh", 4500000), ("seven hundred fifty", 750), ("two thousand twenty four", 2024),
    ("twenty-five thousand", 25000), ("nine eight four five", "9845"),
])
def test_parse_run(words, value):
    assert parse_run(words.split()) == value


def test_not_numbers():
    assert word_value("ಬೇಕು") is None and parse_run(["ಲಕ್ಷ"]) is None


def test_digit_expressions():
    assert [v for _, _, v in digit_expressions("₹2,00,000 ಬೇಕು. 45 lakh, CIBIL 780, 1 year")] == [200000, 4500000, 780, 1]


def test_recover_digits_uses_spoken_language_and_checks_value():
    text, rec, unres = recover_digits("Amount 45 lakh ಬೇಕು sir", "amount ನಲವತ್ತೈದು ಲಕ್ಷ ಬೇಕು ಸರ್")
    assert (text, rec, unres) == ("Amount ನಲವತ್ತೈದು ಲಕ್ಷ ಬೇಕು sir", 1, 0)
    assert recover_digits("CIBIL 780 ಇದೆ", "cibil seven hundred eighty ಇದೆ")[0] == "CIBIL seven hundred eighty ಇದೆ"
    # misheard number in the draft: value differs, so nothing is replaced
    assert recover_digits("45 lakh ಬೇಕು", "ನಲವತ್ತೊಂದು ಲಕ್ಷ ಬೇಕು") == ("45 lakh ಬೇಕು", 0, 1)


def test_normalise_numbers_matches_script_and_speech():
    assert normalise_numbers("₹45 lakh ಬೇಕು") == normalise_numbers("ನಲವತ್ತೈದು ಲಕ್ಷ ಬೇಕು") == "4500000 ಬೇಕು"


@pytest.mark.parametrize("text, value", [
    # 2026-11-19: a spaced ನೂರು multiplies what precedes it (was added: ಏಳು ನೂರು ಐವತ್ತು -> 157)
    ("ಏಳು ನೂರು ಐವತ್ತು", "750"), ("ನೂರು", "100"), ("ನೂರು ಐವತ್ತು", "150"), ("ಎರಡು ನೂರು", "200"),
    ("ಏಳು ನೂರ ಐವತ್ತು", "750"), ("ಐದು ಸಾವಿರ ಏಳು ನೂರು", "5700"), ("ಐದು ಲಕ್ಷ ಏಳು ನೂರು", "500700"),
    ("ಏಳು ನೂರು ಐವತ್ತು ಸಾವಿರ", "750000"), ("ನೂರು ಸಾವಿರ", "100000"), ("ಎರಡು ಕೋಟಿ ಮೂರು ನೂರು", "20000300"),
    ("ಮೂರು ಕೋಟಿ ಎರಡು ಲಕ್ಷ ಐದು ಸಾವಿರ ಏಳು ನೂರು ಐವತ್ತು", "30205750"),
    # joined forms are unchanged
    ("ಏಳುನೂರ ಐವತ್ತು", "750"), ("ಎರಡು ಸಾವಿರದ ಐನೂರು", "2500"), ("ಏಳ್ನೂರು", "700"),
    # English still the same
    ("seven hundred fifty", "750"), ("two hundred thousand", "200000"), ("ten thousand five hundred", "10500"),
])
def test_kannada_hundreds(text, value):
    assert normalise_numbers(text) == value


@pytest.mark.parametrize("text, value", [
    # 2026-11-19: multipliers that do not descend start a second number (were added up: 110000)
    ("fifty thousand sixty thousand", "50000 60000"), ("ಐವತ್ತು ಸಾವಿರ ಅರವತ್ತು ಸಾವಿರ", "50000 60000"),
    ("two lakh three lakh", "200000 300000"), ("ಒಂದು ಕೋಟಿ ಎರಡು ಕೋಟಿ", "10000000 20000000"),
    ("ten thousand twenty lakh", "10000 2000000"),
    # descending multipliers are one number
    ("five lakh fifty thousand", "550000"), ("one crore twenty lakh", "12000000"), ("ಐದು ಲಕ್ಷ ಐವತ್ತು ಸಾವಿರ", "550000"),
])
def test_repeated_multiplier_is_two_numbers(text, value):
    assert normalise_numbers(text) == value
