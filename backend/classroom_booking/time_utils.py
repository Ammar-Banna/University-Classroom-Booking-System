"""A single source of "now": local time at the university, whatever the server's time zone."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from flask import current_app


def now() -> datetime:
    """Naive local time. Tests freeze it with ``FIXED_NOW``."""
    config = current_app.config
    if config["FIXED_NOW"] is not None:
        return config["FIXED_NOW"]
    local = timezone(timedelta(hours=config["UTC_OFFSET_HOURS"]))
    return datetime.now(local).replace(tzinfo=None)
