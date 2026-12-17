"""End-to-end real-call storage with SYNTHETIC data only (generated tones, made-up text; no real audio, no real
customer). Runs the whole life cycle against both stores: PostgreSQL (the test database, migrated fresh) and files.

    .venv\\Scripts\\python.exe -m pytest tests/integration -q

store a call (both sides, turns, slots, flags) -> read it back -> review a flagged turn -> export -> delete by call
id -> purge expired -> verify that database rows and files are gone. Skipped when the database is not reachable.
"""
import json
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from kanglish_stt import realcalls as rc

TABLES = ("calls", "call_audio", "turns", "slots", "flags", "reviews")


def _db_or_skip():
    try:
        from kanglish_stt import db
        conn = db.connect(test=True, autocommit=True)
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"test database not reachable: {type(e).__name__}")
    return conn


@pytest.fixture(scope="module")
def testdb():
    """The test database, emptied and migrated from scratch."""
    from kanglish_stt import db
    conn = _db_or_skip()
    conn.execute("DROP SCHEMA public CASCADE")
    conn.execute("CREATE SCHEMA public")
    db.migrate(conn)
    yield conn
    conn.close()


def counts(conn) -> dict:
    return {t: conn.execute(f"SELECT count(*) AS n FROM {t}").fetchone()["n"] for t in TABLES}


def synth_call(cfg, call_id, customer_ref="SYNTH-customer-1", days_old=0):
    """A generated two-sided call: tones instead of speech, made-up Kanglish text."""
    sr = 8000
    tone = lambda s, f: (0.1 * np.sin(2 * np.pi * f * np.arange(int(s * sr)) / sr)).astype(np.float32)  # noqa: E731
    agent = [(0, 0.0, "ನಮಸ್ಕಾರ sir, loan ಬಗ್ಗೆ ಮಾತಾಡ್ತಿದೀನಿ", 0.97),
             (1, 6.0, "ok sir, amount confirm ಮಾಡ್ತೀನಿ", 0.95)]
    customer = [(0, 2.0, "ನಂಗೆ ಐದು ಕೋಟಿ loan ಬೇಕು", 0.93),
                (1, 4.0, "ಇಲ್ಲ ಏಳು ಲಕ್ಷ ಸಾಕು", 0.52),
                (2, 8.0, "", None)]
    for side, turns, f in (("agent", agent, 300.0), ("customer", customer, 500.0)):
        r = rc.CallRecorder(cfg, call_id, side, sr, "yes", "yes", customer_ref, "sv1_D 4813b92da686-fp32",
                            synthetic=True)
        r.add_audio(tone(10.0, f))
        for i, start, text, conf in turns:
            r.add_event({"type": "final", "utterance": i, "start": start, "end": start + 1.5, "text": text, "raw": text,
                         "confidence": conf, "low_confidence_words": [] if (conf or 0) >= 0.6 else ["x"],
                         "forced_cut": False, "model_ms": 48.0})
        r.close()
    if days_old:
        past = (datetime.now(timezone.utc) - timedelta(days=days_old)).isoformat(timespec="seconds")
        s = rc.store(cfg)
        meta, turns = s.load(call_id)
        if cfg.storage == "postgres":
            with s._conn() as c:
                c.execute("UPDATE calls SET retention_until = %s WHERE id = %s", (past, call_id))
        else:
            meta["retention_until"] = past
            s.save(meta, turns, "agent")


@pytest.fixture(params=["postgres", "files"])
def cfg(request, tmp_path):
    if request.param == "postgres":
        request.getfixturevalue("testdb")
    return rc.RealCallsConfig(enabled=True, root=str(tmp_path / "rc"), storage=request.param, db_test=True,
                              retention_days=90, holdout_share=0.0, require_bitlocker=True)


def test_full_life_cycle(cfg, tmp_path):
    work = {"audio_dir": tmp_path / "work_audio", "manifest_dir": tmp_path / "work_manifests"}
    synth_call(cfg, "SYNTH-0001")
    s = rc.store(cfg)

    # read back
    meta, turns = s.load("SYNTH-0001")
    assert meta["synthetic"] and meta["consent"] == "yes" and meta["split"] == "pool"
    assert set(meta["audio"]) == {"agent", "customer"}
    assert all((cfg.dir / a["path"]).exists() for a in meta["audio"].values())
    assert [(t["side"], t["turn"]) for t in turns] == [("agent", 0), ("customer", 0), ("customer", 1), ("agent", 1),
                                                       ("customer", 2)]
    by = {(t["side"], t["turn"]): t for t in turns}
    assert by[("customer", 0)]["slots"]["amount"] == 5e7 and by[("customer", 0)]["slots"]["want"] == "want"
    assert {"slot_conflict", "corrected", "negation_near_amount", "low_confidence"} <= set(by[("customer", 1)]["flags"])
    assert "empty_text" in by[("customer", 2)]["flags"] and by[("agent", 0)]["flags"] == []
    if cfg.storage == "postgres":
        n = counts(s._conn())
        assert n["calls"] == 1 and n["call_audio"] == 2 and n["turns"] == 5 and n["slots"] == 5 * 7 and n["flags"] >= 5

    # review a flagged turn (queue -> reviewer edit -> apply)
    q, nq = rc.review_queue(cfg, tmp_path / "queue.jsonl")
    assert nq == 2
    rows = [json.loads(l) for l in open(q, encoding="utf-8")]
    for r in rows:
        r["review_status"] = "approved"
        if r["turn"] == 1:
            r["reviewed_text"] = "ಇಲ್ಲ ಏಳು ಲಕ್ಷ ಸಾಕು sir"
    q.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    assert rc.apply_review(cfg, q, reviewer="synthetic-test") == 2
    _, turns = s.load("SYNTH-0001")
    t1 = [t for t in turns if (t["side"], t["turn"]) == ("customer", 1)][0]
    assert t1["review_status"] == "approved" and t1["reviewed_text"].endswith("sir") and t1["reviewer"] == "synthetic-test"

    # export: synthetic calls never go to training unless asked (tests only)
    assert rc.export(cfg, **work)["train_turns"] == 0
    ex = rc.export(cfg, include_synthetic=True, **work)
    assert ex["train_turns"] == 2
    man = [json.loads(l) for l in open(work["manifest_dir"] / "train_tel.jsonl", encoding="utf-8")]
    assert all(m["synthetic"] and m["real_call_id"] == "SYNTH-0001" for m in man)
    assert "ಇಲ್ಲ ಏಳು ಲಕ್ಷ ಸಾಕು sir" in [m["text"] for m in man]
    assert len(list(work["audio_dir"].glob("SYNTH-0001_*.wav"))) == 2

    # delete by call id: rows AND files together
    assert rc.delete_call("SYNTH-0001", cfg, **work)
    assert s.load("SYNTH-0001") == (None, [])
    assert not (cfg.dir / "SYNTH-0001").exists()
    assert not list(work["audio_dir"].glob("SYNTH-0001_*"))
    assert (work["manifest_dir"] / "train_tel.jsonl").read_text(encoding="utf-8") == ""
    if cfg.storage == "postgres":
        assert counts(s._conn()) == dict.fromkeys(TABLES, 0)  # every child row went with the call (cascade)

    # purge: only calls past retention_until
    synth_call(cfg, "SYNTH-0002", "SYNTH-customer-2", days_old=1)
    synth_call(cfg, "SYNTH-0003", "SYNTH-customer-3")
    assert rc.purge_expired(cfg, **work) == ["SYNTH-0002"]
    assert not (cfg.dir / "SYNTH-0002").exists() and (cfg.dir / "SYNTH-0003").exists()
    assert [m["call_id"] for m, _ in s.calls()] == ["SYNTH-0003"]
    rc.delete_call("SYNTH-0003", cfg, **work)
    if cfg.storage == "postgres":
        assert counts(s._conn()) == dict.fromkeys(TABLES, 0)
    assert "SYNTH-0001\tdeleted" in (cfg.dir / "deletions.log").read_text(encoding="utf-8")


def test_real_call_refused_without_bitlocker(cfg, monkeypatch):
    monkeypatch.setattr(rc, "bitlocker_on", lambda p: False)
    with pytest.raises(PermissionError, match="BitLocker"):
        rc.CallRecorder(cfg, "C0001", "customer", 8000, "yes")
    with pytest.raises(ValueError, match="SYNTH-"):  # synthetic mode is only for clearly marked test ids
        rc.CallRecorder(cfg, "C0001", "customer", 8000, "yes", synthetic=True)
    with pytest.raises(ValueError, match="reserved"):
        rc.CallRecorder(cfg, "SYNTH-x", "customer", 8000, "yes")
    assert not (cfg.dir / "C0001").exists()


def test_schema_constraints(testdb):
    """The database itself refuses unconsented and unmarked synthetic rows."""
    import psycopg
    with pytest.raises(psycopg.errors.CheckViolation):
        testdb.execute("INSERT INTO calls (id, started_at, consent, customer_hash, holdout, sample_rate, retention_until)"
                       " VALUES ('C1', now(), false, 'h', false, 8000, now())")
    with pytest.raises(psycopg.errors.CheckViolation):
        testdb.execute("INSERT INTO calls (id, started_at, consent, customer_hash, holdout, sample_rate, retention_until,"
                       " synthetic) VALUES ('C2', now(), true, 'h', false, 8000, now(), true)")


def test_migrations_are_idempotent(testdb):
    from kanglish_stt import db
    assert db.migrate(testdb) == []
    applied = [r["version"] for r in testdb.execute("SELECT version FROM schema_migrations ORDER BY version").fetchall()]
    assert applied == [v for v, _, _ in db.migrations()]  # every file in db/migrations once (0002_bench: 2026-11-16)
