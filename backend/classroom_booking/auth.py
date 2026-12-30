"""Stateless token authentication.

After a successful login the API returns a signed, time-limited token. The
frontend sends it back on every protected request in the header::

    Authorization: Bearer <token>

Each token carries the user's ``token_version``; logging out bumps it, which
revokes every token issued before (on all devices).
"""
from __future__ import annotations

import sqlite3
from collections.abc import Callable
from functools import wraps

from flask import current_app, g, request
from itsdangerous import BadSignature, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash

from .database import get_db
from .errors import ApiError
from .i18n import translate as _

_TOKEN_SALT = "classroom-booking-auth"

# Checked when the e-mail is unknown, so a failed login takes the same time
# whether or not the account exists (prevents account enumeration by timing).
_DUMMY_HASH = generate_password_hash("timing-equaliser-not-a-real-password")


def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt=_TOKEN_SALT)


def is_disabled(email: str) -> bool:
    """Accounts that may never sign in, even if they exist in the database."""
    return email.lower() in current_app.config["DISABLED_ACCOUNTS"]


def issue_token(user: sqlite3.Row) -> str:
    return _serializer().dumps({"uid": user["id"], "v": user["token_version"]})


def verify_password(user: sqlite3.Row | None, password: str) -> bool:
    """Constant-work password check: always runs exactly one hash comparison."""
    if user is None:
        check_password_hash(_DUMMY_HASH, password)
        return False
    return check_password_hash(user["password_hash"], password)


def _user_from_token(token: str) -> sqlite3.Row | None:
    try:
        payload = _serializer().loads(token, max_age=current_app.config["TOKEN_MAX_AGE"])
    except BadSignature:  # forged, damaged or expired
        return None
    if not isinstance(payload, dict):
        return None
    user = get_db().execute(
        "SELECT id, name, email, university_id, token_version FROM users WHERE id = ?",
        (payload.get("uid"),),
    ).fetchone()
    if user is None or user["token_version"] != payload.get("v", 0):
        return None  # account deleted, or the token was revoked by a logout
    if is_disabled(user["email"]):
        return None
    return user


def public_user(row: sqlite3.Row) -> dict:
    """Serialize a user without any sensitive fields."""
    return {
        "id": row["id"],
        "name": row["name"],
        "email": row["email"],
        "university_id": row["university_id"],
        "role": "teacher",  # the only role: every account has the same permissions
    }


def login_required(view: Callable) -> Callable:
    """Reject the request with 401 unless it carries a valid token; sets ``g.user``."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        header = request.headers.get("Authorization", "")
        scheme, _sep, token = header.partition(" ")
        user = _user_from_token(token.strip()) if scheme.lower() == "bearer" and token else None
        if user is None:
            raise ApiError(_("انتهت الجلسة أو لم يتم تسجيل الدخول. الرجاء تسجيل الدخول مجدداً."), 401)
        g.user = user
        return view(*args, **kwargs)

    return wrapped
