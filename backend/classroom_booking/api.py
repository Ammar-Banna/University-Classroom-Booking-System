"""REST API blueprint, mounted under ``/api``. See ``docs/API.md``."""
from __future__ import annotations

import sqlite3
from datetime import timedelta

from flask import Blueprint, current_app, g, jsonify, request
from werkzeug.security import check_password_hash

from . import scheduling
from .auth import issue_token, login_required, public_user
from .database import get_db, insert_booking_rows, log_action
from .errors import ApiError
from .time_utils import now

bp = Blueprint("api", __name__, url_prefix="/api")

MAX_PURPOSE_LENGTH = 300


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _json_body() -> dict:
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError("صيغة الطلب غير صحيحة (JSON مطلوب)", 400)
    return data


def _get_hall_or_404(hall_id: str) -> sqlite3.Row:
    hall = get_db().execute(
        "SELECT id, capacity, corridor, floor FROM halls WHERE id = ?", (hall_id,)
    ).fetchone()
    if hall is None:
        raise ApiError("القاعة غير موجودة", 404)
    return hall


def _as_int(value: object, field: str) -> int:
    if isinstance(value, bool):
        raise ApiError(f"قيمة غير صالحة للحقل {field}", 400)
    try:
        return int(value)  # accepts 3 or "3"
    except (TypeError, ValueError):
        raise ApiError(f"قيمة غير صالحة للحقل {field}", 400) from None


def _no_store(response):
    response.headers["Cache-Control"] = "no-store"
    return response


# ---------------------------------------------------------------------------
# Health & authentication
# ---------------------------------------------------------------------------
@bp.get("/health")
def health():
    return jsonify({"status": "ok"})


@bp.post("/auth/login")
def login():
    data = _json_body()
    email = str(data.get("email") or "").strip()
    password = str(data.get("password") or "")
    if not email or not password:
        raise ApiError("الرجاء إدخال البريد الإلكتروني وكلمة المرور", 400)

    db = get_db()
    user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    if user is None or not check_password_hash(user["password_hash"], password):
        raise ApiError("البريد الإلكتروني أو كلمة المرور غير صحيحة", 401)

    log_action(db, user["id"], "login")
    db.commit()
    return jsonify({"token": issue_token(user["id"]), "user": public_user(user)})


@bp.get("/auth/me")
@login_required
def me():
    return jsonify({"user": public_user(g.user)})


# ---------------------------------------------------------------------------
# Halls
# ---------------------------------------------------------------------------
@bp.get("/halls")
def list_halls():
    rows = get_db().execute(
        "SELECT id, capacity, corridor, floor FROM halls ORDER BY corridor, CAST(id AS INTEGER)"
    ).fetchall()
    return _no_store(jsonify({"halls": [dict(row) for row in rows]}))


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
        raise ApiError("الأسبوع المطلوب خارج نطاق الحجز المسموح", 400)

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

    is_admin = g.user["role"] == "admin"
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
                    "can_cancel": (is_mine or is_admin) and not past,
                    # The purpose is only shown to the owner and to administrators.
                    "purpose": booking["purpose"] if (is_mine or is_admin) else None,
                }
            slots.append(slot)
        days.append({**day, "slots": slots})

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
        raise ApiError("تاريخ الحجز غير صالح", 400)
    start_hour = _as_int(data.get("start_hour"), "start_hour")
    duration = _as_int(data.get("duration", 1), "duration")
    purpose = str(data.get("purpose") or "").strip()

    if not purpose:
        raise ApiError("الرجاء كتابة الغرض من الحجز", 400)
    if len(purpose) > MAX_PURPOSE_LENGTH:
        raise ApiError(f"الغرض من الحجز يجب ألا يتجاوز {MAX_PURPOSE_LENGTH} حرفاً", 400)
    if not 1 <= duration <= cfg["MAX_DURATION_HOURS"]:
        raise ApiError(f"مدة الحجز يجب أن تكون بين 1 و {cfg['MAX_DURATION_HOURS']} ساعات", 400)
    if not cfg["FIRST_HOUR"] <= start_hour < cfg["LAST_HOUR"]:
        raise ApiError("وقت بداية الحجز خارج ساعات الدوام", 400)
    if start_hour + duration > cfg["LAST_HOUR"]:
        raise ApiError("مدة الحجز تتجاوز نهاية ساعات الدوام", 400)
    if not scheduling.is_working_day(booking_date):
        raise ApiError("لا يمكن الحجز في أيام الإجازة الأسبوعية", 400)

    current = now()
    if scheduling.is_past_slot(booking_date, start_hour, current):
        raise ApiError("لا يمكن الحجز في وقت مضى", 400)
    last_bookable_day = scheduling.week_start(current.date(), cfg["MAX_WEEKS_AHEAD"]) + timedelta(days=6)
    if booking_date > last_bookable_day:
        raise ApiError("تاريخ الحجز أبعد من الفترة المسموح بها", 400)

    db = get_db()
    try:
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
        raise ApiError("بعض الساعات المطلوبة محجوزة بالفعل، الرجاء اختيار وقت آخر", 409) from None

    return jsonify({"message": "تم الحجز بنجاح", "booking_ids": ids}), 201


@bp.delete("/bookings/<int:booking_id>")
@login_required
def cancel_booking(booking_id: int):
    """Cancel one booked hour. Only its owner or an administrator may do this."""
    db = get_db()
    booking = db.execute(
        "SELECT id, user_id, hall_id, date, start_time FROM bookings WHERE id = ?", (booking_id,)
    ).fetchone()
    if booking is None:
        raise ApiError("الحجز غير موجود", 404)
    if booking["user_id"] != g.user["id"] and g.user["role"] != "admin":
        raise ApiError("لا تملك صلاحية إلغاء هذا الحجز", 403)

    booking_date = scheduling.parse_iso_date(booking["date"])
    if scheduling.is_past_slot(booking_date, scheduling.time_to_hour(booking["start_time"]), now()):
        raise ApiError("لا يمكن إلغاء حجز انتهى وقته", 400)

    db.execute("DELETE FROM bookings WHERE id = ?", (booking_id,))
    log_action(db, g.user["id"], f"cancel booking={booking_id} hall={booking['hall_id']}")
    db.commit()
    return jsonify({"message": "تم إلغاء الحجز بنجاح"})
