"""Disaster recovery: restore the database from a backup.

Runs WITHOUT starting the web app, so it works even when the live database is
missing or corrupt (exactly when you need it). Stop the app first:

    python -m classroom_booking.restore /backups/database-20260301-020000.db
    python -m classroom_booking.restore BACKUP --database /data/database.db --yes
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

from .config import Config
from .maintenance import restore_db


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("backup", help="backup file created by `flask backup-db`")
    parser.add_argument("--database", default=Config.DATABASE_PATH, help="live database path (default: %(default)s)")
    parser.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    args = parser.parse_args(argv)

    if not Path(args.backup).is_file():
        print(f"Backup not found: {args.backup}", file=sys.stderr)
        return 2
    if not args.yes:
        answer = input(f"This REPLACES {args.database}. Is the app stopped? [y/N] ")
        if answer.strip().lower() not in {"y", "yes"}:
            print("Aborted.")
            return 1
    Path(args.database).parent.mkdir(parents=True, exist_ok=True)
    try:
        restore_db(args.backup, args.database)
    except (RuntimeError, sqlite3.DatabaseError) as err:
        print(f"Nothing was changed: {err}", file=sys.stderr)
        return 1
    print(f"Restored {args.backup} → {args.database}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
