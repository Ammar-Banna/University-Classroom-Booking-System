"""SQLite connection handling, schema creation and seeding."""
from __future__ import annotations

import sqlite3
import uuid
from datetime import timedelta
from pathlib import Path

import click
from flask import Flask, current_app, g
from werkzeug.security import generate_password_hash

from . import scheduling
from .seed_data import DEMO_BOOKINGS, DEMO_USERS, HALLS
from .time_utils import now

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def get_db() -> sqlite3.Connection:
    """Return the connection bound to the current request (opened lazily)."""
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE_PATH"])
    return g.db


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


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


def init_db(path: str, *, demo_bookings: bool) -> None:
    """(Re)create every table and load the seed data."""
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
        db.commit()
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


def init_app(app: Flask) -> None:
    app.teardown_appcontext(close_db)

    @app.cli.command("init-db")
    @click.option("--no-demo", is_flag=True, help="Do not insert sample bookings.")
    def init_db_command(no_demo: bool) -> None:
        """Drop all data and recreate the database from scratch."""
        init_db(app.config["DATABASE_PATH"], demo_bookings=not no_demo)
        click.echo(f"Database initialised at {app.config['DATABASE_PATH']}")

    # First run: create the database automatically.
    if not Path(app.config["DATABASE_PATH"]).exists():
        with app.app_context():
            init_db(app.config["DATABASE_PATH"], demo_bookings=app.config["SEED_DEMO_BOOKINGS"])
