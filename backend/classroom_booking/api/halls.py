"""The list of halls and the weekly schedule of each one."""
from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timedelta

from flask import current_app, g, jsonify, request

from .. import scheduling
from ..auth import login_required
from ..database import get_db
from ..errors import ApiError
from ..i18n import translate as _
from ..time_utils import now
from . import bp
from .helpers import as_int, get_hall_or_404, no_store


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
    return jsonify({"hall": dict(get_hall_or_404(hall_id))})


@bp.get("/halls/<hall_id>/schedule")
@login_required
def hall_schedule(hall_id: str):
    """Weekly grid (Sunday → Thursday) with the status of every hourly slot."""
    hall = get_hall_or_404(hall_id)
    cfg = current_app.config

    week_offset = as_int(request.args.get("week_offset", 0), "week_offset")
    if not 0 <= week_offset <= cfg["MAX_WEEKS_AHEAD"]:
        raise ApiError(_("الأسبوع المطلوب خارج نطاق الحجز المسموح"), 400)

    current = now()
    start = scheduling.week_start(current.date(), week_offset)
    end = start + timedelta(days=len(scheduling.WORKING_DAYS) - 1)
    hours = list(range(cfg["FIRST_HOUR"], cfg["LAST_HOUR"]))
    booked = _bookings_by_slot(hall["id"], start, end)

    days = []
    for day in scheduling.working_days(start):
        day_date = date.fromisoformat(day["date"])
        slots = [_slot(day_date, hour, booked.get((day["date"], hour)), current) for hour in hours]
        days.append({**day, "name": _(day["name"]), "slots": slots})

    return no_store(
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


def _bookings_by_slot(hall_id: str, start: date, end: date) -> dict:
    """``{(iso_date, hour): booking row}`` for one hall between two dates."""
    rows = get_db().execute(
        """
        SELECT b.id, b.group_id, b.date, b.start_time, b.purpose, b.user_id, u.name AS user_name
        FROM bookings b JOIN users u ON u.id = b.user_id
        WHERE b.hall_id = ? AND b.date BETWEEN ? AND ?
        """,
        (hall_id, start.isoformat(), end.isoformat()),
    ).fetchall()
    return {(row["date"], scheduling.time_to_hour(row["start_time"])): row for row in rows}


def _slot(day: date, hour: int, booking, current: datetime) -> dict:
    """One cell of the grid, as the signed-in user may see it."""
    past = scheduling.is_past_slot(day, hour, current)
    if booking is None:
        return {"hour": hour, "status": "past" if past else "available"}

    is_mine = booking["user_id"] == g.user["id"]
    return {
        "hour": hour,
        "status": "past" if past else "booked",
        "booking": {
            "id": booking["id"],
            "group_id": booking["group_id"],
            "user_name": booking["user_name"],
            "is_mine": is_mine,
            "can_cancel": is_mine and not past,
            "purpose": booking["purpose"] if is_mine else None,  # private to the owner
        },
    }
