"""Health check and the public booking rules."""
from __future__ import annotations

import sqlite3

from flask import current_app, jsonify

from ..database import get_db
from . import bp
from .helpers import no_store


@bp.get("/health")
def health():
    """Liveness + readiness: also proves the database answers."""
    try:
        get_db().execute("SELECT 1").fetchone()
    except sqlite3.Error:
        current_app.logger.exception("health_check_failed")
        return no_store(jsonify({"status": "error", "database": "unavailable"})), 503
    return no_store(jsonify({"status": "ok", "database": "ok"}))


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
            "max_purpose_length": cfg["MAX_PURPOSE_LENGTH"],
        }
    )
    response.headers["Cache-Control"] = "public, max-age=300"
    return response
