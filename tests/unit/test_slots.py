import pytest

from kanglish_stt.slots import amount, loan_type, phone, places_in, slot_hits, yes_no


@pytest.mark.parametrize("text, value", [
    ("fifty lakhs for the new house", 5_000_000), ("ಐವತ್ತು ಲಕ್ಷ loan ಬೇಕು", 5_000_000),
    ("three point five crore needed", 35_000_000), ("42 lakhs home loan", 4_200_000), ("ಹೌದು sir", None),
])
def test_amount(text, value):
    assert amount(text) == value


# 2026-11-11 amount fixes, one group per error type (made-up sentences, no real transcripts)
@pytest.mark.parametrize("text, value", [
    ("ಏಳು laksha ಬೇಕಿತ್ತು", 700_000), ("seven laksha loan", 700_000),             # lakh spellings
    ("ಎರಡು koti project", 20_000_000), ("2 cr budget", 20_000_000),                 # crore spellings
    ("ಮೂವತ್ತು savira salary", 30_000), ("thirty saavira", 30_000),                  # thousand spellings
])
def test_amount_spoken_spellings(text, value):
    assert amount(text) == value


@pytest.mark.parametrize("text, value", [
    ("ಏಳ್ ಲಕ್ಷ ಸಾಕು", 700_000), ("ಹತ್ತ್ ಲಕ್ಷ", 1_000_000), ("ಎರಡ್ ಕೋಟಿ", 20_000_000),  # clipped Kannada numbers
])
def test_amount_clipped_kannada_numbers(text, value):
    assert amount(text) == value


@pytest.mark.parametrize("text, value", [
    ("eight lakhs-ಗೆ apply", 800_000), ("8 lakhsಗೆ apply", 800_000), ("twelve lakhನಷ್ಟು", 1_200_000),
])
def test_amount_kannada_suffix_on_latin_word(text, value):
    assert amount(text) == value


@pytest.mark.parametrize("text, value", [
    ("7 lakh 25 thousand", 725_000), ("1 crore 40 lakh", 14_000_000),             # digit compounds
    ("seven lakh twenty five thousand", 725_000), ("ಏಳು ಲಕ್ಷ ಇಪ್ಪತ್ತೈದು ಸಾವಿರ", 725_000),
    ("salary 40 thousand, loan 7 lakh", 700_000),                                  # not adjacent: no merge
    ("7 lakh loan and EMI 9 thousand", 700_000),
])
def test_amount_compounds(text, value):
    assert amount(text) == value


@pytest.mark.parametrize("text, value", [
    ("three and half lakh", 350_000), ("three and a half lakhs", 350_000), ("ಮೂರೂವರೆ ಲಕ್ಷ", 350_000),
    ("3.5 lakh", 350_000), ("three point five lakh", 350_000),
])
def test_amount_decimals_and_halves(text, value):
    assert amount(text) == value


@pytest.mark.parametrize("text, value", [
    ("6-7 lakh", 700_000), ("6 to 7 lakhs", 700_000), ("six or seven lakh", 700_000),
    ("ಆರು ಏಳು ಲಕ್ಷ", 700_000),                                                    # spoken range -> upper value
    ("twenty seven lakh", 2_700_000), ("ಇಪ್ಪತ್ತು ಏಳು ಲಕ್ಷ", 2_700_000),              # tens + unit is NOT a range
])
def test_amount_ranges(text, value):
    assert amount(text) == value


def test_amount_ignores_small_numbers_and_years():
    assert amount("lakhs") is None and amount("2 years") is None and amount("year 2024") == 2024


def test_loan_type_needs_loan_after_it():
    assert loan_type("I want a home loan") == "home" and loan_type("car loan ಬೇಕು") == "vehicle"
    assert loan_type("I am at home") is None


@pytest.mark.parametrize("text, v", [("ಹೌದು sir", "yes"), ("ಇಲ್ಲ", "no"), ("yes", "yes"), ("no sir", "no"),
                                     ("fifty lakhs extra ಕೊಡ್ತೀನಿ ಅಂತ", None)])
def test_yes_no(text, v):
    assert yes_no(text) == v


def test_phone_is_not_an_amount_or_pincode():
    # one number token of 6-9 digits is an amount / PIN code, not a phone (benchmark finding, 2026-11-16)
    assert phone("loan 170000 beku") is None
    assert phone("total 2200000 aagutte") is None
    assert phone("ok. 5500000 is the figure.") is None
    assert phone("pincode 560001") is None
    # a full number in any form is still a phone
    assert phone("my number 1234567890") == "1234567890"
    assert phone("12345 67890") == "1234567890"
    assert phone("one two three four five six seven eight nine zero") == "1234567890"
    # digits given one by one (partial numbers too) are still a phone
    assert phone("1 2 3 4 5 6") == "123456"


def test_phone_digits_spoken_and_written():
    assert phone("my number is nine eight four five zero one two") == "9845012"
    assert phone("9 8 4 5 0 1") == "984501" and phone("five lakhs") is None


def test_places_and_hits():
    assert places_in("plot in Hosur road") == frozenset({"Hosur"})
    h = slot_hits("ಐವತ್ತು ಲಕ್ಷ home loan ಬೇಕು", "fifteen lakhs home loan ಬೇಡ")
    assert h["amount"] == (True, False) and h["loan_type"] == (True, True) and h["want"] == (True, False)
    assert h["phone"] == (False, False)


@pytest.mark.parametrize("text, purposes", [
    ("ನನ್ನ ಮಗನ college fees ಗಾಗಿ loan ಬೇಕು", {"education"}),
    ("college feesಗಾಗಿ", {"education"}),                 # Kannada suffix attached to the English word
    ("shop expand ಮಾಡೋಕೆ", {"business"}),
    ("hospital surgery ಗೆ ಮತ್ತು ಮದುವೆ ಖರ್ಚಿಗೆ", {"medical", "wedding"}),
    ("ಮನೆ ಕಟ್ಟೋಕೆ", {"home"}),
    ("car ತೊಗೊಳ್ಳೋಕೆ", {"vehicle"}),
])
def test_loan_purpose_found(text, purposes):
    from kanglish_stt.slots import loan_purpose
    assert loan_purpose(text) == frozenset(purposes)


@pytest.mark.parametrize("text", ["business loan ಬೇಕು", "ಮನೆಯಲ್ಲಿ ಇದ್ದೀನಿ", "career ಬಗ್ಗೆ", "ಹೌದು sir"])
def test_loan_purpose_not_found(text):
    from kanglish_stt.slots import loan_purpose
    assert loan_purpose(text) is None  # loan type, "at home", a longer word, no answer


def test_loan_purpose_slot_hit():
    h = slot_hits("college fees ಗಾಗಿ loan ಬೇಕು", "college ಗಾಗಿ loan ಬೇಕು")
    assert h["loan_purpose"] == (True, True)
    assert slot_hits("ಮದುವೆ ಖರ್ಚಿಗೆ", "ಮನೆ ಖರ್ಚಿಗೆ")["loan_purpose"] == (True, False)


def test_place_either_script_and_alias():  # gate v2: Kannada-script places and alias spellings count
    from kanglish_stt.slots import places_in
    assert places_in("ನನ್ನ ಹೆಸರು ರವಿ ಉಡುಪಿ ಕರ್ನಾಟಕ") == places_in("Ravi, Udupi, Karnataka.") == {"Udupi"}
    assert places_in("Hampankatta Mangalore") == places_in("Hampankatta, Mangaluru") == {"Mangaluru"}
    assert places_in("ಮಲ್ಲೇಶ್ವರಂ ಬೆಂಗಳೂರು") == {"Malleshwaram", "Bengaluru"}
    assert places_in("my house is near the user office") == frozenset()


def test_kathbath_speaker_is_middle_part():
    from kanglish_stt.benchmarks import kathbath_speaker
    assert kathbath_speaker("844424930298529-22-f") == "22"
    assert kathbath_speaker("odd") is None


@pytest.mark.parametrize("text, value", [
    ("nine lakhಲ್ಲ eleven lakh ಬೇಕು", 1_100_000), ("9 lakh ಅಲ್ಲ, 1100000 ಮಾಡಿ", 1_100_000),   # "not 9 lakh, 11 lakh"
    ("forty lakhಲ್ಲಾ forty six lakh", 4_600_000), ("6 lakh ಬೇಕು", 600_000),
    ("ಒಂಬತ್ತು ಲಕ್ಷ ಅಲ್ಲ ಹದಿನಂಟು ಲಕ್ಷ ಸಾಕು sir", 1_800_000),  # spoken 18, after a negated 12
    ("seven lakha eight lakh", 800_000),  # "lakha" here is "lakh-ಅಲ್ಲ" heard short: not read as a lakh
])
def test_amount_kannada_negation_drops_the_corrected_amount(text, value):
    assert amount(text) == value


# ---- mid-word script mixing (2026-11-13 live session: "okay home loನಾ" lost the loan type) ----
@pytest.mark.parametrize("text,want", [
    ("okay home loನಾ", "home"),            # owner's live session, 2026-11-13
    ("ನಂಗೆ ಹೋಮ್ ಲೋನ್ ಬೇಕು", "home"),       # all Kannada script
    ("personal ಲೋನ್ ಬೇಕು", "personal"),
    ("ಪರ್ಸನಲ್ loan", "personal"),
])
def test_loan_type_with_script_mixing(text, want):
    from kanglish_stt.slots import loan_type
    assert loan_type(text) == want


@pytest.mark.parametrize("text,slot,value", [
    ("ಐದು ಲಕ್ಷ loan ಬೇಕು", "loan_purpose", None),   # ಬೇಕು (want) is Kannada, never "bike"
    ("ಐದು ಲಕ್ಷ loan ಬೇಕು", "want", "want"),
    ("ಐದು ಲಕ್ಷ loan ಬೇಕು", "amount", 500000.0),      # number words untouched
    ("ನನಗೆ ಹೋಮ ಮಾಡಬೇಕು", "loan_type", None),        # a Kannada word that sounds like "home"
])
def test_script_mixing_leaves_kannada_alone(text, slot, value):
    from kanglish_stt.slots import SLOTS
    assert SLOTS[slot](text) == value


@pytest.mark.parametrize("text", ["salary fifty thousand sixty thousand", "ಐವತ್ತು ಸಾವಿರ ಅರವತ್ತು ಸಾವಿರ ಸಂಬಳ",
                                  "loan two lakh three lakh beku"])
def test_amount_two_amounts_back_to_back_is_ambiguous(text):
    """2026-11-19: never summed (was 110000) and never picked: None, flagged ambiguous."""
    from kanglish_stt.slots import amount_info
    assert amount(text) is None
    assert amount_info(text) == {"value": None, "ambiguous": True, "unclear": False}


@pytest.mark.parametrize("text, value", [
    ("ಐವತ್ತು ಸಾವಿರ ಅಲ್ಲ ಅರವತ್ತು ಸಾವಿರ", 60000), ("five lakh fifty thousand", 550000),
    ("ಏಳು ನೂರು ಐವತ್ತು ಸಾವಿರ", 750000), ("loan five lakh, my salary fifty thousand", 500000),
])
def test_amount_not_ambiguous(text, value):
    from kanglish_stt.slots import amount_info
    assert amount(text) == value and amount_info(text)["ambiguous"] is False


def test_review_flag_for_ambiguous_amount():
    from kanglish_stt.realcalls import RealCallsConfig, flag_turns
    turns = flag_turns([{"side": "customer", "text": "salary fifty thousand sixty thousand", "confidence": 0.9}],
                       RealCallsConfig())
    assert "ambiguous_amount" in turns[0]["flags"]


@pytest.mark.parametrize("text, value", [
    ("forty five lakhs loan beku, amele five lakhs ಲಕ್ಷ", 4500000),   # bench run 44: a unit written twice is no second amount
    ("five lakhs ಲಕ್ಷ", 600000),                        # (unchanged reading of a bare repeated unit)
])
def test_repeated_unit_word_is_not_ambiguous(text, value):
    from kanglish_stt.slots import amount_info
    assert amount_info(text)["ambiguous"] is False and amount(text) == value
