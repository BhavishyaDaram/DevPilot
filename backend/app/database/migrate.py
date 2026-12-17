"""Tiny forward-only SQL migration runner (no ORM): python -m app.database.migrate

Applies migrations/NNNN_name.sql in order, each in its own transaction, and records a checksum so an
already-applied migration that was edited afterwards is detected instead of silently ignored."""
from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"
NAME_RE = re.compile(r"^(\d{4})_[a-z0-9_]+\.sql$")


class MigrationError(RuntimeError):
    pass


def discover(directory: Path = MIGRATIONS_DIR) -> list:
    files = sorted(p for p in Path(directory).glob("*.sql"))
    bad = [p.name for p in files if not NAME_RE.match(p.name)]
    if bad:
        raise MigrationError(f"badly named migration files: {bad}")
    versions = [p.name[:4] for p in files]
    if len(set(versions)) != len(versions):
        raise MigrationError("duplicate migration version numbers")
    return [(p.name[:4], p.name, p.read_text(), hashlib.sha256(p.read_bytes()).hexdigest()) for p in files]


def migrate(conn, directory: Path = MIGRATIONS_DIR) -> list:
    """Apply pending migrations on a DB-API connection. Returns the versions applied."""
    cur = conn.cursor()
    cur.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY, name TEXT NOT NULL, "
                "checksum TEXT NOT NULL, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())")
    conn.commit()
    cur.execute("SELECT version, checksum FROM schema_migrations")
    done = {r[0]: r[1] for r in cur.fetchall()}
    applied = []
    for version, name, sql, checksum in discover(directory):
        if version in done:
            if done[version] != checksum:
                raise MigrationError(f"migration {name} was modified after being applied")
            continue
        try:
            cur.execute(sql)
            cur.execute("INSERT INTO schema_migrations (version, name, checksum) VALUES (%s, %s, %s)", (version, name, checksum))
            conn.commit()
        except Exception as exc:
            conn.rollback()
            raise MigrationError(f"migration {name} failed: {exc}") from exc
        applied.append(version)
    return applied


def main() -> int:
    import psycopg
    from app.core.config import get_settings
    with psycopg.connect(get_settings().database_url) as conn:
        applied = migrate(conn)
    print("applied:", ", ".join(applied) if applied else "nothing (already up to date)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
