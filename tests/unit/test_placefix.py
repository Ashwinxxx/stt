import pytest

from kanglish_stt.placefix import correct


@pytest.mark.parametrize("text, fixed", [
    ("plot in Hasur road", "plot in Hosur road"),
    ("plot in hossur road", "plot in Hosur road"),
    ("koramangla 5th block", "Koramangala 5th block"),
    ("whitefeild", "Whitefield"),
    ("Raichuruಅಲ್ಲಿ ಇದ್ದೀನಿ", "Raichurಅಲ್ಲಿ ಇದ್ದೀನಿ"),  # a Kannada suffix stays attached
])
def test_place_names_fixed(text, fixed):
    assert correct(text)[0] == fixed


@pytest.mark.parametrize("text", [
    "my house is near the hose",    # common English words are never places
    "user name",
    "ನಾನು ಹೊಸ ಮನೆ",                 # Kannada script untouched (ಹೊಸ = new)
    "I live in Hosur",              # already right
    "loan ಬೇಕು",
])
def test_left_alone(text):
    assert correct(text) == (text, [])
