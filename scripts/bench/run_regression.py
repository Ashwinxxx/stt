"""Run the real-mistakes regression list (tests/regression/real_mistakes.yaml) on one model, through the same
pipeline as the gate (streaming endpointer, place names, amount-unit safety net, back-translit).

    .venv\\Scripts\\python.exe -X utf8 scripts\\bench\\run_regression.py sv1_D

Prints pass / FAIL per case with the model's text (console only: the clips are the owner's own speech); nothing saved.
The gate runs the same list ("regression real_mistakes", a deciding check).
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _d in ("run", "bench", "data", "train", "ops", "tools"):   # scripts import each other across folders
    sys.path.insert(0, str(ROOT / "scripts" / _d))
sys.path.insert(0, str(ROOT / "src"))

import eval_gate as g  # noqa: E402
from kanglish_stt.regression import run  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("model", help="sv1_<run> or a .nemo path")
    a = ap.parse_args()
    model = a.model if a.model.endswith(".nemo") else f"models/finetuned/{a.model}.nemo"
    p = g.Pipeline(model, False)
    res = run(lambda x, sr: p.transcribe(x, sr)["text"])
    for r in res["results"]:
        print(f"{r['id']}: {r.get('status')}  {r.get('text', '')!r}"
              + (f"  missing {r['missing']}" if r.get("missing") else "") + (f"  unwanted {r['unwanted']}" if r.get("unwanted") else ""))
    print(f"{Path(model).stem}: {res['passed']}/{res['checked']} passed; failed {res['failed']}; "
          f"missing audio {res['missing']}")
    return 0 if not res["failed"] else 1


if __name__ == "__main__":
    sys.exit(main())
