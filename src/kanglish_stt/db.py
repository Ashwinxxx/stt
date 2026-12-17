"""Project database (PostgreSQL): connection from configs/database.yaml + .env, numbered SQL migrations.

Migrations: db/migrations/NNNN_name.sql, applied in order, each in one transaction, recorded in schema_migrations
(version, applied_at, sha256). An applied migration whose file changed is an error (never edit an applied one; add
a new file). Plain SQL only, so the same files run on any PostgreSQL (India server, self-hosted Supabase).
"""
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS = ROOT / "db/migrations"


def settings() -> dict:
    import yaml
    from dotenv import dotenv_values
    cfg = yaml.safe_load((ROOT / "configs/database.yaml").read_text(encoding="utf-8"))
    env = dotenv_values(ROOT / ".env")
    return {**cfg, "password": env.get("STT_PG_PASSWORD"), "admin_password": env.get("STT_PG_ADMIN_PASSWORD"),
            "bin": env.get("STT_PG_BIN"), "data": env.get("STT_PG_DATA")}


def connect(test: bool = False, admin: bool = False, dbname: str | None = None, autocommit: bool = False):
    import psycopg
    from psycopg.rows import dict_row
    s = settings()
    if not (s["admin_password"] if admin else s["password"]):
        raise RuntimeError("no database password in .env: run scripts/ops/pg_setup.py")
    return psycopg.connect(host=s["host"], port=s["port"], autocommit=autocommit, row_factory=dict_row,
                           dbname=dbname or (s["test_database"] if test else s["database"]),
                           user=s["admin_user"] if admin else s["user"],
                           password=s["admin_password"] if admin else s["password"], connect_timeout=5)


def migrations() -> list[tuple[str, Path, str]]:
    return [(p.stem, p, hashlib.sha256(p.read_bytes()).hexdigest()) for p in sorted(MIGRATIONS.glob("[0-9]*.sql"))]


def migrate(conn, only: str | None = None) -> list[str]:
    """Applies the pending migrations (only: just that one); returns their versions."""
    with conn.cursor() as c:
        c.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version text PRIMARY KEY, sha256 text NOT NULL, "
                  "applied_at timestamptz NOT NULL DEFAULT now())")
        c.execute("SELECT version, sha256 FROM schema_migrations")
        done = {r["version"]: r["sha256"] for r in c.fetchall()}
    conn.commit()
    applied = []
    if only is not None and only not in [v for v, _, _ in migrations()]:
        raise ValueError(f"no migration {only}")
    for version, path, sha in migrations():
        if only is not None and version != only:
            continue
        if version in done:
            if done[version] != sha:
                raise RuntimeError(f"migration {version} was changed after it was applied: add a new migration instead")
            continue
        with conn.transaction(), conn.cursor() as c:
            c.execute(path.read_text(encoding="utf-8"))
            c.execute("INSERT INTO schema_migrations (version, sha256) VALUES (%s, %s)", (version, sha))
        applied.append(version)
    return applied
