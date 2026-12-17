"""Real-call test: status, review queue, export for v2, deletion. CPU only. docs/REAL_CALL_TEST.md.

    .venv\\Scripts\\python.exe -X utf8 scripts\\ops\\real_calls.py status
    .venv\\Scripts\\python.exe -X utf8 scripts\\ops\\real_calls.py review-queue                 # -> <root>/review_queue.jsonl
    .venv\\Scripts\\python.exe -X utf8 scripts\\ops\\real_calls.py apply-review --reviewer NAME # reviewer's edits -> store
    .venv\\Scripts\\python.exe -X utf8 scripts\\ops\\real_calls.py export                       # approved turns -> manifests
    .venv\\Scripts\\python.exe -X utf8 scripts\\ops\\real_calls.py delete --call-id C1          # rows + files of one call
    .venv\\Scripts\\python.exe -X utf8 scripts\\ops\\real_calls.py purge                        # calls past retention_until

Works with either store (configs/real_calls.yaml storage: files | postgres); audio is always a file on D:.
Console output is counts and call ids only: no transcript text, no customer reference, no phone numbers (Q6).
Review: in review_queue.jsonl set "review_status" to "approved" or "rejected" and, if the STT text is wrong,
"reviewed_text" (STYLE_GUIDE form). Only approved turns are exported; synthetic test calls never are.
Export: pool calls -> data/work/manifests/real_calls/train_tel.jsonl (training data for v2); hold-out calls ->
data/work/manifests/real_calls/test_tel.jsonl (the real_calls test set; lock it before any training).
"""
import argparse
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from kanglish_stt import realcalls as rc  # noqa: E402


def status(cfg) -> int:
    c, flags, now = Counter(), Counter(), datetime.now(timezone.utc)
    for meta, turns in rc.store(cfg).calls():
        c["calls"] += 1
        c[f"split_{meta['split']}"] += 1
        c[f"ai_disclosed_{meta.get('ai_disclosed')}"] += 1
        c["synthetic_calls"] += bool(meta.get("synthetic"))
        c["expired"] += datetime.fromisoformat(meta["retention_until"]) < now
        for t in turns:
            c["turns"] += 1
            c[f"review_{t.get('review_status')}"] += 1
            c["turns_flagged"] += bool(t.get("flags"))
            flags.update(t.get("flags") or [])
    print(json.dumps({"enabled": cfg.enabled, "storage": cfg.storage, "root": str(cfg.dir),
                      "retention_days": cfg.retention_days, "holdout_share": cfg.holdout_share, **c,
                      "flags": dict(flags)}, indent=1))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["status", "review-queue", "apply-review", "export", "delete", "purge"])
    ap.add_argument("--call-id")
    ap.add_argument("--reviewer", default="reviewer")
    a = ap.parse_args()
    cfg = rc.RealCallsConfig.load()
    if a.command == "status":
        return status(cfg)
    if a.command == "review-queue":
        out, n = rc.review_queue(cfg)
        print(f"{n} flagged turns to review -> {out}")
    elif a.command == "apply-review":
        print(f"{rc.apply_review(cfg, reviewer=a.reviewer)} reviews applied")
    elif a.command == "export":
        print(json.dumps(rc.export(cfg), indent=1))
    elif a.command == "delete":
        found = rc.delete_call(rc.valid_call_id(a.call_id), cfg)
        print(f"call {a.call_id}: {'deleted (rows and files)' if found else 'not found (nothing stored)'}")
    elif a.command == "purge":
        gone = rc.purge_expired(cfg)
        print(f"{len(gone)} calls past retention deleted: {gone}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
