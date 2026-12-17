"""scripts/bench/gateway_acceptance.py per_clip: one numbers-only row per clip, so a clip without a turn can be traced
afterwards (2026-11-29: one of 10 clips had no turn and the in-memory timelines were gone)."""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("gateway_acceptance", ROOT / "scripts/bench/gateway_acceptance.py")
ga = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ga)

WORDS = "ನನಗೆ home loan ಬೇಕು"


def turn(u, cand=None, final=None, cancelled=0, **kw):
    t = {k: None for k in ga.TURN_TIMES + ga.TURN_FIELDS}
    t.update(utterance=u, part=0, cancelled=cancelled, early_commit=False, candidate_at=cand, final_at=final,
             reply=WORDS, clip="PLACEHOLDER-kn-1 ಹ್ಞೂ", clip_text="ಹ್ಞೂ", ack_reason="office", **kw)
    return t


def data():
    clips = [{"id": "q4_spk04_c0001_t1_A", "call": "SYNTH-acc-1", "call_no": 1, "start": 100.0, "stop": 102.0, "seconds": 2.1,
              "sender_lag_ms": 7500.0},
             {"id": "q4_spk04_c0001_t2_A", "call": "SYNTH-acc-1", "call_no": 1, "start": 110.0, "stop": 112.0, "seconds": 2.2},
             {"id": "q4_spk04_c0001_t3_A", "call": "SYNTH-acc-1", "call_no": 1, "start": 120.0, "stop": 122.0, "seconds": 2.3}]
    turns = [turn(1, cand=102.08, final=102.45, speech_start_at=100.3),
             turn(2, cand=112.10, final=112.50, cancelled=2),
             turn(3, speech_start_at=121.0)]          # clip 3: speech heard, but no candidate and no final
    return {"clips": clips, "timelines": [("sir", {"call_id": "SYNTH-acc-1", "turns": turns})]}


def test_matched_clip_has_turn_times_and_cancels():
    rows = ga.per_clip(data())
    assert [r["turns_matched"] for r in rows] == [1, 1, 0]
    r1, r2 = rows[0], rows[1]
    assert r1["id"] == "q4_spk04_c0001_t1_A" and r1["call_no"] == 1
    assert r1["turn"]["candidate_ms"] == 80.0 and r1["turn"]["final_ms"] == 450.0
    assert r1["turn"]["speech_start_ms"] == -1700.0 and r1["turn"]["has_reply"] is True
    assert r2["candidate_cancels"] == 2 and r2["turn"]["utterance"] == 2
    assert "nearby_turns" not in r1


def test_unmatched_clip_lists_nearby_turns():
    r3 = ga.per_clip(data())[2]
    assert r3["turn"] is None
    assert [t["utterance"] for t in r3["nearby_turns"]] == [3]
    assert r3["nearby_turns"][0]["speech_start_ms"] == -1000.0
    assert r3["nearby_turns"][0]["candidate_ms"] is None


def test_no_words_in_rows():
    out = json.dumps(ga.per_clip(data()), ensure_ascii=False)
    for w in WORDS.split() + ["ಹ್ಞೂ", "PLACEHOLDER", "office"]:
        assert w not in out
    keys = {k for r in ga.per_clip(data()) for t in [r["turn"]] + r.get("nearby_turns", []) if t for k in t}
    assert not keys & {"reply", "clip", "clip_text", "ack_reason"}


def test_report_carries_per_clip():
    d = data()
    d.update(vram=0, restarted=0, health={}, calls=1)
    for c in d["clips"]:
        c["audio_at"] = []
    for _, tl in d["timelines"]:
        tl.update(acks={}, early={}, speculative={}, spoken={}, aborts=0, refusal_timeouts=0, barge_ins=[],
                  actions=[], brain_ms={})
        for t in tl["turns"]:
            t.update(ack_check_ms=None, turn_wait_ms=None, clip_stopped_at=None)
    rep = ga.report(d)
    assert rep["clips_with_a_turn"] == 2 and len(rep["per_clip"]) == 3
    assert rep["clips_with_a_harness_stall"] == 1 and rep["per_clip"][0]["sender_lag_ms"] == 7500.0


def test_clips_are_loaded_before_the_first_call():
    """2026-12-01: loading the first clip (first soundfile / scipy / Silero import) inside a running call stopped this
    script's 20 ms sender for 7.5 s. Static check: run() loads every clip before it opens a call, and nvidia-smi runs
    off the event loop."""
    import inspect
    src = inspect.getsource(ga.run)
    assert src.index("load_clip(") < src.index("await fresh()") and src.index("vad_speech_end_s(") < src.index("await fresh()")
    assert "vram()" not in src.replace("to_thread(vram)", "")
