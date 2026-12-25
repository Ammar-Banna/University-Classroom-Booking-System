"""REST API blueprint, mounted under ``/api``. See ``docs/API.md``."""
from __future__ import annotations

import sqlite3
import hashlib
import json
from datetime import datetime, timedelta

from flask import Blueprint, current_app, g, jsonify, request

from . import ratelimit, scheduling
from .auth import is_disabled, issue_token, login_required, public_user, verify_password
from .database import get_db, insert_booking_rows, log_action
from .errors import ApiError
from .i18n import translate as _
from .time_utils import now

bp = Blueprint("api", __name__, url_prefix="/api")

MAX_PURPOSE_LENGTH = 300


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _json_body() -> dict:
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError(_("صيغة الطلب غير صحيحة (JSON مطلوب)"), 400)
    return data


def _get_hall_or_404(hall_id: str) -> sqlite3.Row:
    hall = get_db().execute(
        "SELECT id, capacity, corridor, floor FROM halls WHERE id = ?", (hall_id,)
    ).fetchone()
    if hall is None:
        raise ApiError(_("القاعة غير موجودة"), 404)
    return hall


def _as_int(value: object, field: str) -> int:
    if isinstance(value, bool):
        raise ApiError(_("قيمة غير صالحة للحقل {field}", field=field), 400)
    try:
        return int(value)  # accepts 3 or "3"
    except (TypeError, ValueError):
        raise ApiError(_("قيمة غير صالحة للحقل {field}", field=field), 400) from None


def _no_store(response):
    response.headers["Cache-Control"] = "no-store"
    return response


def _future_hours(db: sqlite3.Connection, user_id: int, current: datetime) -> int:
    """Hours the user currently holds from the running hour onwards."""
    today = current.date().isoformat()
    return db.execute(
        "SELECT COUNT(*) FROM bookings WHERE user_id = ? AND (date > ? OR (date = ? AND start_time >= ?))",
        (user_id, today, today, scheduling.hour_to_time(current.hour)),
    ).fetchone()[0]


def _check_write_rate(user_id: int) -> None:
    if not ratelimit.enabled():
        return
    window = ratelimit.hit("write", str(user_id), window=60)
    if window.count > current_app.config["WRITE_LIMIT_PER_USER_PER_MINUTE"]:
        raise ratelimit.too_many(window.retry_after, _("طلبات كثيرة خلال وقت قصير. الرجاء الانتظار قليلاً ثم المحاولة."))


# ---------------------------------------------------------------------------
# Health & authentication
# ---------------------------------------------------------------------------
@bp.get("/health")
def health():
    """Liveness + readiness: also proves the database answers."""
    try:
        get_db().execute("SELECT 1").fetchone()
    except sqlite3.Error:
        current_app.logger.exception("health_check_failed")
        return _no_store(jsonify({"status": "error", "database": "unavailable"})), 503
    return _no_store(jsonify({"status": "ok", "database": "ok"}))


@bp.get("/config")
def booking_rules():
    """Booking rules, so the frontend never hard-codes them."""
    cfg = current_app.config
    response = jsonify(
        {
            "first_hour": cfg["FIRST_HOUR"],
            "last_hour": cfg["LAST_HOUR"],
            "max_duration_hours": cfg["MAX_DURATION_HOURS"],
            "max_weeks_ahead": cfg["MAX_WEEKS_AHEAD"],
            "max_future_hours_per_user": cfg["MAX_FUTURE_HOURS_PER_USER"],
            "max_purpose_length": MAX_PURPOSE_LENGTH,
        }
    )
    response.headers["Cache-Control"] = "public, max-age=300"
    return response


@bp.post("/auth/login")
def login():
    data = _json_body()
    email = str(data.get("email") or "").strip().lower()
    password = str(data.get("password") or "")
    if not email or not password:
        raise ApiError(_("الرجاء إدخال البريد الإلكتروني وكلمة المرور"), 400)

    cfg = current_app.config
    ip = request.remote_addr or "unknown"
    window = cfg["LOGIN_WINDOW_SECONDS"]
    if ratelimit.enabled():
        per_ip = ratelimit.hit("login-ip", ip, window=window)
        if per_ip.count > cfg["LOGIN_LIMIT_PER_IP"]:
            raise ratelimit.too_many(per_ip.retry_after)
        account_ip = ratelimit.peek("login-fail", email, ip, window=window)
        account = ratelimit.peek("login-fail-account", email, window=window)
        if account_ip.count >= cfg["LOGIN_FAILURES_PER_ACCOUNT_IP"] or account.count >= cfg["LOGIN_FAILURES_PER_ACCOUNT"]:
            retry = max(account_ip.retry_after, account.retry_after)
            raise ratelimit.too_many(
                retry,
                _(
                    "تم إيقاف تسجيل الدخول لهذا الحساب مؤقتاً بسبب محاولات خاطئة متكررة. حاول بعد {minutes} دقيقة.",
                    minutes=max(1, round(retry / 60)),
                ),
            )

    db = get_db()
    user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    if user is not None and is_disabled(user["email"]):
        user = None  # same answer (and timing) as an unknown account
    if not verify_password(user, password):
        if ratelimit.enabled():
            ratelimit.hit("login-fail", email, ip, window=window)
            ratelimit.hit("login-fail-account", email, window=window)
        raise ApiError(_("البريد الإلكتروني أو كلمة المرور غير صحيحة"), 401)

    if ratelimit.enabled():
        ratelimit.reset("login-fail", email, ip)
    try:  # the audit trail must never be the reason a login fails
        log_action(db, user["id"], "login")
        db.commit()
    except sqlite3.OperationalError:
        db.rollback()
        current_app.logger.warning("audit_log_skipped", extra={"fields": {"action": "login"}})
    return jsonify({"token": issue_token(user), "user": public_user(user)})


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
    used = _future_hours(get_db(), g.user["id"], now())
    return _no_store(
        jsonify(
            {
                "user": public_user(g.user),
                "booking_quota": {
                    "used": used,
                    "limit": limit,
                    "remaining": max(0, limit - used),
                },
            }
        )
    )


# ---------------------------------------------------------------------------
# Halls
# ---------------------------------------------------------------------------
@bp.get("/halls")
def list_halls():
    rows = get_db().execute(
        "SELECT id, capacity, corridor, floor FROM halls ORDER BY corridor, CAST(id AS INTEGER)"
    ).fetchall()
    payload = {"halls": [dict(row) for row in rows]}
    # Halls almost never change: let browsers cache for 5 minutes, then
    # revalidate cheaply with the ETag (304 Not Modified, no body).
    response = jsonify(payload)
    response.set_etag(hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:32])
    response.headers["Cache-Control"] = "public, max-age=300"
    return response.make_conditional(request)


@bp.get("/halls/<hall_id>")
def get_hall(hall_id: str):
    return jsonify({"hall": dict(_get_hall_or_404(hall_id))})


@bp.get("/halls/<hall_id>/schedule")
@login_required
def hall_schedule(hall_id: str):
    """Weekly grid (Sunday → Thursday) with the status of every hourly slot."""
    hall = _get_hall_or_404(hall_id)
    cfg = current_app.config

    week_offset = request.args.get("week_offset", 0)
    week_offset = _as_int(week_offset, "week_offset")
    if not 0 <= week_offset <= cfg["MAX_WEEKS_AHEAD"]:
        raise ApiError(_("الأسبوع المطلوب خارج نطاق الحجز المسموح"), 400)

    current = now()
    start = scheduling.week_start(current.date(), week_offset)
    end = start + timedelta(days=4)  # Thursday
    hours = list(range(cfg["FIRST_HOUR"], cfg["LAST_HOUR"]))

    rows = get_db().execute(
        """
        SELECT b.id, b.group_id, b.date, b.start_time, b.purpose, b.user_id, u.name AS user_name
        FROM bookings b JOIN users u ON u.id = b.user_id
        WHERE b.hall_id = ? AND b.date BETWEEN ? AND ?
        """,
        (hall["id"], start.isoformat(), end.isoformat()),
    ).fetchall()
    bookings = {(row["date"], scheduling.time_to_hour(row["start_time"])): row for row in rows}

    days = []
    for day in scheduling.working_days(start):
        day_date = scheduling.parse_iso_date(day["date"])
        slots = []
        for hour in hours:
            booking = bookings.get((day["date"], hour))
            past = scheduling.is_past_slot(day_date, hour, current)
            slot = {"hour": hour, "status": "past" if past else ("booked" if booking else "available")}
            if booking is not None:
                is_mine = booking["user_id"] == g.user["id"]
                slot["booking"] = {
                    "id": booking["id"],
                    "group_id": booking["group_id"],
                    "user_name": booking["user_name"],
                    "is_mine": is_mine,
                    "can_cancel": is_mine and not past,
                    # The purpose is only shown to the owner.
                    "purpose": booking["purpose"] if is_mine else None,
                }
            slots.append(slot)
        days.append({**day, "name": _(day["name"]), "slots": slots})

    return _no_store(
        jsonify(
            {
                "hall": dict(hall),
                "week_offset": week_offset,
                "max_week_offset": cfg["MAX_WEEKS_AHEAD"],
                "week_start": start.isoformat(),
                "week_end": end.isoformat(),
                "hours": hours,
                "days": days,
            }
        )
    )


# ---------------------------------------------------------------------------
# Bookings
# ---------------------------------------------------------------------------
@bp.post("/bookings")
@login_required
def create_booking():
    """Book ``duration`` consecutive hours in a hall, starting at ``start_hour``."""
    data = _json_body()
    cfg = current_app.config

    hall = _get_hall_or_404(str(data.get("hall_id") or ""))
    booking_date = scheduling.parse_iso_date(data.get("date"))
    if booking_date is None:
        raise ApiError(_("تاريخ الحجز غير صالح"), 400)
    start_hour = _as_int(data.get("start_hour"), "start_hour")
    duration = _as_int(data.get("duration", 1), "duration")
    purpose = str(data.get("purpose") or "").strip()

    if not purpose:
        raise ApiError(_("الرجاء كتابة الغرض من الحجز"), 400)
    if len(purpose) > MAX_PURPOSE_LENGTH:
        raise ApiError(_("الغرض من الحجز يجب ألا يتجاوز {limit} حرفاً", limit=MAX_PURPOSE_LENGTH), 400)
    if not 1 <= duration <= cfg["MAX_DURATION_HOURS"]:
        raise ApiError(_("مدة الحجز يجب أن تكون بين 1 و {limit} ساعات", limit=cfg["MAX_DURATION_HOURS"]), 400)
    if not cfg["FIRST_HOUR"] <= start_hour < cfg["LAST_HOUR"]:
        raise ApiError(_("وقت بداية الحجز خارج ساعات الدوام"), 400)
    if start_hour + duration > cfg["LAST_HOUR"]:
        raise ApiError(_("مدة الحجز تتجاوز نهاية ساعات الدوام"), 400)
    if not scheduling.is_working_day(booking_date):
        raise ApiError(_("لا يمكن الحجز في أيام الإجازة الأسبوعية"), 400)

    current = now()
    if scheduling.is_past_slot(booking_date, start_hour, current):
        raise ApiError(_("لا يمكن الحجز في وقت مضى"), 400)
    last_bookable_day = scheduling.week_start(current.date(), cfg["MAX_WEEKS_AHEAD"]) + timedelta(days=6)
    if booking_date > last_bookable_day:
        raise ApiError(_("تاريخ الحجز أبعد من الفترة المسموح بها"), 400)

    _check_write_rate(g.user["id"])

    # BEGIN IMMEDIATE takes the write lock *before* reading the quota, so the
    # quota check and the insert form one atomic step: two parallel requests
    # from the same user can never both squeeze under the limit.
    db = get_db()
    db.commit()
    db.execute("BEGIN IMMEDIATE")
    try:
        limit = cfg["MAX_FUTURE_HOURS_PER_USER"]
        used = _future_hours(db, g.user["id"], current)
        if used + duration > limit:
            raise ApiError(
                _(
                    "تجاوزت الحد الأقصى للحجوزات القادمة ({limit} ساعة). لديك {used} ساعة محجوزة؛ "
                    "ألغِ بعضها أو انتظر حتى تنتهي.",
                    limit=limit,
                    used=used,
                ),
                409,
            )
        ids = insert_booking_rows(
            db,
            hall_id=hall["id"],
            user_id=g.user["id"],
            date_iso=booking_date.isoformat(),
            start_hour=start_hour,
            duration=duration,
            purpose=purpose,
        )
        log_action(db, g.user["id"], f"book hall={hall['id']} date={booking_date} start={start_hour} hours={duration}")
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        raise ApiError(_("بعض الساعات المطلوبة محجوزة بالفعل، الرجاء اختيار وقت آخر"), 409) from None
    except Exception:
        db.rollback()
        raise

    return jsonify({"message": _("تم الحجز بنجاح"), "booking_ids": ids}), 201


@bp.delete("/bookings/<int:booking_id>")
@login_required
def cancel_booking(booking_id: int):
    """Cancel one booked hour. Only its owner may do this."""
    _check_write_rate(g.user["id"])
    db = get_db()
    booking = db.execute(
        "SELECT id, user_id, hall_id, date, start_time FROM bookings WHERE id = ?", (booking_id,)
    ).fetchone()
    if booking is None:
        raise ApiError(_("الحجز غير موجود"), 404)
    if booking["user_id"] != g.user["id"]:
        raise ApiError(_("لا تملك صلاحية إلغاء هذا الحجز"), 403)

    booking_date = scheduling.parse_iso_date(booking["date"])
    if scheduling.is_past_slot(booking_date, scheduling.time_to_hour(booking["start_time"]), now()):
        raise ApiError(_("لا يمكن إلغاء حجز انتهى وقته"), 400)

    # Conditional delete: if a concurrent request removed it first, report 404.
    if db.execute("DELETE FROM bookings WHERE id = ?", (booking_id,)).rowcount == 0:
        db.rollback()
        raise ApiError(_("الحجز غير موجود"), 404)
    log_action(db, g.user["id"], f"cancel booking={booking_id} hall={booking['hall_id']}")
    db.commit()
    return jsonify({"message": _("تم إلغاء الحجز بنجاح")})
