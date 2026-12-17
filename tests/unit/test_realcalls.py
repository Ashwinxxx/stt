"""Real-call test plumbing (kanglish_stt.realcalls): consent, storage, flags, hold-out, deletion, leakage guard."""
import json
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from kanglish_stt.realcalls import (CallRecorder, RealCallsConfig, delete_call, flag_turns, load_holdout,
                                    purge_expired, split_for, customer_key)


@pytest.fixture
def cfg(tmp_path):
    return RealCallsConfig(enabled=True, root=str(tmp_path / "rc"), retention_days=30, holdout_share=0.2,
                           require_bitlocker=False)


def final(i, text, start, conf=0.95, low=None):
    return {"type": "final", "utterance": i, "start": start, "end": start + 1.0, "text": text, "raw": text,
            "confidence": conf, "low_confidence_words": low or [], "forced_cut": False, "model_ms": 50}


def record(cfg, call_id, texts, consent="yes", customer_ref="cust-1", side="customer"):
    r = CallRecorder(cfg, call_id, side, 8000, consent, "yes", customer_ref, "sv1_D test")
    r.add_audio(np.zeros(8000 * (len(texts) + 1), np.float32))
    for i, t in enumerate(texts):
        r.add_event(final(i, t, float(i)))
    return r.close()


def test_no_consent_stores_nothing(cfg):
    for consent in ("no", "", None, "maybe"):
        with pytest.raises(PermissionError):
            CallRecorder(cfg, "c1", "customer", 8000, consent)
    assert not cfg.dir.exists() or not any(cfg.dir.glob("c1*"))


def test_storage_layout_and_fields(cfg):
    d = record(cfg, "c1", ["ನಂಗೆ ಐದು ಲಕ್ಷ loan ಬೇಕು"])
    meta = json.loads((d / "call.json").read_text(encoding="utf-8"))
    assert meta["consent"] == "yes" and meta["ai_disclosed"] == "yes" and meta["split"] in ("holdout", "pool")
    assert "cust-1" not in json.dumps(meta)  # only a salted hash of the customer reference
    t = json.loads((d / "turns.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert t["slots"]["amount"] == 500000 and t["slots"]["want"] == "want" and t["confidence"] == 0.95
    assert t["review_status"] == "pending" and (d / "audio_customer.wav").exists()


def test_flags(cfg):
    turns = [{"side": "customer", "text": "ಐದು ಕೋಟಿ loan ಬೇಕು", "confidence": 0.9, "slots": {"amount": 5e7}},
             {"side": "customer", "text": "ಇಲ್ಲ ಐದು ಲಕ್ಷ", "confidence": 0.9, "slots": {"amount": 5e5}},
             {"side": "customer", "text": "ಇಲ್ಲ ಐದು ಲಕ್ಷ", "confidence": 0.4, "slots": {"amount": 5e5}},
             {"side": "customer", "text": "", "confidence": None, "slots": {}},
             {"side": "agent", "text": "ok sir", "confidence": 0.95, "slots": {}}]
    f = [set(t["flags"]) for t in flag_turns(turns, cfg)]
    assert f[0] == set()
    assert {"slot_conflict", "corrected", "negation_near_amount"} <= f[1]
    assert {"repeated", "low_confidence"} <= f[2]
    assert "empty_text" in f[3]
    assert f[4] == set()


def test_negation_near_amount_example(cfg):
    t = flag_turns([{"side": "customer", "text": "ಐದು ಕೋಟಿ ಬೇಕಾಗಿಲ್ಲ", "confidence": 0.9, "slots": {}}], cfg)[0]
    assert "negation_near_amount" in t["flags"]


def test_holdout_deterministic_share(cfg):
    keys = [customer_key(cfg, f"customer-{i}", "x") for i in range(2000)]
    share = sum(split_for(cfg, k) == "holdout" for k in keys) / len(keys)
    assert 0.17 < share < 0.23
    assert customer_key(cfg, "customer-7", "a") == customer_key(cfg, "customer-7", "b")  # same customer, any call


def test_holdout_listed_and_deleted(cfg):
    cfg.holdout_share = 1.0
    record(cfg, "h1", ["hello"])
    assert "h1" in load_holdout(cfg)["calls"]
    assert delete_call("h1", cfg) and not (cfg.dir / "h1").exists() and "h1" not in load_holdout(cfg)["calls"]
    assert "h1" in (cfg.dir / "deletions.log").read_text(encoding="utf-8")


def test_delete_also_removes_exported_turns(cfg, monkeypatch, tmp_path):
    import kanglish_stt.realcalls as rc
    monkeypatch.setattr(rc, "ROOT", tmp_path)
    record(cfg, "e1", ["hello"])
    (tmp_path / "data/work/audio/real_calls").mkdir(parents=True)
    (tmp_path / "data/work/audio/real_calls/e1_customer_0.wav").write_bytes(b"x")
    (tmp_path / "data/work/manifests/real_calls").mkdir(parents=True)
    m = tmp_path / "data/work/manifests/real_calls/train_tel.jsonl"
    m.write_text(json.dumps({"real_call_id": "e1"}) + "\n" + json.dumps({"real_call_id": "e2"}) + "\n", encoding="utf-8")
    assert delete_call("e1", cfg)
    assert not list((tmp_path / "data/work/audio/real_calls").glob("e1_*"))
    assert [json.loads(l)["real_call_id"] for l in m.read_text(encoding="utf-8").splitlines()] == ["e2"]


def test_purge_by_retention(cfg):
    d = record(cfg, "old1", ["hello"])
    meta = json.loads((d / "call.json").read_text(encoding="utf-8"))
    meta["retention_until"] = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(timespec="seconds")
    (d / "call.json").write_text(json.dumps(meta), encoding="utf-8")
    record(cfg, "new1", ["hello"], customer_ref="cust-2")
    assert purge_expired(cfg) == ["old1"] and (cfg.dir / "new1").exists()


def test_bad_call_id_rejected(cfg):
    with pytest.raises(ValueError):
        CallRecorder(cfg, "../x", "customer", 8000, "yes")


def test_guard_refuses_holdout_calls(cfg, monkeypatch, tmp_path):
    import kanglish_stt.realcalls as rc
    from kanglish_stt.split_guard import LOCKS, LeakageError, check_no_leakage
    if not LOCKS.exists():
        pytest.skip("needs the project's locked test sets")
    cfg.holdout_share = 1.0
    record(cfg, "h2", ["hello"])
    monkeypatch.setattr(rc.RealCallsConfig, "load", classmethod(lambda c, path=None: cfg))
    m = tmp_path / "train.jsonl"
    m.write_text(json.dumps({"id": "rc_h2_customer_0", "real_call_id": "h2", "conversation": "h2",
                             "speaker": "x", "audio_filepath": "a.wav", "duration": 1.0, "text": "hello",
                             "source_file": "real_calls/h2/audio_customer.wav", "audio_sha256": "0" * 64}),
                 encoding="utf-8")
    with pytest.raises(LeakageError, match="real_calls"):
        check_no_leakage([m])


def _stream(client, query):
    from test_service import signal
    x = signal([(0.5, "silence"), (1.5, "speech"), (0.8, "silence")])
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()
    with client.websocket_connect(f"/v1/stream?sample_rate=8000&{query}") as ws:
        ready = ws.receive_json()
        if ready["type"] == "recording":
            ready = ws.receive_json()
        for i in range(0, len(pcm), 320):
            ws.send_bytes(pcm[i:i + 320])
        ws.send_text("end")
        while ws.receive_json()["type"] != "end":
            pass
    return ready


def test_service_records_only_with_consent(cfg):
    from fastapi.testclient import TestClient

    from kanglish_stt.service.app import create_app
    from kanglish_stt.service.pipeline import ServiceConfig
    from kanglish_stt.service.recognizers import FakeRecognizer
    app = create_app(ServiceConfig(model="fake", postprocess=False, warmup_seconds=[0.5]), recognizer=FakeRecognizer(),
                     real_calls=cfg)
    c = TestClient(app)
    assert _stream(c, "call_id=ok1&side=customer&consent=yes&ai_disclosed=yes&customer_ref=cust-9")["recording"]
    d = cfg.dir / "ok1"
    assert (d / "audio_customer.wav").exists() and (d / "turns.jsonl").read_text(encoding="utf-8").strip()
    assert not _stream(c, "call_id=no1&side=customer&consent=no")["recording"]
    assert not (cfg.dir / "no1").exists()
    assert not _stream(c, "")["recording"]  # no call id: plain STT, nothing stored


def test_refuses_unencrypted_drive(cfg, monkeypatch):
    import kanglish_stt.realcalls as rc
    cfg.require_bitlocker = True
    monkeypatch.setattr(rc, "bitlocker_on", lambda p: False)
    with pytest.raises(PermissionError, match="BitLocker"):
        CallRecorder(cfg, "b1", "customer", 8000, "yes")
    assert not (cfg.dir / "b1").exists()
