from kanglish_stt.autolabel import decide

OK = {"status": "pass", "text": "ಸುಮಾರು ಹದಿನೆಂಟು ಲಕ್ಷ ಬೇಕು sir"}


def test_single_model_is_never_a_label():
    assert decide("C", OK, None)["source"] is None
    assert decide("C", OK, None)["reason"] == "single_model"


def test_agreement_gives_auto_agreed_with_primary_text():
    other = {"status": "fixed", "text": "ಸುಮಾರು ಹದಿನೆಂಟು ಲಕ್ಷ ಬೇಕು ಸರ್"}
    d = decide("C", OK, other)
    assert d["source"] == "auto-agreed" and d["text"] == OK["text"]


def test_disagreement_and_rejection_give_no_label():
    assert decide("C", OK, {"status": "pass", "text": "EMI ಎಷ್ಟು ಕಟ್ಟೋಕಾಗುತ್ತೆ"})["reason"] == "models_disagree"
    assert decide("C", OK, {"status": "rejected", "text": ""})["reason"] == "rejected_by_cleanup"


def test_script_labels_keep_their_source_and_need_usable():
    m = {"usable": True, "text": "details ತಿಳಿಸ್ತೇವೆ sir", "line_id": 5, "label_source": "script+draft"}
    assert decide("A", OK, None, matched=m)["source"] == "script+draft"
    assert decide("A", OK, None, matched={**m, "label_source": "matched_transcript"})["source"] == "matched_transcript"
    assert decide("C", OK, None, matched={**m, "usable": False})["reason"] == "single_model"
