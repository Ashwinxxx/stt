from kanglish_stt.scoring import aggregate, normalise, score_pair


def test_normalise_numbers_case_punct():
    assert normalise("Amount ನಲವತ್ತೈದು ಲಕ್ಷ ಬೇಕು, Sir?") == normalise("amount 45 lakh ಬೇಕು sir") == "amount 4500000 ಬೇಕು sir"


def test_perfect_hypothesis():
    s = score_pair("ಸರಿ sir, 45 lakh EMI note ಮಾಡಿದ್ದೇವೆ.", "ಸರಿ sir ನಲವತ್ತೈದು ಲಕ್ಷ EMI note ಮಾಡಿದ್ದೇವೆ")
    a = aggregate([s])
    assert a["cer"] == 0 and a["number_accuracy"] == 1.0 and a["loan_term_accuracy"] == 1.0
    assert a["english_word_accuracy_strict"] == 1.0


def test_english_in_kannada_script_counts_only_for_any_script():
    a = aggregate([score_pair("gold loan ಬೇಕು sir", "ಗೋಲ್ಡ್ ಲೋನ್ ಬೇಕು ಸರ್")])
    assert a["english_word_accuracy_strict"] == 0.0
    assert a["english_word_accuracy_any_script"] == round(2 / 3, 4)  # loan, sir converted; "gold" not in the loanword list
    assert a["cer_romanised"] < a["cer"]


def test_lakh_is_a_term_and_names_are_not_english():
    a = aggregate([score_pair("ನನ್ ಹೆಸರು Ravi, Shivamogga. 45 lakh ಬೇಕು sir", "ನನ್ನ ಹೆಸರು ರವಿ forty five lakh ಬೇಕು sir")])
    assert a["terms_in_refs"] == 1 and a["loan_term_accuracy"] == 1.0
    assert a["english_words_in_refs"] == 1   # sir; names and the number expression "45 lakh" excluded


def test_names_count_in_either_script_but_wrong_names_still_err():
    ref = "ನನ್ ಹೆಸರು Gagan Acharya, Mangaluru."
    right = aggregate([score_pair(ref, "ನನ್ ಹೆಸರು ಗಗನ್ ಆಚಾರ್ಯ ಮಂಗಳೂರು")])
    assert right["names_in_refs"] == 3 and right["name_accuracy_either_script"] == 1.0
    assert right["cer_names_either_script"] == 0.0 and right["cer"] > 0.5
    wrong = aggregate([score_pair(ref, "ನನ್ ಹೆಸರು ಸುಧೀರ್ ಆಚಾರ್ಯ ಮಂಗಳೂರು")])
    assert wrong["name_accuracy_either_script"] == round(2 / 3, 4) and wrong["cer_names_either_script"] > 0
    assert wrong["cer_without_names"] == 0.0


def test_brands_and_acronyms_are_not_names():
    a = aggregate([score_pair("WhatsAppಗೆ ಕಳಿಸಿ, EMI ಎಷ್ಟು", "WhatsAppಗೆ ಕಳಿಸಿ EMI ಎಷ್ಟು")])
    assert a["names_in_refs"] == 0


def test_want_polarity():
    from kanglish_stt.scoring import want_polarity
    assert want_polarity("gold loan ಬೇಕು sir") == "want" and want_polarity("ಲೋನ್ ಬೇಕಿತ್ತು.") == "want"
    assert want_polarity("ಇಲ್ಲ ಸರ್ ಬೇಡಿ") == "dont" and want_polarity("ಈಗ ಬೇಕಿಲ್ಲ") == "dont"
    assert want_polarity("ಬೇಡ್ರಿ, ಥ್ಯಾಂಕ್ಸ್") == "dont"
    assert want_polarity("ಬೇಡಿಕೆ ಜಾಸ್ತಿ ಇದೆ") is None and want_polarity("EMI ಎಷ್ಟು") is None


def test_want_dont_flip_and_miss_counted_separately():
    a = aggregate([score_pair("gold loan ಬೇಕು sir", "gold loan ಬೇಡಿ sir"),      # flip: the dangerous one
                   score_pair("ಲೋನ್ ಬೇಡ", "ಲೋನ್ ಬೇಡ"),                        # right
                   score_pair("ಲೋನ್ ಬೇಕು", "loan beady"),                      # lost (e.g. back-transliterated)
                   score_pair("EMI ಎಷ್ಟು", "EMI ಎಷ್ಟು ಬೇಕು")])                  # no polarity in the reference: not counted
    assert a["want_dont_in_refs"] == 3 and a["want_dont_accuracy"] == round(1 / 3, 4)
    assert a["want_dont_flips"] == 1 and a["want_dont_missed"] == 1


def test_wrong_number_and_missing_term():
    a = aggregate([score_pair("CIBIL 780 ಇದೆ", "ಸಿಬಿಲ್ ಏಳುನೂರ ಐವತ್ತು ಇದೆ")])
    assert a["number_accuracy"] == 0.0 and a["loan_term_accuracy"] == 1.0   # CIBIL found via Kannada variant


def test_kannada_kept_and_latinised():
    from kanglish_stt.scoring import aggregate, kannada_kept, score_pair
    n, kept, latin = kannada_kept("ನಾನು ಒಂದು loan ಬೇಕು", "nan ಒಂದು loan ಬೇಕು")
    assert (n, kept) == (3, 2) and latin == [("ನಾನು", "nan")]
    a = aggregate([score_pair("ನಾನು ಒಂದು loan ಬೇಕು", "nan ಒಂದು loan ಬೇಕು")])
    assert a["kannada_kept"] == round(2 / 3, 4) and a["kannada_latinised"] == round(1 / 3, 4)
    assert kannada_kept("home loan", "home loan") == (0, 0, [])
