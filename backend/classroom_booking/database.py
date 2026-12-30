"""SQLite connections, booking queries, schema creation, migrations and seeding."""
from __future__ import annotations

import os
import sqlite3
import tempfile
import uuid
from datetime import datetime, timedelta
from pathlib import Path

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


def _from_running_hour(current: datetime) -> tuple[str, dict]:
    """SQL condition (and its parameters) for bookings from the running hour onwards."""
    return (
        "(date > :today OR (date = :today AND start_time >= :hour))",
        {"today": current.date().isoformat(), "hour": scheduling.hour_to_time(current.hour)},
    )


def future_hours(db: sqlite3.Connection, user_id: int, current: datetime) -> int:
    """How many hours the user holds from the running hour onwards."""
    condition, params = _from_running_hour(current)
    return db.execute(
        f"SELECT COUNT(*) FROM bookings WHERE user_id = :user AND {condition}", {"user": user_id, **params}
    ).fetchone()[0]


def upcoming_bookings(db: sqlite3.Connection, user_id: int, current: datetime) -> list[sqlite3.Row]:
    """The user's booked hours from the running hour onwards, in time order."""
    condition, params = _from_running_hour(current)
    return db.execute(
        "SELECT id, group_id, hall_id, date, start_time, purpose FROM bookings"
        f" WHERE user_id = :user AND {condition} ORDER BY date, start_time, hall_id",
        {"user": user_id, **params},
    ).fetchall()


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
def init_db(path: str, *, demo_users: bool, demo_bookings: bool) -> None:
    """(Re)create every table at ``path`` and load the halls.

    The demo accounts have published passwords, so they are optional. The demo
    bookings belong to them and are skipped without them.
    """
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    db = connect(path)
    try:
        db.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        db.executemany(
            "INSERT INTO halls (id, capacity, corridor, floor) VALUES (:id, :capacity, :corridor, :floor)",
            HALLS,
        )
        if demo_users:
            user_ids = _seed_demo_users(db)
            if demo_bookings:
                _seed_demo_bookings(db, user_ids)
        db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        db.commit()
    finally:
        db.close()


def create_db_if_missing(path: str, *, demo_users: bool, demo_bookings: bool) -> bool:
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
        init_db(tmp, demo_users=demo_users, demo_bookings=demo_bookings)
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
            Path(leftover).unlink(missing_ok=True)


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
        if db.in_transaction:
            db.execute("ROLLBACK")
        raise
    finally:
        db.close()


def _seed_demo_users(db: sqlite3.Connection) -> dict[str, int]:
    """Insert the demo accounts; returns ``{email: id}``."""
    return {
        user["email"]: db.execute(
            "INSERT INTO users (name, email, password_hash, university_id, role) VALUES (?, ?, ?, ?, 'teacher')",
            (user["name"], user["email"], generate_password_hash(user["password"]), user["university_id"]),
        ).lastrowid
        for user in DEMO_USERS
    }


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
# Flask integration
# ---------------------------------------------------------------------------
def init_app(app: Flask) -> None:
    app.teardown_appcontext(close_db)
    path = app.config["DATABASE_PATH"]
    with app.app_context():  # the seed data is dated relative to the app's clock
        create_db_if_missing(
            path,
            demo_users=app.config["SEED_DEMO_USERS"],
            demo_bookings=app.config["SEED_DEMO_BOOKINGS"],
        )
        migrate(path)
