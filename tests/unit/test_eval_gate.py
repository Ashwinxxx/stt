import csv
import sys
from pathlib import Path

import numpy as np

for _d in ("run", "bench", "data", "train", "ops", "tools"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / _d))

import eval_gate  # noqa: E402
from kanglish_stt.benchmarks import normalise_official, wer  # noqa: E402


def test_official_normalisation_and_wer():
    assert normalise_official("Hello, ಕನ್ನಡ‌ ಮಾತು!  OK.") == "hello ಕನ್ನಡ ಮಾತು ok"  # ZWNJ, punctuation, case
    w = wer(["a b c d", "x y"], ["a b d", "x y z"])
    assert w["wer"] == round(100 * 2 / 6, 2) and w["ref_words"] == 6


def test_snr_mixing_hits_target():
    rng = np.random.default_rng(0)
    x = np.sin(np.arange(8000) / 5).astype(np.float32)
    n = eval_gate.pink(8000, rng)
    y = eval_gate.mix(x, n, 5.0)
    noise = y - x
    snr = 10 * np.log10(np.mean(x ** 2) / np.mean(noise ** 2))
    assert abs(snr - 5.0) < 0.1


def test_history_grows_columns(tmp_path, monkeypatch):
    monkeypatch.setattr(eval_gate, "HISTORY", tmp_path / "h.csv")
    eval_gate.append_history({"model": "a", "x": 1})
    eval_gate.append_history({"model": "b", "y": 2})
    rows = list(csv.DictReader(open(tmp_path / "h.csv", encoding="utf-8")))
    assert [r["model"] for r in rows] == ["a", "b"] and rows[0]["y"] == "" and rows[1]["y"] == "2"


def test_flatten():
    assert eval_gate.flatten({"A": {"f": {"wer": 1}}, "L": [1]}) == {"A.f.wer": 1}


# ---------------------------------------------------------------- gate v3 (owner decision 2026-12-01)
NOISE = {"clips": 80, "pink_10db": {"cer_names_either": 0.06, "english_latin": 0.97, "kannada_kept": 0.97,
                                    "slot_amount": 0.73, "slot_want": 1.0},
         "babble_5db": {"cer_names_either": 0.16, "english_latin": 0.87, "kannada_kept": 0.92, "slot_amount": 0.4,
                        "slot_want": 0.92}}


def _main():
    """A main model's saved results (sv1_D-like): benchmarks, noise, latency, hallucinations, regression."""
    a = {"kathbath_test_known": {"available": True, "wer_pipeline_16k": 29.55, "wer_pipeline_8k": 29.96},
         "vaani_kannada": {"available": True, "wer_pipeline_latinref_16k": 48.7, "wer_pipeline_latinref_8k": 49.0}}
    c = {"noise": NOISE, "latency": {"1_stream_warm": {"p90_ms": 56.6}}, "hallucination": {"rate": 0.0}}
    return {"A": a, "C": c, "R": {"checked": 4, "passed": 2, "failed": ["rm002", "rm003"]}}


def _v(a=None, c=None, r=None, reference=None, b=None):
    import copy
    m = _main()
    return eval_gate.verdict("cand", copy.deepcopy(a if a is not None else m["A"]), b or {},
                             copy.deepcopy(c if c is not None else m["C"]), {}, reference, None,
                             r if r is not None else {"checked": 4, "passed": 2, "failed": ["rm002", "rm003"],
                                                      "missing": []}, main=m)


def test_gate_v3_equal_to_main_passes_and_launch_targets_only_report():
    v = _v(b={"test_v2_meta": {"all": {"slot_amount": 0.5}}})      # far below the 98% launch target
    assert v["pass"], v["failed"]
    assert any(c["check"] == "target slot_amount" and c.get("info_only") and not c["pass"] for c in v["checks"])


def test_gate_v3_public_benchmark_at_most_one_wer_point_worse_than_main():
    a = _main()["A"]
    a["kathbath_test_known"]["wer_pipeline_8k"] = 29.96 + 1.0
    assert _v(a=a)["pass"]
    a["kathbath_test_known"]["wer_pipeline_8k"] = 29.96 + 1.1
    assert _v(a=a)["failed"] == ["benchmark kathbath_test_known 8k vs sv1_D"]
    a = _main()["A"]
    a["vaani_kannada"]["wer_pipeline_latinref_16k"] = 60.0          # not a clean benchmark: reported only
    assert _v(a=a)["pass"]


def test_gate_v3_the_untouched_model_is_information_only():
    ref = {"kathbath_test_known": {"wer_pipeline_16k": 23.44, "wer_pipeline_8k": 23.52}}   # 6 points better
    v = _v(reference=ref)
    assert v["pass"] and any("untouched" in c for c in v["info_only_failed"])


def test_gate_v3_noisy_latency_hallucination_not_worse_than_main():
    import copy
    c = copy.deepcopy(_main()["C"])
    c["noise"]["babble_5db"]["slot_amount"] = 0.33                    # mean 0.565 < 0.565 + 0: worse
    assert any(f.startswith("noisy slot_amount") for f in _v(c=c)["failed"])
    c = copy.deepcopy(_main()["C"])
    c["noise"]["pink_10db"]["english_latin"] = 0.97 - 0.015           # mean -0.0075: within the 0.01 tolerance
    assert _v(c=c)["pass"]
    c = copy.deepcopy(_main()["C"])
    c["latency"]["1_stream_warm"]["p90_ms"] = 56.6 + 5.0
    assert _v(c=c)["pass"]
    c["latency"]["1_stream_warm"]["p90_ms"] = 56.6 + 6.0
    assert _v(c=c)["failed"] == ["latency p90 vs sv1_D"]
    c = copy.deepcopy(_main()["C"])
    c["hallucination"]["rate"] = 0.05
    assert _v(c=c)["failed"] == ["hallucination rate vs sv1_D"]


def test_gate_v3_missing_measurements_fail_never_pass_silently():
    v = _v(a={}, c={})
    assert {"benchmarks vs sv1_D", "noisy speech vs sv1_D", "latency p90 vs sv1_D",
            "hallucination rate vs sv1_D"} <= set(v["failed"])


def test_gate_v3_regression_no_case_the_main_model_gets_right_may_fail():
    assert _v(r={"checked": 4, "passed": 2, "failed": ["rm002", "rm003"], "missing": []})["pass"]   # same as main
    assert _v(r={"checked": 4, "passed": 3, "failed": ["rm002"], "missing": []})["pass"]           # better
    v = _v(r={"checked": 4, "passed": 2, "failed": ["rm001", "rm002"], "missing": []})               # rm001 is new
    assert not v["pass"] and v["checks"][-1]["new_failures"] == ["rm001"]


def test_wer_units_fraction_and_percent_agree():
    import gate_report
    assert gate_report.as_pct(0.166) == 16.6 and gate_report.as_pct(16.6) == 16.6
    official = gate_report.CFG["benchmarks"]["official_wer"]["kathbath"]
    assert round(gate_report.as_pct(0.166) - official, 2) == 0.0


def test_latest_ignores_other_gate_versions(tmp_path):
    import json as j
    import gate_report
    (tmp_path / "2026-01-01_gate_m.json").write_text(j.dumps({"gate_version": -1}), encoding="utf-8")
    assert gate_report.latest("m", tmp_path) is None
    (tmp_path / "2026-01-02_gate_m.json").write_text(j.dumps({"gate_version": gate_report.CFG["gate_version"]}),
                                                     encoding="utf-8")
    assert gate_report.latest("m", tmp_path)["gate_version"] == gate_report.CFG["gate_version"]
