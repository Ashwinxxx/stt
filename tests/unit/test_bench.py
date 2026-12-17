"""Benchmark: metric maths, slot outcomes, variant determinism, dashboard local-only rules, append-only storage
(docs/BENCHMARK.md). Database tests use the test database (stt_test) and are skipped when it is not running."""
import json
from urllib.parse import quote

import numpy as np
import pytest

from kanglish_stt.bench import metrics as M
from kanglish_stt.bench import variants as V


def test_align_counts_sdi():
    ops = M.align("a b c d".split(), "a x c d e".split())
    c = M.counts(ops)
    assert (c["hits"], c["subs"], c["dels"], c["ins"], c["n"]) == (3, 1, 0, 1, 4)
    ops = M.align("a b c".split(), "a c".split())
    assert M.counts(ops)["dels"] == 1 and [o[0] for o in ops] == ["=", "D", "="]


def test_script_split_counts_by_reference_then_output():
    ops = M.align(["ನಮಸ್ಕಾರ", "loan", "ಬೇಕು"], ["ನಮಸ್ಕಾರ", "lone", "ಬೇಕು", "sir"])
    s = M.by_script(ops)
    assert s["kn_n"] == 2 and s["kn_hits"] == 2
    assert s["en_n"] == 1 and s["en_subs"] == 1 and s["en_ins"] == 1


def test_score_rates_match_formulas():
    out = M.score("ನನಗೆ two lakh loan ಬೇಕು", "ನನಗೆ two lakh ಬೇಕು ok")
    n, e = out["n_words"], out["subs"] + out["dels"] + out["ins"]
    assert n == out["hits"] + out["subs"] + out["dels"]
    from kanglish_stt.bench.dashboard import SUMS, rates
    sums = {k: out.get(k, 0) or 0 for k in SUMS}
    sums.update(halluc_n=0, nospeech_n=0, rtf=None)
    for s in M.BENCH_SLOTS:
        for o in ("correct", "wrong", "missed", "extra"):
            sums[f"{s}__{o}"] = int(out["slots"][s]["outcome"] == o)
    r = rates(sums)
    assert r["wer"] == pytest.approx(e / n, abs=1e-5)
    assert r["mer"] == pytest.approx(e / (out["hits"] + e), abs=1e-5)


def test_slot_outcomes():
    s = M.slot_outcomes("ಎರಡು lakh loan ಬೇಕು", "ಎರಡು lakh loan ಬೇಕು")
    assert s["amount"]["outcome"] == "correct" and s["want"]["outcome"] == "correct"
    s = M.slot_outcomes("ಎರಡು lakh loan ಬೇಕು", "loan ಬೇಡ")
    assert s["amount"]["outcome"] == "missed" and s["want"]["outcome"] == "wrong"
    s = M.slot_outcomes("namaskara sir", "five lakh")
    assert s["amount"]["outcome"] == "extra"
    assert M.slot_outcomes(None, "five lakh")["amount"]["outcome"] == "unscored"


def _speech(seconds=2.0, sr=8000):
    t = np.arange(int(seconds * sr)) / sr
    x = 0.3 * np.sin(2 * np.pi * 180 * t) * (0.5 + 0.5 * np.sin(2 * np.pi * 3 * t))
    x[: sr // 4] = 0
    return x.astype(np.float32)


def test_variants_are_deterministic_and_documented():
    x = _speech()
    for spec in ({"kind": "loss", "pct": 5, "frame_ms": 20, "seed": 3},
                 {"kind": "jitter", "mean_ms": 40, "sd_ms": 30, "buffer_ms": 60, "frame_ms": 20, "seed": 4},
                 {"kind": "gap", "at_frac": 0.5, "ms": 600}, {"kind": "gain", "db": 12}):
        a, ea = V.make(x, dict(spec))
        b, eb = V.make(x, dict(spec))
        assert np.array_equal(a, b) and ea == eb and len(a) == len(x)
    y, ev = V.make(x, {"kind": "gap", "at_frac": 0.5, "ms": 600})
    assert ev[0]["kind"] == "gap" and np.abs(y[int(ev[0]["at_s"] * 8000):][:4000]).max() == 0
    y, _ = V.make(x, {"kind": "gain", "db": 12})
    assert np.abs(y).max() <= 1.0


def test_mix_snr_hits_target():
    rng = np.random.default_rng(0)
    x = _speech(3.0)
    nz = rng.standard_normal(len(x)).astype(np.float32)
    y = V.mix_snr(x, nz, 5)
    fr = x[: len(x) // 160 * 160].reshape(-1, 160)
    e = np.mean(fr ** 2, axis=1)
    px = np.mean(e[e > e.max() * 1e-3])
    pn = np.mean((y - x) ** 2)
    assert 10 * np.log10(px / pn) == pytest.approx(5, abs=0.2)


def test_g711_roundtrip_keeps_length():
    x = _speech()
    for c in ("g711_ulaw", "g711_alaw"):
        y = V.codec_roundtrip(x, c)
        assert len(y) == len(x) and np.corrcoef(x, y)[0, 1] > 0.99


def test_dashboard_local_only_and_csp():
    from fastapi.testclient import TestClient

    from kanglish_stt.bench.dashboard import create_dashboard
    c = TestClient(create_dashboard(test_db=True))
    assert c.get("/", headers={"host": "evil.example"}).status_code == 403
    r = c.get("/")
    assert r.status_code == 200 and "default-src 'none'" in r.headers["content-security-policy"]
    assert c.get("/static/app.js").status_code == 200


# ---------------------------------------------------------------- database (stt_test)
def _testdb():
    from kanglish_stt import db
    try:
        conn = db.connect(test=True)
    except Exception:  # noqa: BLE001
        pytest.skip("test database not running")
    db.migrate(conn)
    return conn


def test_bench_tables_are_append_only():
    conn = _testdb()
    from kanglish_stt.bench.store import Store
    st = Store(test=True)
    rid = st.start_run("single", "fake", label="pytest append-only")
    resp = st.add_response(rid, {"clip_id": "x", "test_set": "upload", "condition": "upload", "family": "upload"})
    for sql in (f"DELETE FROM bench_runs WHERE id = {rid}", f"UPDATE bench_runs SET model = 'y' WHERE id = {rid}",
                f"DELETE FROM bench_responses WHERE id = {resp}", f"UPDATE bench_responses SET reference = 'r' WHERE id = {resp}",
                "TRUNCATE bench_responses CASCADE"):
        with pytest.raises(Exception):
            with conn.transaction():
                conn.execute(sql)
    st.close_run(rid, "done")
    with pytest.raises(Exception):
        with conn.transaction():
            conn.execute(f"UPDATE bench_runs SET status = 'running' WHERE id = {rid}")
    st.close()
    conn.close()


def test_live_turn_saved_with_audio(tmp_path):
    conn = _testdb()
    from fastapi.testclient import TestClient

    from kanglish_stt.bench.dashboard import create_dashboard
    c = TestClient(create_dashboard(test_db=True))
    pcm = (np.clip(_speech(1.0, 16000), -1, 1) * 32767).astype("<i2").tobytes()
    ev = {"type": "final", "utterance": 0, "start": 0.0, "end": 1.0, "text": "ಎರಡು lakh loan ಬೇಕು", "raw": "ಎರಡು lakh loan ಬೇಕು",
          "confidence": 0.9, "model_ms": 50, "post_ms": 1, "slots_ms": 1, "stt_latency_ms": 100, "eot_latency_ms": 450,
          "model": "fake 0"}
    r = c.post("/api/live", content=pcm, headers={"X-Event": quote(json.dumps(ev)), "X-Sample-Rate": "16000",
                                                  "X-Session": "pytest", "X-Reference": quote("ಎರಡು lakh loan ಬೇಕು")})
    assert r.status_code == 200, r.text
    rid = r.json()["response_id"]
    card = c.get(f"/api/response/{rid}").json()
    # the scorer normalises numbers: "ಎರಡು lakh" is one token (200000), so N = 3
    assert card["family"] == "live" and card["n_words"] == 3 and card["subs"] + card["dels"] + card["ins"] == 0
    assert card["slots"]["amount"]["outcome"] == "correct" and card["audio"] and card["timings"][0]["final_candidate_ms"] == 100
    assert c.get(f"/api/audio/{rid}").status_code == 200
    conn.close()
