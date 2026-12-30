"""Sign-in, sign-out and the signed-in user."""
from __future__ import annotations

import sqlite3

from flask import current_app, g, jsonify, request

from .. import ratelimit
from ..auth import is_disabled, issue_token, login_required, public_user, verify_password
from ..database import future_hours, get_db, log_action
from ..errors import ApiError
from ..i18n import translate as _
from ..time_utils import now
from . import bp
from .helpers import json_body, no_store


@bp.post("/auth/login")
def login():
    data = json_body()
    email = str(data.get("email") or "").strip().lower()
    password = str(data.get("password") or "")
    if not email or not password:
        raise ApiError(_("الرجاء إدخال البريد الإلكتروني وكلمة المرور"), 400)

    ip = request.remote_addr or "unknown"
    if ratelimit.enabled():
        _count_attempt(email, ip)

    db = get_db()
    user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    if user is not None and is_disabled(user["email"]):
        user = None  # same answer (and timing) as an unknown account
    if not verify_password(user, password):
        raise ApiError(_("البريد الإلكتروني أو كلمة المرور غير صحيحة"), 401)

    if ratelimit.enabled():
        _forget_attempt(email, ip)
    try:  # the audit trail must never be the reason a login fails
        log_action(db, user["id"], "login")
        db.commit()
    except sqlite3.OperationalError:
        db.rollback()
        current_app.logger.warning("audit_log_skipped", extra={"fields": {"action": "login"}})
    return no_store(jsonify({"token": issue_token(user), "user": public_user(user)}))


def _count_attempt(email: str, ip: str) -> None:
    """Count this attempt as a failure *before* checking the password.

    Checking first and counting later would let a burst of parallel guesses all
    pass while the counter still reads zero. A successful login takes its own
    count back in ``_forget_attempt``.
    """
    cfg = current_app.config
    window = cfg["LOGIN_WINDOW_SECONDS"]

    from_ip = ratelimit.hit("login-ip", ip, window=window)
    if from_ip.count > cfg["LOGIN_LIMIT_PER_IP"]:
        raise ratelimit.too_many(from_ip.retry_after)

    # The account-wide counter comes last: one locked-out address must not be
    # able to keep feeding it and lock the owner out everywhere.
    for scope, limit in (
        (("login-fail", email, ip), cfg["LOGIN_FAILURES_PER_ACCOUNT_IP"]),
        (("login-fail-account", email), cfg["LOGIN_FAILURES_PER_ACCOUNT"]),
    ):
        failures = ratelimit.hit(*scope, window=window)
        if failures.count > limit:
            raise ratelimit.too_many(
                failures.retry_after,
                _(
                    "تم إيقاف تسجيل الدخول لهذا الحساب مؤقتاً بسبب محاولات خاطئة متكررة. حاول بعد {minutes} دقيقة.",
                    minutes=ratelimit.minutes(failures.retry_after),
                ),
            )


def _forget_attempt(email: str, ip: str) -> None:
    ratelimit.reset("login-fail", email, ip)
    ratelimit.undo_hit("login-fail-account", email)


@bp.post("/auth/logout")
@login_required
def logout():
    """Revoke every token of this user (signs out on all devices)."""
    db = get_db()
    db.execute("UPDATE users SET token_version = token_version + 1 WHERE id = ?", (g.user["id"],))
    log_action(db, g.user["id"], "logout")
    db.commit()
    return jsonify({"message": _("تم تسجيل الخروج")})


@bp.get("/auth/me")
@login_required
def me():
    limit = current_app.config["MAX_FUTURE_HOURS_PER_USER"]
    used = future_hours(get_db(), g.user["id"], now())
    return no_store(
        jsonify(
            {
                "user": public_user(g.user),
                "booking_quota": {"used": used, "limit": limit, "remaining": max(0, limit - used)},
            }
        )
    )
