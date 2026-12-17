"""Amount-unit safety net (src/kanglish_stt/unitfix.py): each rule, and no change without a number before."""
import pytest

from kanglish_stt.unitfix import fix_units, is_number


@pytest.mark.parametrize("text,want", [
    ("two crows", "two crores"),
    ("four cross", "four crores"),
    ("three cores", "three crores"),
    ("one crow", "one crore"),
    ("fifty lack", "fifty lakh"),
    ("five luck", "five lakh"),
    ("ten lac", "ten lakh"),
    ("twenty lacks", "twenty lakhs"),
    ("thirty lucks", "thirty lakhs"),
    ("forty lacs", "forty lakhs"),
])
def test_each_rule_after_english_number(text, want):
    assert fix_units(text) == (want, 1)


def test_real_mistake_2026_11_13():  # tests/regression/real_mistakes.yaml case rm001: Kannada before, "two crows"
    assert fix_units("ಕೋಟಿ ಅಂದ್ರೆ two crows")[0] == "ಕೋಟಿ ಅಂದ್ರೆ two crores"


@pytest.mark.parametrize("text,want", [
    ("5 crows", "5 crores"),            # digits
    ("2.5 lack", "2.5 lakh"),           # decimal
    ("ಎರಡು cross", "ಎರಡು crores"),      # Kannada number word
    ("ಐದ್ lack", "ಐದ್ lakh"),           # clipped Kannada number
    ("half crow", "half crore"),
    ("hundred lacks", "hundred lakhs"),
    ("three point five crows", "three point five crores"),
])
def test_number_forms(text, want):
    assert fix_units(text)[0] == want


def test_suffix_and_punctuation_kept():
    assert fix_units("two crowsಗೆ")[0] == "two croresಗೆ"
    assert fix_units("fifty lack, sir")[0] == "fifty lakh, sir"
    assert fix_units("two Crows.")[0] == "two crores."


@pytest.mark.parametrize("text", [
    "crows",                      # nothing before
    "the crows are flying",
    "good luck sir",
    "cross check the documents",
    "lack of documents",
    "loan cross ಆಗಿದೆ",
    "my luck",
    "core banking",
    "ಎರಡು ಕೋಟಿ",
    "lakh crore",                 # a unit is not a number
    "a crow",                     # "a" is not a number
    "point crows",
])
def test_no_change_without_number_before(text):
    assert fix_units(text) == (text, 0)


def test_number_after_does_not_count():
    assert fix_units("crows two")[0] == "crows two"
    assert fix_units("luck five lakh")[0] == "luck five lakh"


def test_only_listed_spellings():
    assert fix_units("two crowd")[0] == "two crowd"
    assert fix_units("five lake")[0] == "five lake"
    assert fix_units("five lock")[0] == "five lock"


def test_is_number():
    assert is_number("two") and is_number("ಎರಡು") and is_number("12") and is_number("ಐದ್")
    assert not is_number("lakh") and not is_number("a") and not is_number("loan") and not is_number("")
