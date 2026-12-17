"""Regression list of real mistakes (tests/regression/real_mistakes.yaml): load the cases and check a model's text.

A case passes when every must_contain phrase is in the final text and no must_not phrase is (lowercase, punctuation
ignored, whole words; "a|b" in must_contain accepts either). A case whose audio is missing is "missing", not a pass.
"""
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / "tests/regression/real_mistakes.yaml"


def load_cases(path: Path = CASES) -> list[dict]:
    import yaml
    return (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("cases") or []


def _norm(text: str) -> str:
    t = unicodedata.normalize("NFC", text or "").lower()
    t = re.sub(r"[.,?!;:\"'()\[\]…]", " ", t)
    return " " + re.sub(r"\s+", " ", t).strip() + " "


def has(text: str, phrase: str) -> bool:
    return any(_norm(p).strip() and _norm(p) in _norm(text) for p in phrase.split("|"))


def check(case: dict, text: str) -> dict:
    missing = [p for p in case.get("must_contain") or [] if not has(text, p)]
    present = [p for p in case.get("must_not") or [] if has(text, p)]
    return {"id": case["id"], "pass": not missing and not present, "missing": missing, "unwanted": present}


def run(transcribe, cases: list[dict] | None = None) -> dict:
    """transcribe(audio_samples, sample_rate) -> final text (the service pipeline). Telephone cases are fed at 8 kHz."""
    import numpy as np

    from kanglish_stt.audio import load_mono, resample
    out = []
    for case in cases if cases is not None else load_cases():
        p = ROOT / case["audio"]
        if not p.exists():
            out.append({"id": case["id"], "pass": None, "status": "missing audio"})
            continue
        x, sr = load_mono(p)
        rate = 8000 if case.get("phone") else 16000
        x = resample(x, sr, rate).astype(np.float32)
        text = transcribe(x, rate)
        out.append({**check(case, text), "status": "pass" if check(case, text)["pass"] else "FAIL", "text": text})
    done = [r for r in out if r["pass"] is not None]
    return {"cases": len(out), "checked": len(done), "passed": sum(r["pass"] for r in done),
            "failed": [r["id"] for r in done if not r["pass"]], "missing": [r["id"] for r in out if r["pass"] is None],
            "results": out}
