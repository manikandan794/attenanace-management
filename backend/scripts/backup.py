#!/usr/bin/env python3
"""
Backup the database - PostgreSQL (pg_dump) or SQLite (safe file copy).

Usage:
    python scripts/backup.py

Writes a timestamped backup into BACKUP_DIR. Does not touch the volume
docker-compose maps for Postgres data directly - always goes through the
proper dump tool so the backup is a consistent, restorable snapshot
rather than a raw (possibly mid-write) copy of database files.
"""
import os
import shutil
import subprocess
import sys
from datetime import datetime
from urllib.parse import urlparse

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app.config import get_settings  # noqa: E402

settings = get_settings()


def backup_postgres(database_url: str, backup_dir: str) -> str:
    parsed = urlparse(database_url.replace("postgresql+psycopg2", "postgresql"))
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    output_path = os.path.join(backup_dir, f"hostel_pg_backup_{timestamp}.dump")

    env = os.environ.copy()
    if parsed.password:
        env["PGPASSWORD"] = parsed.password

    cmd = [
        "pg_dump",
        "-h", parsed.hostname or "localhost",
        "-p", str(parsed.port or 5432),
        "-U", parsed.username or "postgres",
        "-Fc",  # custom format - restorable with pg_restore, supports selective restore
        "-f", output_path,
        parsed.path.lstrip("/"),
    ]
    subprocess.run(cmd, check=True, env=env)
    return output_path


def backup_sqlite(database_url: str, backup_dir: str) -> str:
    db_path = database_url.replace("sqlite:///", "")
    if not os.path.exists(db_path):
        raise FileNotFoundError(f"SQLite database not found at {db_path}")
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    output_path = os.path.join(backup_dir, f"hostel_sqlite_backup_{timestamp}.db")

    # Use the sqlite3 CLI's ".backup" (a consistent, connection-safe copy)
    # rather than a raw filesystem copy, which could catch the DB mid-write.
    result = subprocess.run(["sqlite3", db_path, f".backup '{output_path}'"], capture_output=True, text=True)
    if result.returncode != 0:
        # Fall back to a plain file copy if the sqlite3 CLI isn't installed -
        # acceptable for local dev, not recommended for production.
        shutil.copy2(db_path, output_path)
    return output_path


def main():
    os.makedirs(settings.BACKUP_DIR, exist_ok=True)
    if settings.DATABASE_URL.startswith("sqlite"):
        path = backup_sqlite(settings.DATABASE_URL, settings.BACKUP_DIR)
    else:
        path = backup_postgres(settings.DATABASE_URL, settings.BACKUP_DIR)
    print(f"Backup written to {path}")


if __name__ == "__main__":
    main()
