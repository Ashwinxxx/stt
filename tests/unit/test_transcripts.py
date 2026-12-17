from kanglish_stt.transcripts import parse_extracted, repair_kannada, to_style

VOCAB = {"details", "sir", "name", "full", "location", "loan", "hello", "home", "call", "business", "amount", "support"}


def test_repair_visual_order():
    assert [repair_kannada(w) for w in ["ನಮಸಾ್ಕರ", "ಮಾಡಿ್ತದೀವಿ", "ಬೇಕಿತು್ತ", "ಕೊಳೊ್ಳೕಕೆ", "ಮಾಡುತೆ್ತೕವೆ"]] == \
        ["ನಮಸ್ಕಾರ", "ಮಾಡ್ತಿದೀವಿ", "ಬೇಕಿತ್ತು", "ಕೊಳ್ಳೋಕೆ", "ಮಾಡುತ್ತೇವೆ"]


def test_parse_markers_and_missing_turn_header():
    text = "\n".join(["====", "Conversation", "7", "Turn", "1", "Agent", ":", "ನಮಸಾ್ಕರ", "sir.",
                      "Customer", ":", "Hello", "sir.", "Agent", ":", "Details", "ತಿಳಿಸಿ."])
    rows = parse_extracted(text, "doc")
    assert [(r["conversation"], r["turn"], r["side"], r["text"]) for r in rows] == [
        (7, 1, "A", "ನಮಸ್ಕಾರ sir."), (7, 1, "C", "Hello sir."), (7, 2, "A", "Details ತಿಳಿಸಿ.")]


def test_to_style_joins_suffix_and_lowercases_english():
    text, issues = to_style("Details Telegram ಗೆ ಕಳುಸುತ್ತೇವೆ. Home loan ಗೆ support", VOCAB)
    assert text == "details Telegramಗೆ ಕಳುಸುತ್ತೇವೆ. home loanಗೆ support" and issues == []


def test_to_style_keeps_names_and_acronyms_flags_digits():
    text, issues = to_style("ನನ್ ಹೆಸರು Gagan, Bangalore. EMI 45 lakh", VOCAB)
    assert "Gagan" in text and "Bangalore" in text and "EMI" in text
    assert issues == ["digits"]
    assert "extraction_glitch" in to_style("Amount ಎಷ್ಟು? Customer:ಬೇಕು +++sir", VOCAB)[1]
