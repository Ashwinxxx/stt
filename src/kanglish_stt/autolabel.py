"""Label sources for training clips (maximum-automation plan, 2026-11-03; questionnaire mapping retired).

  matched_transcript  role-play script line matched to the clip (scripts/data/match_transcripts.py: own conversation/turn/side,
               score + margin), converted to style-guide form; label = the script text
  script+draft the same, plus changes taken from the SraVaani draft (scripts/data/recover_labels.py): digits written as the
               spoken number words of the same value, formal Kannada words swapped for learned spoken forms
  auto-agreed  both models' drafts pass clean-up and agree: romanised similarity >= AGREE_THRESHOLD
               (inter-model character error <= 10%); label = SraVaani's cleaned text
  human        a human transcript (none available)
Never a label: a single model's draft, a draft rejected by clean-up, two drafts that disagree, a test clip.
Caveat: script labels are close to, not exactly, what was said (formal script; speakers improvise a little).
AGREE_THRESHOLD was fixed before seeing any agreement numbers and is never tuned on a test set.
"""
from kanglish_stt.translit import similarity

AGREE_THRESHOLD = 0.90


def decide(side: str, primary: dict | None, secondary: dict | None, threshold: float = AGREE_THRESHOLD,
           matched: dict | None = None) -> dict:
    """primary/secondary: cleaned drafts {"status", "text"} from the two models (None if that model hasn't run).
    matched: script label {"usable", "text", "line_id", "label_source"} or None."""
    if matched and matched.get("usable"):
        return {"source": matched.get("label_source", "matched_transcript"), "text": matched["text"],
                "reason": f"line {matched['line_id']}"}
    if primary is None or secondary is None:
        return {"source": None, "text": "", "reason": "single_model"}
    if primary["status"] == "rejected" or secondary["status"] == "rejected":
        return {"source": None, "text": "", "reason": "rejected_by_cleanup"}
    sim = similarity(primary["text"], secondary["text"])
    if sim >= threshold:
        return {"source": "auto-agreed", "text": primary["text"], "reason": f"agree {sim:.2f}"}
    return {"source": None, "text": "", "reason": "models_disagree"}
