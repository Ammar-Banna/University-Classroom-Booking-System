"""Creating, listing and cancelling bookings."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from flask import current_app, g, jsonify

from .. import scheduling
from ..auth import login_required
from ..database import future_hours, get_db, insert_booking_rows, log_action, upcoming_bookings
from ..errors import ApiError
from ..i18n import translate as _
from ..time_utils import now
from . import bp
from .helpers import as_int, as_text, check_write_rate, get_hall_or_404, json_body, no_store

# SQLite's largest integer: a bigger id cannot exist, so its URL is simply not found.
_MAX_ID = 2**63 - 1


# ---------------------------------------------------------------------------
# Creating
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class BookingRequest:
    hall_id: str
    day: date
    start_hour: int
    duration: int
    purpose: str


def _parse_booking(data: dict) -> BookingRequest:
    """Read the fields; the booking rules are checked in ``_check_rules``."""
    hall = get_hall_or_404(str(data.get("hall_id") or ""))
    day = scheduling.parse_iso_date(data.get("date"))
    if day is None:
        raise ApiError(_("تاريخ الحجز غير صالح"), 400)
    return BookingRequest(
        hall_id=hall["id"],
        day=day,
        start_hour=as_int(data.get("start_hour"), "start_hour"),
        duration=as_int(data.get("duration", 1), "duration"),
        purpose=as_text(data.get("purpose"), "purpose"),
    )


def _check_rules(booking: BookingRequest, current: datetime) -> None:
    cfg = current_app.config
    max_purpose, max_duration = cfg["MAX_PURPOSE_LENGTH"], cfg["MAX_DURATION_HOURS"]

    if not booking.purpose:
        raise ApiError(_("الرجاء كتابة الغرض من الحجز"), 400)
    if len(booking.purpose) > max_purpose:
        raise ApiError(_("الغرض من الحجز يجب ألا يتجاوز {limit} حرفاً", limit=max_purpose), 400)
    if not 1 <= booking.duration <= max_duration:
        raise ApiError(_("مدة الحجز يجب أن تكون بين 1 و {limit} ساعات", limit=max_duration), 400)
    if not cfg["FIRST_HOUR"] <= booking.start_hour < cfg["LAST_HOUR"]:
        raise ApiError(_("وقت بداية الحجز خارج ساعات الدوام"), 400)
    if booking.start_hour + booking.duration > cfg["LAST_HOUR"]:
        raise ApiError(_("مدة الحجز تتجاوز نهاية ساعات الدوام"), 400)
    if not scheduling.is_working_day(booking.day):
        raise ApiError(_("لا يمكن الحجز في أيام الإجازة الأسبوعية"), 400)
    if scheduling.is_past_slot(booking.day, booking.start_hour, current):
        raise ApiError(_("لا يمكن الحجز في وقت مضى"), 400)
    last_bookable_day = scheduling.week_start(current.date(), cfg["MAX_WEEKS_AHEAD"]) + timedelta(days=6)
    if booking.day > last_bookable_day:
        raise ApiError(_("تاريخ الحجز أبعد من الفترة المسموح بها"), 400)


def _check_quota(db: sqlite3.Connection, duration: int, current: datetime) -> None:
    limit = current_app.config["MAX_FUTURE_HOURS_PER_USER"]
    used = future_hours(db, g.user["id"], current)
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


@bp.post("/bookings")
@login_required
def create_booking():
    """Book ``duration`` consecutive hours in a hall, starting at ``start_hour``."""
    booking = _parse_booking(json_body())
    current = now()
    _check_rules(booking, current)
    check_write_rate(g.user["id"])

    # BEGIN IMMEDIATE takes the write lock *before* reading the quota, so the
    # quota check and the insert form one atomic step: two parallel requests
    # from the same user can never both squeeze under the limit.
    db = get_db()
    db.execute("BEGIN IMMEDIATE")
    try:
        _check_quota(db, booking.duration, current)
        ids = insert_booking_rows(
            db,
            hall_id=booking.hall_id,
            user_id=g.user["id"],
            date_iso=booking.day.isoformat(),
            start_hour=booking.start_hour,
            duration=booking.duration,
            purpose=booking.purpose,
        )
        log_action(
            db,
            g.user["id"],
            f"book hall={booking.hall_id} date={booking.day} start={booking.start_hour} hours={booking.duration}",
        )
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        raise ApiError(_("بعض الساعات المطلوبة محجوزة بالفعل، الرجاء اختيار وقت آخر"), 409) from None
    except Exception:
        db.rollback()
        raise

    return jsonify({"message": _("تم الحجز بنجاح"), "booking_ids": ids}), 201


# ---------------------------------------------------------------------------
# Listing
# ---------------------------------------------------------------------------
@bp.get("/bookings")
@login_required
def my_bookings():
    """The signed-in user's upcoming bookings; the hours of one booking are grouped."""
    current = now()
    current_week = scheduling.week_start(current.date())
    groups: dict[str, dict] = {}
    for row in upcoming_bookings(get_db(), g.user["id"], current):
        group = groups.setdefault(
            row["group_id"],
            {
                "group_id": row["group_id"],
                "hall_id": row["hall_id"],
                "date": row["date"],
                "day_name": _(scheduling.day_name(date.fromisoformat(row["date"]))),
                "week_offset": (date.fromisoformat(row["date"]) - current_week).days // 7,
                "purpose": row["purpose"],
                "hours": [],
            },
        )
        group["hours"].append(scheduling.time_to_hour(row["start_time"]))
    return no_store(jsonify({"bookings": list(groups.values())}))


# ---------------------------------------------------------------------------
# Cancelling
# ---------------------------------------------------------------------------
@bp.delete(f"/bookings/<int(max={_MAX_ID}):booking_id>")
@login_required
def cancel_booking(booking_id: int):
    """Cancel one booked hour. Only its owner may do this."""
    check_write_rate(g.user["id"])
    db = get_db()
    booking = db.execute(
        "SELECT id, user_id, hall_id, date, start_time FROM bookings WHERE id = ?", (booking_id,)
    ).fetchone()
    if booking is None:
        raise ApiError(_("الحجز غير موجود"), 404)
    if booking["user_id"] != g.user["id"]:
        raise ApiError(_("لا تملك صلاحية إلغاء هذا الحجز"), 403)

    day, hour = date.fromisoformat(booking["date"]), scheduling.time_to_hour(booking["start_time"])
    if scheduling.is_past_slot(day, hour, now()):
        raise ApiError(_("لا يمكن إلغاء حجز انتهى وقته"), 400)

    # Conditional delete: if a concurrent request removed it first, report 404.
    if db.execute("DELETE FROM bookings WHERE id = ?", (booking_id,)).rowcount == 0:
        db.rollback()
        raise ApiError(_("الحجز غير موجود"), 404)
    log_action(db, g.user["id"], f"cancel booking={booking_id} hall={booking['hall_id']}")
    db.commit()
    return jsonify({"message": _("تم إلغاء الحجز بنجاح")})


@bp.delete("/bookings/group/<group_id>")
@login_required
def cancel_group(group_id: str):
    """Cancel every hour of a booking that has not passed yet.

    Someone else's booking answers 404, exactly like one that does not exist.
    """
    check_write_rate(g.user["id"])
    db = get_db()
    ids = [row["id"] for row in upcoming_bookings(db, g.user["id"], now()) if row["group_id"] == group_id]
    cancelled = sum(db.execute("DELETE FROM bookings WHERE id = ?", (row_id,)).rowcount for row_id in ids)
    if not cancelled:
        db.rollback()
        raise ApiError(_("الحجز غير موجود"), 404)
    log_action(db, g.user["id"], f"cancel group={group_id} hours={cancelled}")
    db.commit()
    return jsonify({"message": _("تم إلغاء الحجز بنجاح"), "cancelled_hours": cancelled})
