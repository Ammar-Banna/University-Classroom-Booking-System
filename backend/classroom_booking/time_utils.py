"""A single source of "now" so tests can freeze time via ``FIXED_NOW``."""
from __future__ import annotations

from datetime import datetime

from flask import current_app, has_app_context


def now() -> datetime:
    if has_app_context():
        fixed = current_app.config.get("FIXED_NOW")
        if fixed is not None:
            return fixed
    return datetime.now()
