"""One pass/fail report for several gate runs: experiments/gate_report_<date>.md (numbers only, no transcripts).

    .venv\\Scripts\\python.exe scripts\\bench\\gate_report.py sravaani1 sv1_A sv1_A2 sv1_C1 sv1_C2
    .venv\\Scripts\\python.exe scripts\\bench\\gate_report.py --dry-run          # layout check from the CPU fake run

Reads, per model, the latest experiments/<date>_gate_<model>.json whose gate_version equals configs/eval_gate.yaml's
(older versions are ignored). WER is reported in PERCENT everywhere (as_pct converts a fraction like 0.166 to 16.6).
Every run must have used cuda: the report's verdict is FAIL otherwise. One row per model in
experiments/eval_history.csv is written by scripts/bench/eval_gate.py (append_history), not by this script.
"""
import json
import sys
from datetime import date
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
CFG = yaml.safe_load((ROOT / "configs/eval_gate.yaml").read_text(encoding="utf-8"))
OFFICIAL_KEY = {"kathbath_test_known": "kathbath", "kathbath_test_unknown": "kathbath", "fleurs": "fleurs",
                "indictts_vistaar": "indictts", "indictts_subset_1h": "indictts", "vaani_kannada": "vaani",
                "vaani_english": "vaani_english", "respin": "respin"}
SLOT_KEYS = ["slot_amount", "slot_loan_type", "slot_loan_purpose", "slot_yes_no", "slot_want", "slot_place", "slot_phone"]
METRICS = ["clips", "cer_names_either", "mer", "english_latin", "kannada_kept", "kannada_word_accuracy", "names"] + SLOT_KEYS
PCT = set(METRICS) - {"clips"}
CREDITS = """FLEURS (Google; CC BY 4.0) · Kathbath (AI4Bharat, IndicSUPERB) · IndicTTS (IIT Madras TTS Consortium; AI4Bharat
Vistaar split) · Vaani (ARTPARK / IISc, Project Vaani; CC BY 4.0) · IndicVoices (AI4Bharat; CC BY 4.0; dev_natural_kn) ·
RESPIN-S1.0 (IISc SPIRE; pending - source offline). Licences and citations: docs/BENCHMARK_LICENCES.md."""


def as_pct(v):
    """WER in percent: a fraction (<= 1.0, e.g. 0.166) becomes 16.6; a percent stays."""
    if v is None:
        return None
    return round(100 * v, 2) if abs(v) <= 1.0 else round(v, 2)


def latest(model: str, folder: Path | None = None) -> dict | None:
    folder = folder or ROOT / "experiments"
    for f in sorted(folder.glob(f"*_gate_{model}.json"), reverse=True):
        r = json.loads(f.read_text(encoding="utf-8"))
        if r.get("gate_version") == CFG["gate_version"]:
            return r
    return None


def fmt(v, pct=False):
    if v is None:
        return "–"
    if isinstance(v, bool):
        return "PASS" if v else "**FAIL**"
    if isinstance(v, float):
        return f"{100 * v:.1f}%" if pct else f"{v:.2f}"
    return str(v)


def table(header: list[str], rows: list[list]) -> list[str]:
    return ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)] + ["| " + " | ".join(map(str, r)) + " |" for r in rows]


def metric_rows(res: dict, have: list[str], getter, label_prefix: str = "") -> list[list]:
    out = []
    for k in METRICS:
        vals = [getter(res[m]).get(k) if getter(res[m]) else None for m in have]
        if all(v is None for v in vals):
            continue
        out.append([f"{label_prefix}{k}"] + [fmt(v, pct=k in PCT) for v in vals])
    return out


def build(models: list[str], folder: Path | None = None, out_name: str | None = None) -> Path:
    res = {m: latest(m, folder) for m in models}
    have = [m for m in models if res[m]]
    not_cuda = [m for m in have if res[m].get("device") != "cuda"]
    L = [f"# Evaluation gate report, {date.today().isoformat()}", "",
         f"Gate version {CFG['gate_version']}; main model **{CFG['main_model']}**; reference **{CFG['reference_model']}** "
         "(untouched SraVaani-1.0). Whole pipeline: streaming endpointer (cut at 8 s) -> model -> place names -> "
         "back-translit. WER in percent. Missing runs (or other gate version): "
         + (", ".join(m for m in models if not res[m]) or "none"), ""]
    L += ["## Runs", ""] + table(["Model", "Version", "Device", "Date", "Minutes", "Training data (hours by source)"],
                                 [[m, res[m].get("version"), res[m].get("device") if res[m].get("device") == "cuda"
                                   else f"**{res[m].get('device')}**", res[m].get("date"), res[m].get("minutes"),
                                   json.dumps(res[m].get("data_mix_hours"))] for m in have])
    if not_cuda:
        L += ["", f"**REPORT FAIL: not run on cuda: {', '.join(not_cuda)}** (every gate run must use the GPU)."]
    L.append("")

    # scorer validation
    ref = res.get(CFG["reference_model"])
    off = CFG["benchmarks"]["official_wer"]
    tol = CFG["benchmarks"]["scorer_validation_tolerance"]
    rows = []
    names = list((ref or res[have[0]] if have else {"A": {}})["A"].keys()) if have else []
    for name in names + [n for n in ("respin",) if n not in names]:
        o = off.get(OFFICIAL_KEY.get(name, ""))
        pend = (CFG["benchmarks"].get("pending") or {}).get(name)
        r = (ref or {}).get("A", {}).get(name, {}) if ref else {}
        if pend or (not r.get("available") and name == "respin"):
            rows.append([name, "–", pend or "pending", o, "–", "–"])
            continue
        if not ref:
            rows.append([name, "–", "no reference run (untouched SraVaani-1.0) yet", o, "–", "–"])
            continue
        if not r.get("available"):
            rows.append([name, "–", "not available", o, "–", "–"])
            continue
        ours = as_pct(r.get("wer_raw_16k"))
        d = None if o is None or ours is None else round(ours - o, 2)
        note = (" (subset)" if r.get("subset_of") else "") + (" (not the official split)" if name == "indictts_subset_1h" else "")
        rows.append([name + note, r.get("utterances"), fmt(ours), o if o is not None else "–", fmt(d) if d is not None else "–",
                     "–" if d is None else ("yes" if abs(d) <= tol else "**no**")])
    L += ["## 1. Scorer validation: untouched SraVaani-1.0, raw model, 16 kHz vs the model card", ""]
    L += table(["Benchmark", "Clips", "Our WER", "Official", "Diff", f"Within {tol}?"], rows) + [""]

    # pass / fail
    L += ["## 2. Pass / fail", ""]
    checks = []
    for m in have:
        for c in res[m]["verdict"]["checks"]:
            if c["check"] not in checks:
                checks.append(c["check"])
    rows = [["**Verdict**"] + [("**FAIL** (not cuda)" if m in not_cuda else fmt(res[m]["verdict"]["pass"])) for m in have]]
    for ch in checks:
        cells = []
        for m in have:
            c = next((x for x in res[m]["verdict"]["checks"] if x["check"] == ch), None)
            if c is None:
                cells.append("–")
            elif c.get("pending"):  # gate v2: not deciding until its set is locked
                cells.append("– pending")
            elif "value" in c:
                cells.append(f"{fmt(c['value'])} {fmt(c['pass'])}" + (" (info only)" if c.get("info_only") else ""))
            else:
                cells.append(f"{c.get('ci95_diff')} {fmt(c['pass'])}")
        rows.append([ch] + cells)
    L += table(["Check"] + have, rows) + [""]

    # benchmarks
    L += ["## 3. Benchmarks (WER %, whole pipeline; Vaani Kannada also vs the Latin-English reference)", ""]
    rows = []
    for name in names:
        for key in ("wer_pipeline_16k", "wer_pipeline_8k", "wer_pipeline_latinref_16k", "wer_pipeline_latinref_8k"):
            vals = [res[m]["A"].get(name, {}).get(key) for m in have]
            if any(v is not None for v in vals):
                rows.append([f"{name} {key.replace('wer_pipeline_', '')}"] + [fmt(as_pct(v)) for v in vals])
        for key in ("wer_by_gender_16k", "wer_by_gender_8k"):
            genders = sorted({g for m in have for g in (res[m]["A"].get(name, {}).get(key) or {})})
            for g in genders:
                rows.append([f"{name} {key[-3:]} gender {g}"] + [fmt(as_pct((res[m]["A"].get(name, {}).get(key) or {}).get(g))) for m in have])
        for key in ("wer_by_speaker_16k",):
            s = [res[m]["A"].get(name, {}).get(key) or {} for m in have]
            if any(x.get("speakers") for x in s):
                rows.append([f"{name} 16k per speaker median / worst"] +
                            [f"{fmt(as_pct(x.get('median')))} / {fmt(as_pct(x.get('worst')))} ({x.get('speakers')})" for x in s])
    L += table(["Benchmark"] + have, rows) + [""]

    # our test sets
    L += ["## 4. Our test sets (8 kHz)", ""]
    for ts in CFG["our_sets"]["test_sets"] + ["dev_natural_kn"]:
        b = {m: res[m]["B"].get(ts) for m in have}
        title = ts + (" (possibly seen by the base model: SraVaani-1.0 trained on IndicVoices)" if ts == "dev_natural_kn" else "")
        if not any(b.values()) or all((v or {}).get("locked") is False for v in b.values()):
            L += [f"### {title}", "", "not locked yet", ""]
            continue
        L += [f"### {title}", ""]
        rows = []
        for sub in ("all", "never_seen_customer", "never_seen", "seen", "type_english", "type_mixed", "type_kannada"):
            rows += metric_rows(res, have, lambda r, sub=sub: (r["B"].get(ts) or {}).get(sub), f"{sub}: ")
        L += table(["Metric"] + have, rows) + [""]
        for grp, label in (("per_speaker", "speaker"), ("per_gender", "gender"), ("per_loan_type", "loan type"),
                           ("per_loan_purpose", "loan purpose")):
            keys = sorted({k for m in have for k in ((res[m]["B"].get(ts) or {}).get(grp) or {})})
            if not keys:
                continue
            rows = []
            for k in keys:
                vals = [((res[m]["B"].get(ts) or {}).get(grp) or {}).get(k, {}) for m in have]
                rows.append([f"{label} {k} (n={max((v.get('clips') or 0) for v in vals)})"] +
                            [f"CER {fmt(v.get('cer_names_either'), True)} · En {fmt(v.get('english_latin'), True)} · "
                             f"amount {fmt(v.get('slot_amount'), True)} · purpose {fmt(v.get('slot_loan_purpose'), True)}"
                             for v in vals])
            L += [f"By {label}:", ""] + table([label.capitalize()] + have, rows) + [""]

    # robustness and latency
    L += ["## 5. Robustness and latency", ""]
    rows = [["hallucination rate"] + [fmt((res[m]["C"].get("hallucination") or {}).get("rate"), True) for m in have]]
    for kind in ("silence", "noise", "hold_music"):
        rows.append([f"hallucination: {kind}"] + [fmt((res[m]["C"].get("hallucination") or {}).get(kind), True) for m in have])
    for snr in CFG["robustness"]["snr_db"]:
        for kind in ("pink", "babble"):
            for k in ("cer_names_either", "english_latin", "slot_amount", "slot_want"):
                rows.append([f"{kind} {snr} dB {k}"] + [fmt(((res[m]["C"].get("noise") or {}).get(f"{kind}_{snr}db") or {}).get(k), True)
                                                       for m in have])
    for k in ("ece", "accuracy_conf_below_0.6", "accuracy_conf_at_least_0.6", "share_below_0.6"):
        rows.append([f"calibration {k}"] + [fmt((res[m]["C"].get("calibration") or {}).get(k)) for m in have])
    for s in CFG["robustness"]["latency_streams"]:
        for ph in ("first", "warm"):
            for q in ("p50_ms", "p90_ms", "p99_ms"):
                rows.append([f"latency {s} stream(s) {ph} {q}"] +
                            [fmt(((res[m]["C"].get("latency") or {}).get(f"{s}_stream_{ph}") or {}).get(q)) for m in have])
    L += table(["Metric"] + have, rows) + ["", "## Credits", "", CREDITS, ""]
    out = ROOT / "experiments" / (out_name or f"gate_report_{date.today().isoformat()}.md")
    out.write_text("\n".join(L), encoding="utf-8")
    return out


def main() -> int:
    args = sys.argv[1:]
    if args[:1] == ["--dry-run"]:
        out = build(["fake"], ROOT / "data/work/eval/gate/dryrun", "../data/work/eval/gate/dryrun/gate_report_dryrun.md")
    else:
        out = build(args or ["sravaani1", "sv1_A", "sv1_A2", "sv1_C1", "sv1_C2"])
    print(f"saved {out.resolve().relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]):   # answer --help without doing any work (tests/unit/test_script_help_safety.py)
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
