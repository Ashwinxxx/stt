"""Local Label Studio client and the rules for drafts, progress and the Phase 6 gate.

Rules (user decision 2026-11-03):
  - test_v2 is transcribed by humans from scratch: never any model draft (prediction) in it, and no draft
    is ever loaded for a clip that belongs to a locked test set, whatever project it sits in.
    Correcting drafts biases references toward the drafting model and would make Phase 6 unfair.
  - dev_v2 / train_v2 may get model drafts.
  - every task records how it started: data.start = "scratch" | "draft", data.draft_model = "<model>@<version>" | "".
  - Phase 6 (baseline) runs only after the gate project (test_v2_core) is fully human-transcribed.
Talks to 127.0.0.1 only. The API token is read from .env and never printed.
"""
import json
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = "http://127.0.0.1:8080"
TEST_PROJECT = "test_v2 (LOCKED)"
# Automation plan (2026-11-03): only test_v2_core (~100 customer clips) is transcribed by a human, from scratch.
# It holds the Phase 6 references; the rest of test_v2 stays locked and untranscribed.
CORE_PROJECT = "test_v2_core (LOCKED)"
GATE_PROJECT = CORE_PROJECT
# key -> project title, and the manifest its tasks come from
PROJECTS = {"core": CORE_PROJECT, "test": TEST_PROJECT, "dev": "dev_v2", "train": "train_v2"}
MANIFESTS = {"core": "data/work/manifests/v2_core/test_clean.jsonl", "test": "data/work/manifests/v2/test_clean.jsonl",
             "dev": "data/work/manifests/v2/dev_clean.jsonl", "train": "data/work/manifests/v2/train_clean.jsonl"}
NO_DRAFT_PROJECTS = {TEST_PROJECT, CORE_PROJECT}


class DraftNotAllowed(RuntimeError):
    pass


def token(env_file: Path = ROOT / ".env") -> str:
    for line in env_file.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip() == "LABEL_STUDIO_USER_TOKEN":
            return value.strip()
    raise SystemExit("LABEL_STUDIO_USER_TOKEN missing in .env: start Label Studio first (scripts/archive/labelstudio_start.py, kept in git tag stt-pre-cleanup)")


def api(method: str, path: str, body=None, tok: str | None = None):
    tok = tok or token()
    req = urllib.request.Request(BASE + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": f"Token {tok}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            raw = r.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raise SystemExit(f"{method} {path} -> HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:300]}")


def projects_by_title(tok: str | None = None) -> dict:
    return {p["title"]: p for p in api("GET", "/api/projects?page_size=100", tok=tok)["results"]}


def all_tasks(project_id: int, tok: str | None = None) -> list[dict]:
    tasks, page = [], 1
    while True:
        r = api("GET", f"/api/tasks?project={project_id}&page={page}&page_size=500", tok=tok)
        tasks += r["tasks"]
        if len(tasks) >= r["total"] or not r["tasks"]:
            return tasks
        page += 1


def task_data(entry: dict, split: str) -> dict:
    """Label Studio task data for one manifest entry. Every task starts as 'scratch' with no draft."""
    return {
        "audio": f"/data/local-files/?d=clean16k/{entry['id']}.wav",
        "clip_id": entry["id"], "conversation": entry["conversation"], "turn": entry["turn"], "side": entry["side"],
        "side_label": "agent (A)" if entry["side"] == "A" else "customer (C)",
        "batch": entry["batch"], "split": split, "duration": entry["duration"], "recorded_at": entry["recorded_at"],
        "start": "scratch", "draft_model": "",
    }


def check_drafts_allowed(project_title: str, clip_ids, locked_test_ids: set[str]) -> None:
    """Raise DraftNotAllowed for the test project, or for any clip that belongs to a locked test set."""
    if project_title in NO_DRAFT_PROJECTS:
        raise DraftNotAllowed(f"{project_title}: humans transcribe from scratch; model drafts are never loaded here")
    leaked = sorted(set(clip_ids) & locked_test_ids)
    if leaked:
        raise DraftNotAllowed(f"{len(leaked)} clips belong to a locked test set, e.g. {leaked[:5]}; no drafts for them")


def locked_test_ids() -> set[str]:
    """Clip ids of every locked test set (from configs/test_locks.json + its split manifests)."""
    locks_path = ROOT / "configs/test_locks.json"
    ids = set()
    if locks_path.exists():
        for lock in json.loads(locks_path.read_text(encoding="utf-8")).values():
            with open(ROOT / lock["split_dir"] / "test_clean.jsonl", encoding="utf-8") as f:
                ids |= {json.loads(line)["id"] for line in f if line.strip()}
    return ids


def progress(tasks: list[dict]) -> dict:
    """Counts and hours for one project, from Label Studio task dicts. No transcript text is read."""
    def hours(ts):
        return sum(float(t["data"].get("duration", 0)) for t in ts) / 3600

    done = [t for t in tasks if t.get("is_labeled")]
    skipped = [t for t in tasks if not t.get("is_labeled") and t.get("cancelled_annotations", 0) > 0]
    return {
        "total": len(tasks), "done": len(done), "skipped": len(skipped),
        "hours_total": hours(tasks), "hours_done": hours(done),
        "hours_done_C": hours([t for t in done if t["data"].get("side") == "C"]),
        "done_from_scratch": sum(t["data"].get("start") == "scratch" for t in done),
        "done_from_draft": sum(t["data"].get("start") == "draft" for t in done),
        "with_predictions": sum(t.get("total_predictions", 0) > 0 for t in tasks),
    }


def reference_gate_problems(tasks: list[dict]) -> list[str]:
    """Why the test project isn't ready as Phase 6 references (empty list = ready)."""
    p = progress(tasks)
    problems = []
    if p["done"] < p["total"]:
        problems.append(f"{p['total'] - p['done']} of {p['total']} test clips not transcribed yet "
                        f"({p['skipped']} skipped)")
    if p["with_predictions"]:
        problems.append(f"{p['with_predictions']} test tasks have model predictions (must be 0)")
    not_scratch = sum(t["data"].get("start") != "scratch" for t in tasks)
    if not_scratch:
        problems.append(f"{not_scratch} test tasks didn't start from scratch")
    return problems
