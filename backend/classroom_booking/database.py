"""SQLite connection handling, schema creation, migrations, seeding and backups."""
from __future__ import annotations

import os
import sqlite3
import tempfile
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path

import click
from flask import Flask, current_app, g
from werkzeug.security import generate_password_hash

from . import scheduling
from .seed_data import DEMO_BOOKINGS, DEMO_USERS, HALLS
from .time_utils import now

SCHEMA_PATH = Path(__file__).with_name("schema.sql")

# Bump when adding a migration below; fresh databases are stamped with it.
SCHEMA_VERSION = 1


# ---------------------------------------------------------------------------
# Connections
# ---------------------------------------------------------------------------
def connect(path: str, busy_timeout_ms: int = 15_000) -> sqlite3.Connection:
    """Open a connection tuned for a web server with several concurrent workers.

    * WAL journal: readers never block the writer and vice-versa.
    * busy_timeout: a writer waits for the lock instead of failing at once.
    * synchronous=NORMAL: safe with WAL (no corruption), much faster commits.
    """
    conn = sqlite3.connect(path, timeout=busy_timeout_ms / 1000)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute(f"PRAGMA busy_timeout = {int(busy_timeout_ms)}")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    return conn


def get_db() -> sqlite3.Connection:
    """Return the connection bound to the current request (opened lazily)."""
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE_PATH"], current_app.config["DB_BUSY_TIMEOUT_MS"])
    return g.db


def close_db(_exc: BaseException | None = None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def log_action(db: sqlite3.Connection, user_id: int | None, action: str) -> None:
    db.execute("INSERT INTO logs (user_id, action) VALUES (?, ?)", (user_id, action))


def insert_booking_rows(
    db: sqlite3.Connection,
    *,
    hall_id: str,
    user_id: int,
    date_iso: str,
    start_hour: int,
    duration: int,
    purpose: str,
) -> list[int]:
    """Insert one row per booked hour and return the new row ids.

    Raises ``sqlite3.IntegrityError`` if any hour is already taken; the caller
    is responsible for the surrounding transaction.
    """
    group_id = uuid.uuid4().hex
    ids = []
    for hour in range(start_hour, start_hour + duration):
        cursor = db.execute(
            "INSERT INTO bookings (group_id, hall_id, user_id, date, start_time, end_time, purpose)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                group_id,
                hall_id,
                user_id,
                date_iso,
                scheduling.hour_to_time(hour),
                scheduling.hour_to_time(hour + 1),
                purpose,
            ),
        )
        ids.append(cursor.lastrowid)
    return ids


# ---------------------------------------------------------------------------
# Creation & migrations
# ---------------------------------------------------------------------------
def init_db(path: str, *, demo_bookings: bool) -> None:
    """(Re)create every table and load the seed data at ``path``."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    db = connect(path)
    try:
        db.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        db.executemany(
            "INSERT INTO halls (id, capacity, corridor, floor) VALUES (:id, :capacity, :corridor, :floor)",
            HALLS,
        )
        user_ids = {}
        for user in DEMO_USERS:
            cursor = db.execute(
                "INSERT INTO users (name, email, password_hash, university_id, role) VALUES (?, ?, ?, ?, ?)",
                (
                    user["name"],
                    user["email"],
                    generate_password_hash(user["password"]),
                    user["university_id"],
                    user["role"],
                ),
            )
            user_ids[user["email"]] = cursor.lastrowid
        if demo_bookings:
            _seed_demo_bookings(db, user_ids)
        db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        db.commit()
    finally:
        db.close()


def create_db_if_missing(path: str, *, demo_bookings: bool) -> bool:
    """Create the database only if it does not exist yet. Safe to call from
    several processes at once: the file is built under a temporary name and
    atomically linked into place, so nobody ever sees a half-built database."""
    target = Path(path)
    if target.exists():
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".init-", suffix=".db", dir=target.parent)
    os.close(fd)
    try:
        init_db(tmp, demo_bookings=demo_bookings)
        # Fold the WAL back into the main file before publishing it.
        conn = sqlite3.connect(tmp)
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        conn.execute("PRAGMA journal_mode = DELETE")
        conn.close()
        os.link(tmp, target)  # fails if another process won the race
        return True
    except FileExistsError:
        return False
    finally:
        for leftover in (tmp, tmp + "-wal", tmp + "-shm"):
            try:
                os.remove(leftover)
            except FileNotFoundError:
                pass


def _migration_1(db: sqlite3.Connection) -> None:
    """v0 → v1: logout tokens, shared rate-limit counters, quota index."""
    columns = {row["name"] for row in db.execute("PRAGMA table_info(users)")}
    if "token_version" not in columns:
        db.execute("ALTER TABLE users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 0")
    db.execute(
        "CREATE TABLE IF NOT EXISTS rate_limits ("
        " key TEXT PRIMARY KEY, window_start INTEGER NOT NULL, count INTEGER NOT NULL)"
    )
    db.execute("DROP INDEX IF EXISTS idx_bookings_user")
    db.execute("CREATE INDEX IF NOT EXISTS idx_bookings_user_date ON bookings (user_id, date)")


MIGRATIONS = {1: _migration_1}


def migrate(path: str) -> int:
    """Upgrade an existing database to SCHEMA_VERSION. Returns the final version.

    Runs inside BEGIN IMMEDIATE so concurrent workers apply each step once.
    """
    db = connect(path)
    try:
        db.isolation_level = None  # manage the transaction explicitly
        db.execute("BEGIN IMMEDIATE")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        for target in range(version + 1, SCHEMA_VERSION + 1):
            MIGRATIONS[target](db)
            db.execute(f"PRAGMA user_version = {target}")
        db.execute("COMMIT")
        return max(version, SCHEMA_VERSION)
    except Exception:
        db.execute("ROLLBACK")
        raise
    finally:
        db.close()


def _seed_demo_bookings(db: sqlite3.Connection, user_ids: dict[str, int]) -> None:
    current = now()
    start = scheduling.week_start(current.date())
    for hall_id, email, day_index, hour, duration, purpose in DEMO_BOOKINGS:
        day = start + timedelta(days=day_index)
        # Keep the demo data in the future so it is visible on the schedule.
        if scheduling.is_past_slot(day, hour, current):
            day += timedelta(weeks=1)
        insert_booking_rows(
            db,
            hall_id=hall_id,
            user_id=user_ids[email],
            date_iso=day.isoformat(),
            start_hour=hour,
            duration=duration,
            purpose=purpose,
        )


# ---------------------------------------------------------------------------
# Backups & retention
# ---------------------------------------------------------------------------
def backup_db(path: str, dest_dir: str, keep: int = 14) -> Path:
    """Consistent online backup (safe while the app is running), verified with
    an integrity check. Keeps the newest ``keep`` backups."""
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    target = dest / f"database-{datetime.now():%Y%m%d-%H%M%S}.db"
    source = connect(path)
    copy = sqlite3.connect(target)
    try:
        source.backup(copy)
        copy.execute("PRAGMA journal_mode = DELETE")
        result = copy.execute("PRAGMA integrity_check").fetchone()[0]
        if result != "ok":
            raise RuntimeError(f"backup failed integrity check: {result}")
    finally:
        copy.close()
        source.close()
    backups = sorted(dest.glob("database-*.db"))
    for old in backups[:-keep] if keep > 0 else []:
        old.unlink()
    return target


def restore_db(backup_path: str, path: str) -> None:
    """Replace the live database with a verified backup. Stop the app first.
    Command line: ``python -m classroom_booking.restore BACKUP``."""
    check = sqlite3.connect(backup_path)
    try:
        result = check.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        check.close()
    if result != "ok":
        raise RuntimeError(f"refusing to restore a corrupt backup: {result}")
    # Start from a clean file: the old one may be missing or corrupt.
    for leftover in (path, path + "-wal", path + "-shm"):
        if os.path.exists(leftover):
            os.remove(leftover)
    source = sqlite3.connect(backup_path)
    target = sqlite3.connect(path)
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()


def purge_old_data(path: str, days: int) -> dict[str, int]:
    """Data-retention job: delete bookings and audit logs older than ``days``
    and stale rate-limit counters."""
    cutoff = (datetime.now() - timedelta(days=days)).date().isoformat()
    db = connect(path)
    try:
        bookings = db.execute("DELETE FROM bookings WHERE date < ?", (cutoff,)).rowcount
        logs = db.execute("DELETE FROM logs WHERE timestamp < ?", (cutoff,)).rowcount
        limits = db.execute(
            "DELETE FROM rate_limits WHERE window_start < ?", (int(time.time()) - 86_400,)
        ).rowcount
        db.commit()
        return {"bookings": bookings, "logs": logs, "rate_limits": limits}
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Flask integration
# ---------------------------------------------------------------------------
def init_app(app: Flask) -> None:
    app.teardown_appcontext(close_db)
    path = app.config["DATABASE_PATH"]

    @app.cli.command("init-db")
    @click.option("--no-demo", is_flag=True, help="Do not insert sample bookings.")
    def init_db_command(no_demo: bool) -> None:
        """Drop all data and recreate the database from scratch."""
        init_db(path, demo_bookings=not no_demo)
        click.echo(f"Database initialised at {path}")

    @app.cli.command("backup-db")
    @click.option("--dest", default=str(Path(path).parent / "backups"), show_default=True)
    @click.option("--keep", default=14, show_default=True, help="Number of backups to keep.")
    def backup_command(dest: str, keep: int) -> None:
        """Take a consistent backup while the app keeps running."""
        click.echo(f"Backup written to {backup_db(path, dest, keep)}")

    @app.cli.command("purge-old-data")
    @click.option("--days", default=365, show_default=True, help="Keep this many days of history.")
    def purge_command(days: int) -> None:
        """Delete bookings and logs older than --days (data retention)."""
        click.echo(f"Deleted: {purge_old_data(path, days)}")

    with app.app_context():
        create_db_if_missing(path, demo_bookings=app.config["SEED_DEMO_BOOKINGS"])
        migrate(path)
