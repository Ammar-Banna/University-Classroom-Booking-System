"""Stateless token authentication.

After a successful login the API returns a signed, time-limited token. The
frontend sends it back on every protected request in the header::

    Authorization: Bearer <token>
"""
from __future__ import annotations

import sqlite3
from functools import wraps
from typing import Callable

from flask import current_app, g, request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from .database import get_db
from .errors import ApiError

_TOKEN_SALT = "classroom-booking-auth"


def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt=_TOKEN_SALT)


def issue_token(user_id: int) -> str:
    return _serializer().dumps({"uid": user_id})


def _user_from_token(token: str) -> sqlite3.Row | None:
    try:
        payload = _serializer().loads(token, max_age=current_app.config["TOKEN_MAX_AGE"])
    except (SignatureExpired, BadSignature):
        return None
    return get_db().execute(
        "SELECT id, name, email, university_id, role FROM users WHERE id = ?",
        (payload.get("uid"),),
    ).fetchone()


def public_user(row: sqlite3.Row) -> dict:
    """Serialize a user without any sensitive fields."""
    return {
        "id": row["id"],
        "name": row["name"],
        "email": row["email"],
        "university_id": row["university_id"],
        "role": row["role"],
    }


def login_required(view: Callable) -> Callable:
    """Reject the request with 401 unless it carries a valid token; sets ``g.user``."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        header = request.headers.get("Authorization", "")
        scheme, _, token = header.partition(" ")
        user = _user_from_token(token.strip()) if scheme.lower() == "bearer" and token else None
        if user is None:
            raise ApiError("انتهت الجلسة أو لم يتم تسجيل الدخول. الرجاء تسجيل الدخول مجدداً.", 401)
        g.user = user
        return view(*args, **kwargs)

    return wrapped
