"""Managing accounts. Used by the commands in ``cli.py``; there is no web page for it."""
from __future__ import annotations

import sqlite3

from werkzeug.security import generate_password_hash

from .database import log_action

MIN_PASSWORD_LENGTH = 8


class UserError(Exception):
    """The request cannot be carried out; the message says why."""


def create_user(db: sqlite3.Connection, *, name: str, email: str, university_id: str, password: str) -> int:
    name, email, university_id = name.strip(), email.strip().lower(), university_id.strip()
    if not name or not university_id or "@" not in email:
        raise UserError("A name, a valid email and a university ID are required.")
    _check_password(password)
    try:
        user_id = db.execute(
            "INSERT INTO users (name, email, password_hash, university_id, role) VALUES (?, ?, ?, ?, 'teacher')",
            (name, email, generate_password_hash(password), university_id),
        ).lastrowid
    except sqlite3.IntegrityError:
        db.rollback()
        raise UserError("That email or university ID is already in use.") from None
    log_action(db, user_id, "account created")
    db.commit()
    return user_id


def set_password(db: sqlite3.Connection, email: str, password: str) -> None:
    """Change the password and sign the user out everywhere."""
    _check_password(password)
    user_id = _find(db, email)
    db.execute(
        "UPDATE users SET password_hash = ?, token_version = token_version + 1 WHERE id = ?",
        (generate_password_hash(password), user_id),
    )
    log_action(db, user_id, "password changed")
    db.commit()


def delete_user(db: sqlite3.Connection, email: str) -> None:
    """Delete the account and all its bookings; its log entries stay, without a name."""
    db.execute("DELETE FROM users WHERE id = ?", (_find(db, email),))
    db.commit()


def list_users(db: sqlite3.Connection) -> list[sqlite3.Row]:
    return db.execute(
        "SELECT u.name, u.email, u.university_id, COUNT(b.id) AS booked_hours"
        " FROM users u LEFT JOIN bookings b ON b.user_id = u.id GROUP BY u.id ORDER BY u.id"
    ).fetchall()


def _find(db: sqlite3.Connection, email: str) -> int:
    row = db.execute("SELECT id FROM users WHERE email = ?", (email.strip(),)).fetchone()
    if row is None:
        raise UserError(f"No account with the email {email}.")
    return row["id"]


def _check_password(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise UserError(f"The password must be at least {MIN_PASSWORD_LENGTH} characters.")
