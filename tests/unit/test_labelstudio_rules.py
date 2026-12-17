import pytest

from kanglish_stt.labelstudio import (TEST_PROJECT, DraftNotAllowed, check_drafts_allowed, progress, task_data,
                                      reference_gate_problems)


def t(clip, side="C", dur=3600.0, labeled=False, cancelled=0, preds=0, start="scratch"):
    return {"data": {"clip_id": clip, "side": side, "duration": dur, "start": start},
            "is_labeled": labeled, "cancelled_annotations": cancelled, "total_predictions": preds}


def test_drafts_refused_for_test_project():
    with pytest.raises(DraftNotAllowed, match="from scratch"):
        check_drafts_allowed(TEST_PROJECT, ["c002_t1_C"], set())


def test_drafts_refused_for_locked_test_clip_in_any_project():
    with pytest.raises(DraftNotAllowed, match="locked test set"):
        check_drafts_allowed("train_v2", ["c002_t1_C", "c001_t1_A"], {"c001_t1_A"})


def test_drafts_allowed_for_train_and_dev():
    check_drafts_allowed("train_v2", ["c002_t1_C"], {"c001_t1_A"})
    check_drafts_allowed("dev_v2", ["c003_t1_C"], {"c001_t1_A"})


def test_new_tasks_start_from_scratch():
    e = {"id": "c005_t1_C", "conversation": "5", "turn": "1", "side": "C", "batch": "Q1", "duration": 2.5, "recorded_at": ""}
    d = task_data(e, "test")
    assert (d["start"], d["draft_model"]) == ("scratch", "")
    assert d["audio"] == "/data/local-files/?d=clean16k/c005_t1_C.wav"


def test_progress_counts_and_hours():
    tasks = [t("a", labeled=True), t("b", side="A", labeled=True, start="draft"), t("c", cancelled=1), t("d")]
    p = progress(tasks)
    assert (p["total"], p["done"], p["skipped"]) == (4, 2, 1)
    assert (p["hours_total"], p["hours_done"], p["hours_done_C"]) == (4.0, 2.0, 1.0)
    assert (p["done_from_scratch"], p["done_from_draft"]) == (1, 1)


def test_phase6_gate():
    assert reference_gate_problems([t("a", labeled=True), t("b", labeled=True)]) == []
    assert "1 of 2 test clips not transcribed" in reference_gate_problems([t("a", labeled=True), t("b")])[0]
    assert any("predictions" in p for p in reference_gate_problems([t("a", labeled=True, preds=1)]))
    assert any("scratch" in p for p in reference_gate_problems([t("a", labeled=True, start="draft")]))
