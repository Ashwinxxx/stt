"""Per-turn language field (kanglish_stt.lang, on final_candidate / end_of_turn / final)."""
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests/unit"))

from kanglish_stt.lang import turn_language  # noqa: E402


def test_kannada_english_mixed():
    assert turn_language("ನಮಸ್ಕಾರ ಸರ್ ಹೇಗಿದ್ದೀರಾ")["lang"] == "kn"
    assert turn_language("what is the rate of interest")["lang"] == "en"
    t = turn_language("ನಂಗೆ two lakh loan ಬೇಕು")
    assert t["lang"] == "kn-en" and t["lang_confidence"] == 1.0
    assert t["lang_shares"]["kn"] > 0 and t["lang_shares"]["en"] > 0 and t["other_script"] is None


def test_english_stem_with_kannada_suffix_is_one_english_word():
    t = turn_language("loanಗೆ")             # STYLE_GUIDE: English stem + Kannada case suffix
    assert t["lang"] == "en" and 0 < t["lang_shares"]["kn"] < 0.5


def test_other_script_named_from_unicode():
    t = turn_language("नमस्ते आप कैसे हैं")
    assert t["lang"] == "other" and t["other_script"] == "Devanagari" and t["lang_confidence"] == 1.0
    assert turn_language("வணக்கம்")["other_script"] == "Tamil"
    t = turn_language("ನಮಸ್ಕಾರ ಸರ್ ও")         # a stray Bengali letter (seen in a live partial)
    assert t["lang"] == "kn" and t["other_script"] == "Bengali" and t["lang_confidence"] < 1.0


def test_no_letters():
    assert turn_language("")["lang"] == "other" and turn_language("")["lang_confidence"] == 0.0
    assert turn_language("2 5 0 0 0 0")["lang_confidence"] == 0.0


def test_events_carry_the_language():
    from test_turn_loss import SR, ToneWords, audio  # noqa: F401  (tone = word recogniser)
    from kanglish_stt.service.pipeline import LANG_KEYS, Postprocessor, ServiceConfig, StreamSession
    cfg = ServiceConfig(model="fake", postprocess=False, warmup_seconds=[0.5], turn_mode="candidate",
                        candidate_silence_ms=100, eot_fallback_ms=450, join_window=0.0)
    s = StreamSession(cfg, ToneWords(), Postprocessor(False, True), SR)
    x = audio([(0.3, None, 0), (0.6, 400, 0), (0.25, None, 0), (0.6, 700, 0), (1.0, None, 0)])   # ನಂಗೆ ... loan
    ev = []
    for i in range(0, len(x), 320):
        ev += s.feed(x[i:i + 320])
    ev += s.close()
    for t in ("final_candidate", "end_of_turn", "final"):
        es = [e for e in ev if e["type"] == t]
        assert es and all(set(LANG_KEYS) <= set(e) for e in es), t
    fin = next(e for e in ev if e["type"] == "final")
    eot = next(e for e in ev if e["type"] == "end_of_turn")
    assert fin["text"] == "ನಂಗೆ loan" and fin["lang"] == "kn-en" and eot["lang"] == fin["lang"]
