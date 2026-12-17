"""One-time setup of the local PostgreSQL cluster (no admin rights, no Windows service). docs/DATABASE.md.

    .venv\\Scripts\\python.exe -X utf8 scripts\\ops\\pg_setup.py --bin D:\\...\\pgsql\\bin --data D:\\...\\data

- Writes STT_PG_BIN / STT_PG_DATA and two generated passwords (STT_PG_ADMIN_PASSWORD, STT_PG_PASSWORD) into .env
  (git-ignored; existing keys are kept, other lines untouched). Passwords are never printed.
- initdb (UTF8, scram-sha-256) with superuser `admin_user` (configs/database.yaml); postgresql.conf:
  listen_addresses = 'localhost', the configured port; pg_hba.conf: local connections only, password required.
- Starts the cluster (scripts/ops/db.py start), creates role `user` and the databases `database` / `test_database` owned
  by it, then applies the migrations (scripts/ops/db.py migrate).
Refuses to touch an existing, non-empty data directory.
"""
import argparse
import secrets
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ENV = ROOT / ".env"


def set_env(values: dict) -> None:
    lines = ENV.read_text(encoding="utf-8").splitlines() if ENV.exists() else []
    keys = {l.split("=", 1)[0].strip() for l in lines if "=" in l and not l.lstrip().startswith("#")}
    add = [f"{k}={v}" for k, v in values.items() if k not in keys]
    if add:
        ENV.write_text("\n".join(lines + ["", "# PostgreSQL (scripts/ops/pg_setup.py)"] + add) + "\n", encoding="utf-8")


def main() -> int:
    import yaml
    from dotenv import dotenv_values
    ap = argparse.ArgumentParser()
    ap.add_argument("--bin", required=True)
    ap.add_argument("--data", required=True)
    a = ap.parse_args()
    cfg = yaml.safe_load((ROOT / "configs/database.yaml").read_text(encoding="utf-8"))
    data = Path(a.data)
    if data.exists() and any(data.iterdir()):
        print(f"REFUSED: {data} exists and is not empty")
        return 2
    set_env({"STT_PG_BIN": a.bin, "STT_PG_DATA": a.data,
             "STT_PG_ADMIN_PASSWORD": secrets.token_urlsafe(32), "STT_PG_PASSWORD": secrets.token_urlsafe(32)})
    env = dotenv_values(ENV)
    pw = ROOT / "logs" / ".pg_init_pw.tmp"
    pw.parent.mkdir(exist_ok=True)
    pw.write_text(env["STT_PG_ADMIN_PASSWORD"], encoding="utf-8")
    try:
        r = subprocess.run([str(Path(a.bin) / "initdb.exe"), "-D", str(data), "-U", cfg["admin_user"],
                            "--pwfile", str(pw), "-E", "UTF8", "--locale=C", "-A", "scram-sha-256"],
                           capture_output=True, text=True)
    finally:
        pw.unlink(missing_ok=True)
    if r.returncode:
        print(r.stdout[-2000:], r.stderr[-2000:])
        return 1
    conf = data / "postgresql.conf"
    conf.write_text(conf.read_text(encoding="utf-8") + f"\n# STT (scripts/ops/pg_setup.py)\nlisten_addresses = 'localhost'\n"
                    f"port = {cfg['port']}\npassword_encryption = 'scram-sha-256'\n", encoding="utf-8")
    (data / "pg_hba.conf").write_text(
        "# STT: local connections only, password (SCRAM) required\n"
        "# TYPE  DATABASE  USER  ADDRESS       METHOD\n"
        "host    all       all   127.0.0.1/32  scram-sha-256\n"
        "host    all       all   ::1/128       scram-sha-256\n", encoding="utf-8")
    print(f"cluster initialised at {data}")
    py = sys.executable
    if subprocess.run([py, "-X", "utf8", str(ROOT / "scripts/ops/db.py"), "start"]).returncode:
        return 1
    import psycopg
    admin = psycopg.connect(host=cfg["host"], port=cfg["port"], dbname="postgres", user=cfg["admin_user"],
                            password=env["STT_PG_ADMIN_PASSWORD"], autocommit=True)
    with admin.cursor() as c:
        c.execute(psycopg.sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
            psycopg.sql.Identifier(cfg["user"]), psycopg.sql.Literal(env["STT_PG_PASSWORD"])))
        for db in (cfg["database"], cfg["test_database"]):
            c.execute(psycopg.sql.SQL("CREATE DATABASE {} OWNER {} ENCODING 'UTF8'").format(
                psycopg.sql.Identifier(db), psycopg.sql.Identifier(cfg["user"])))
    admin.close()
    print(f"role {cfg['user']} and databases {cfg['database']}, {cfg['test_database']} created")
    return subprocess.run([py, "-X", "utf8", str(ROOT / "scripts/ops/db.py"), "migrate"]).returncode


if __name__ == "__main__":
    sys.exit(main())
