"""Backups, restore and data retention."""
from __future__ import annotations

import os
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

from .database import connect

_REQUIRED_TABLES = {"users", "halls", "bookings", "logs"}


def backup_db(path: str, dest_dir: str, keep: int = 14) -> Path:
    """Consistent online backup (safe while the app is running), verified with
    an integrity check. Keeps the newest ``keep`` backups."""
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    target = dest / f"database-{datetime.now():%Y%m%d-%H%M%S}.db"
    try:
        _copy_db(path, target)
        _check_backup(target)
    except Exception:
        target.unlink(missing_ok=True)  # a bad copy must not push out a good one below
        raise
    backups = sorted(dest.glob("database-*.db"))
    for old in backups[:-keep] if keep > 0 else []:
        old.unlink()
    return target


def restore_db(backup_path: str, path: str) -> None:
    """Replace the live database with a verified backup. Stop the app first.
    Command line: ``python -m classroom_booking.restore BACKUP``.

    The live file is only touched once a complete, checked copy sits next to it.
    """
    backup, live = Path(backup_path), Path(path)
    if live.exists() and backup.samefile(live):
        raise RuntimeError("the backup and the live database are the same file")
    _check_backup(backup)
    incoming = live.with_name(live.name + ".restoring")
    try:
        _copy_db(backup, incoming)
        for leftover in (f"{path}-wal", f"{path}-shm"):  # they belong to the old file
            Path(leftover).unlink(missing_ok=True)
        os.replace(incoming, live)
    finally:
        incoming.unlink(missing_ok=True)


def purge_old_data(path: str, days: int, current: datetime) -> dict[str, int]:
    """Data-retention job: delete bookings and audit logs older than ``days``
    and stale rate-limit counters."""
    cutoff = (current - timedelta(days=days)).date().isoformat()
    with closing(connect(path)) as db:
        deleted = {
            "bookings": db.execute("DELETE FROM bookings WHERE date < ?", (cutoff,)).rowcount,
            "logs": db.execute("DELETE FROM logs WHERE timestamp < ?", (cutoff,)).rowcount,
            "rate_limits": db.execute(
                "DELETE FROM rate_limits WHERE window_start < ?", (int(time.time()) - 86_400,)
            ).rowcount,
        }
        db.commit()
    return deleted


def _copy_db(source_path: str | Path, target_path: str | Path) -> None:
    """Copy a database into one self-contained file (no WAL beside it)."""
    with closing(sqlite3.connect(source_path)) as source, closing(sqlite3.connect(target_path)) as target:
        source.backup(target)
        target.execute("PRAGMA journal_mode = DELETE")


def _check_backup(path: Path) -> None:
    """An empty file passes SQLite's integrity check, so look for our tables as well."""
    with closing(sqlite3.connect(path)) as db:
        result = db.execute("PRAGMA integrity_check").fetchone()[0]
        tables = {name for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    if result != "ok":
        raise RuntimeError(f"corrupt backup {path}: {result}")
    if not tables >= _REQUIRED_TABLES:
        raise RuntimeError(f"{path} is not a backup of this system")
