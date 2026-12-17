"""Gate v2 paired checks between two models that both have cached gate outputs (data/work/eval/gate/<tag>/), e.g. a
candidate against an earlier candidate instead of the main model. No transcription: re-scores the cached texts.

    .venv\\Scripts\\python.exe -X utf8 scripts\\bench\\paired_compare.py sv1_D sv1_F

Same sets, metrics, directions and bootstrap as the gate (configs/eval_gate.yaml our_sets.compare_with_main);
ci95_diff = second model - first. Numbers to experiments/<today>_paired_<a>_vs_<b>.json.
"""
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _d in ("run", "bench", "data", "train", "ops", "tools"):   # scripts import each other across folders
    sys.path.insert(0, str(ROOT / "scripts" / _d))
sys.path.insert(0, str(ROOT / "src"))

import eval_gate as g  # noqa: E402
from kanglish_stt.unitfix import fix_units  # noqa: E402


def rows(tag: str, name: str, refs: list) -> list | None:
    f = g.CACHE / tag / f"{name}.jsonl"
    if not f.exists():
        return None
    cached = {json.loads(l)["id"]: json.loads(l) for l in open(f, encoding="utf-8")}
    if tag.startswith("sv1_"):  # outputs cached before the amount-unit safety net get it too (as in the gate)
        cached = {i: {**c, "text": fix_units(c["text"])[0]} for i, c in cached.items()}
    if not all(e["id"] in cached for e in refs):
        return None
    return [{"id": e["id"], "ref": e["text"], "text": cached[e["id"]]["text"], "conversation": e.get("conversation"),
             "score": g.score_pair(e["text"], cached[e["id"]]["text"]),
             "slots": g.slot_hits(e["text"], cached[e["id"]]["text"])} for e in refs]


def main() -> int:
    a, b = sys.argv[1], sys.argv[2]
    locks = g.load_locks()
    sets = [(n, ROOT / locks[n]["split_dir"] / "test_tel.jsonl") for n in g.CFG["our_sets"]["test_sets"] if n in locks]
    sets.append(("dev_natural_kn", g.NATURAL))
    checks = []
    for name, manifest in sets:
        refs = g.read_manifest(manifest)
        ra, rb = rows(a, name, refs), rows(b, name, refs)
        if ra is None or rb is None:
            print(f"{name}: missing cached outputs, skipped", flush=True)
            continue
        for metric, direction in g.CFG["our_sets"]["compare_with_main"].items():
            ci = g.paired_ci(ra, rb, metric, g.CFG["our_sets"]["bootstrap"])
            if ci is None:
                continue
            worse = ci[0] > 0 if direction == "lower" else ci[1] < 0
            better = ci[1] < 0 if direction == "lower" else ci[0] > 0
            c = {"check": f"{name} {metric} {b} vs {a}", "ci95_diff": [round(x, 4) for x in ci],
                 "result": "worse" if worse else "better" if better else "no clear difference"}
            checks.append(c)
            print(c, flush=True)
    out = ROOT / f"experiments/{date.today().isoformat()}_paired_{a}_vs_{b}.json"
    out.write_text(json.dumps({"a": a, "b": b, "checks": checks}, indent=1), encoding="utf-8")
    print("wrote", out)
    return 0


if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]):   # answer --help without doing any work (tests/unit/test_script_help_safety.py)
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
