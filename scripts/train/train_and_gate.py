"""Train, then gate: the only way a new model becomes eligible to replace the main model.

    .venv\Scripts\python.exe scripts\train\train_and_gate.py --config configs/finetune/sv1_D.yaml

1. scripts/train/finetune_nemo.py (leakage guard first, as always) -> models/finetuned/<name>.nemo
2. scripts/bench/eval_gate.py --model models/finetuned/<name>.nemo -> PASS/FAIL row in experiments/eval_history.csv
Promotion stays a separate, explicit step: scripts/bench/eval_gate.py --promote <name> (refused without a PASS row).
"""
import argparse
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    a = ap.parse_args()
    name = yaml.safe_load(Path(a.config).read_text(encoding="utf-8"))["name"]
    py = sys.executable
    r = subprocess.run([py, str(ROOT / "scripts/train/finetune_nemo.py"), "--config", a.config], cwd=ROOT)
    model = ROOT / "models/finetuned" / f"{name}.nemo"
    if r.returncode or not model.exists():
        print(f"training failed or saved no model ({r.returncode}); no gate")
        return 1
    return subprocess.run([py, str(ROOT / "scripts/bench/eval_gate.py"), "--model", str(model)], cwd=ROOT).returncode


if __name__ == "__main__":
    sys.exit(main())
