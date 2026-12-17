from collections import Counter

from kanglish_stt.spoken import align, apply_spoken, build_table

SCRIPT = "documents ತಿಳಿಸುತ್ತೇವೆ madam. PAN ಹಾಗೂ address proof ಕಳಿಸಿ?"
DRAFT = "documents ತಿಳಿಸ್ತೇವೆ madam PAN ಹಾಗು address proof ಕಳಿಸಿ"
FREQ = Counter({"ತಿಳಿಸ್ತೇವೆ": 50, "ಹಾಗು": 40, "ಬೇಕ": 10})


def test_align_pairs_words_in_order():
    pairs = align(SCRIPT.split(), DRAFT.split())
    assert (1, 1) in pairs and (3, 3) in pairs


def test_table_needs_repetition_and_real_words():
    assert build_table([(SCRIPT, DRAFT)] * 2, FREQ) == {}                      # seen only twice
    table = build_table([(SCRIPT, DRAFT)] * 3, FREQ)
    assert table["ತಿಳಿಸುತ್ತೇವೆ"] == "ತಿಳಿಸ್ತೇವೆ"


def test_rejected_pairs_never_learned():
    table = build_table([(SCRIPT, DRAFT)] * 3, FREQ, rejected={("ಹಾಗೂ", "ಹಾಗು")})
    assert "ಹಾಗೂ" not in table and table["ತಿಳಿಸುತ್ತೇವೆ"] == "ತಿಳಿಸ್ತೇವೆ"


def test_truncation_not_learned_when_not_dominant():
    ex = [("ಲೋನ್ ಬೇಕು sir", "loan ಬೇಕ")] * 3 + [("ಲೋನ್ ಬೇಕು sir", "loan ಬೇಕು sir")] * 10
    assert "ಬೇಕು" not in build_table(ex, FREQ)


def test_names_from_indicconformer_when_script_supports_it():
    from kanglish_stt.spoken import apply_names
    text, n, dis = apply_names("ನನ್ನ ಹೆಸರು Gagan Acharya, Mangaluru, Karnataka.",
                               "ನನ್ನ ಹೆಸರು ಗಗನ್ ಆಚಾರ್ಯ ಮಂಗಳೂರು ಕರ್ನಾಟಕ", "ನನ್ನ ಹೆಸ್ರು ಗಗನ್ ಆಚಾರ್ಯ ಮಂಗಳೂರ್ ಕನಾಕ")
    assert text == "ನನ್ನ ಹೆಸರು ಗಗನ್ ಆಚಾರ್ಯ, ಮಂಗಳೂರು, ಕರ್ನಾಟಕ." and n == 4 and dis == 2
    # IndicConformer heard a different name: the script doesn't support it, keep the script's
    assert apply_names("ನನ್ನ ಹೆಸರು Gagan.", "ನನ್ನ ಹೆಸರು ಅನಿಲ್")[1] == 0
    # English sentence: names stay in Latin (STYLE_GUIDE §6)
    assert apply_names("my name is Gagan from bank", "ಮೈ ನೇಮ್ ಈಸ್ ಗಗನ್ ಫ್ರಮ್ ಬ್ಯಾಂಕ್")[1] == 0


def test_apply_only_where_this_clip_says_it():
    table = {"ತಿಳಿಸುತ್ತೇವೆ": "ತಿಳಿಸ್ತೇವೆ"}
    text, swaps = apply_spoken(SCRIPT, DRAFT, table)
    assert text.startswith("documents ತಿಳಿಸ್ತೇವೆ madam.") and swaps == [("ತಿಳಿಸುತ್ತೇವೆ", "ತಿಳಿಸ್ತೇವೆ")]
    # this speaker said the formal form: keep it
    assert apply_spoken(SCRIPT, SCRIPT, table)[1] == []
