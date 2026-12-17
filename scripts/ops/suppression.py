"""The suppression list (numbers nobody may call again): docs/DATABASE.md, src/runamarga_gateway/suppression.py.

    .venv\\Scripts\\python.exe -X utf8 scripts\\ops\\suppression.py init | status | check | add | unresolved | sync [--test]

init        create the secret key of the number hashes (data/private/suppression.key, git-ignored; refused if it exists).
            BACK IT UP with the database: without it the list is useless, and no number may be called.
status      counts, and whether the key fits the table
check       reads one number from standard input: allowed or not (exit 0 / 1). Ask before every outbound call.
add         reads one number from standard input and suppresses it: --reason manual | do_not_call | data_deletion_request,
            --call-id ID to resolve a request that came without a number
unresolved  requests without a number (call id, reason, time)
sync        put the requests of the spool file (configs/gateway.yaml actions_log) into the table
--test      the test database. Numbers are read from standard input, so that they are not kept in the shell's history.
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["init", "status", "check", "add", "unresolved", "sync"])
    ap.add_argument("--reason", default="manual", choices=["manual", "do_not_call", "data_deletion_request"])
    ap.add_argument("--call-id")
    ap.add_argument("--test", action="store_true")
    a = ap.parse_args()
    from kanglish_stt import db
    from runamarga_gateway import suppression as S
    if a.cmd == "init":
        try:
            p = S.create_key()
        except FileExistsError:
            print("REFUSED: the key exists already (a second key would not find the numbers of the first)")
            return 1
        print(f"created {p.relative_to(ROOT)} (key id {S.key_id(S.load_key())}). Back it up with the database.")
        return 0
    try:
        key = S.load_key()
    except S.SuppressionError as e:
        print(f"REFUSED: {e}")
        return 1
    s = S.Suppression(key, connect=lambda: db.connect(test=a.test))
    if a.cmd == "status":
        print(s.status())
        return 0 if s.status()["key_matches"] else 1
    if a.cmd == "unresolved":
        rows = s.unresolved()
        for r in rows:
            print(r["asked_at"].isoformat(timespec="seconds"), r["reason"], r["call_id"], "synthetic" if r["synthetic"] else "")
        print(f"{len(rows)} without a number")
        return 0
    if a.cmd == "sync":
        from runamarga_gateway.server import CONFIG, GatewayConfig
        log = GatewayConfig.load().actions_log
        if not log:
            print("REFUSED: actions_log is not set")
            return 1
        n = s.sync(Path(log) if Path(log).is_absolute() else CONFIG.parents[1] / log)
        ok = s.wait(30)
        print(f"{n} requests in the spool; {'all in the table' if ok else f'{s.waiting} could not be written'}")
        return 0 if ok else 1
    number = sys.stdin.readline().strip()
    if a.cmd == "check":
        d = s.check(number)
        print("allowed" if d.allowed else f"NOT ALLOWED ({d.why})")
        return 0 if d.allowed else 1
    try:
        s.add(number, a.reason, a.call_id)
    except ValueError as e:
        print(f"REFUSED: {e}")
        return 1
    print("suppressed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
