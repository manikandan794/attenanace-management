#!/usr/bin/env python3
"""
Restore a database backup created by scripts/backup.py.

Usage:
    python scripts/restore.py <backup_file>

Refuses to run without an explicit --yes-i-am-sure flag, since restoring
overwrites the current database.
"""
import argparse
import os
import shutil
import subprocess
import sys
from urllib.parse import urlparse

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app.config import get_settings  # noqa: E402

settings = get_settings()


def restore_postgres(database_url: str, backup_path: str):
    parsed = urlparse(database_url.replace("postgresql+psycopg2", "postgresql"))
    env = os.environ.copy()
    if parsed.password:
        env["PGPASSWORD"] = parsed.password
    cmd = [
        "pg_restore",
        "-h", parsed.hostname or "localhost",
        "-p", str(parsed.port or 5432),
        "-U", parsed.username or "postgres",
        "-d", parsed.path.lstrip("/"),
        "--clean", "--if-exists",
        backup_path,
    ]
    subprocess.run(cmd, check=True, env=env)


def restore_sqlite(database_url: str, backup_path: str):
    db_path = database_url.replace("sqlite:///", "")
    if os.path.exists(db_path):
        shutil.copy2(db_path, db_path + ".pre-restore-backup")
        print(f"Existing database saved to {db_path}.pre-restore-backup before overwriting.")
    shutil.copy2(backup_path, db_path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("backup_file")
    parser.add_argument("--yes-i-am-sure", action="store_true",
                         help="Required - restoring overwrites the current database.")
    args = parser.parse_args()

    if not args.yes_i_am_sure:
        print("This will OVERWRITE the current database. Re-run with --yes-i-am-sure to proceed.")
        sys.exit(1)

    if settings.DATABASE_URL.startswith("sqlite"):
        restore_sqlite(settings.DATABASE_URL, args.backup_file)
    else:
        restore_postgres(settings.DATABASE_URL, args.backup_file)
    print("Restore complete.")


if __name__ == "__main__":
    main()
