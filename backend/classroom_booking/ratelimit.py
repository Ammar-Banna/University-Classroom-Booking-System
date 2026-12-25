"""Fixed-window rate limiting backed by SQLite.

Counters live in the ``rate_limits`` table rather than in process memory, so
the limits hold across every Gunicorn worker (an in-memory limiter would let
each worker grant the full allowance). Each update is a single atomic
``INSERT … ON CONFLICT … RETURNING`` statement: there is no read-then-write
race between concurrent requests.
"""
from __future__ import annotations

import hashlib
import random
import time
from dataclasses import dataclass

from flask import current_app

from .database import get_db
from .errors import ApiError
from .i18n import translate as _

_UPSERT = """
INSERT INTO rate_limits (key, window_start, count) VALUES (:key, :now, 1)
ON CONFLICT (key) DO UPDATE SET
    count        = CASE WHEN rate_limits.window_start + :window <= :now THEN 1 ELSE rate_limits.count + 1 END,
    window_start = CASE WHEN rate_limits.window_start + :window <= :now THEN :now ELSE rate_limits.window_start END
RETURNING count, window_start
"""


@dataclass
class Window:
    count: int
    retry_after: int


def _key(*parts: str) -> str:
    # Hash the parts: emails / IPs are personal data and need not be stored in clear.
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:40]


def enabled() -> bool:
    return bool(current_app.config.get("RATE_LIMIT_ENABLED", True))


def hit(*parts: str, window: int) -> Window:
    """Count one event for ``parts`` and return the updated window."""
    db = get_db()
    now = int(time.time())
    count, start = db.execute(_UPSERT, {"key": _key(*parts), "now": now, "window": window}).fetchone()
    if random.random() < 0.01:  # opportunistic clean-up of stale counters
        db.execute("DELETE FROM rate_limits WHERE window_start < ?", (now - 86_400,))
    db.commit()
    return Window(count=count, retry_after=max(1, start + window - now))


def peek(*parts: str, window: int) -> Window:
    """Return the current window for ``parts`` without counting an event."""
    now = int(time.time())
    row = get_db().execute(
        "SELECT count, window_start FROM rate_limits WHERE key = ?", (_key(*parts),)
    ).fetchone()
    if row is None or row["window_start"] + window <= now:
        return Window(count=0, retry_after=0)
    return Window(count=row["count"], retry_after=max(1, row["window_start"] + window - now))


def reset(*parts: str) -> None:
    db = get_db()
    db.execute("DELETE FROM rate_limits WHERE key = ?", (_key(*parts),))
    db.commit()


def too_many(retry_after: int, message: str | None = None) -> ApiError:
    minutes = max(1, round(retry_after / 60))
    err = ApiError(message or _("محاولات كثيرة جداً. الرجاء المحاولة بعد {minutes} دقيقة.", minutes=minutes), 429)
    err.headers = {"Retry-After": str(retry_after)}
    return err
