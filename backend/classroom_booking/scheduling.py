"""Pure date/time helpers for the weekly booking grid.

The university week runs Sunday → Thursday. All times are stored in the
database in 24-hour ``HH:00`` format; converting to 12-hour labels is a
presentation concern handled by the frontend.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

# Python's date.weekday(): Monday=0 … Sunday=6
WORKING_DAYS: list[tuple[int, str, str]] = [
    (6, "sunday", "الأحد"),
    (0, "monday", "الإثنين"),
    (1, "tuesday", "الثلاثاء"),
    (2, "wednesday", "الأربعاء"),
    (3, "thursday", "الخميس"),
]
_WORKING_WEEKDAYS = {weekday for weekday, _, _ in WORKING_DAYS}


def week_start(today: date, week_offset: int = 0) -> date:
    """Return the Sunday that starts the week ``week_offset`` weeks from ``today``.

    Friday and Saturday (the weekend) already count towards the *upcoming*
    week, so the "current week" shown on those days is never entirely in the past.
    """
    days_since_sunday = (today.weekday() + 1) % 7
    sunday = today - timedelta(days=days_since_sunday)
    if not is_working_day(today):
        sunday += timedelta(weeks=1)
    return sunday + timedelta(weeks=week_offset)


def working_days(start: date) -> list[dict]:
    """List the five working days (Sunday → Thursday) of the week starting at ``start``."""
    return [
        {"key": key, "name": name, "date": (start + timedelta(days=offset)).isoformat()}
        for offset, (_, key, name) in enumerate(WORKING_DAYS)
    ]


def day_name(day: date) -> str:
    """Arabic name of a working day."""
    return next(name for weekday, _, name in WORKING_DAYS if weekday == day.weekday())


def is_working_day(day: date) -> bool:
    return day.weekday() in _WORKING_WEEKDAYS


def hour_to_time(hour: int) -> str:
    """``13`` → ``"13:00"``."""
    return f"{hour:02d}:00"


def time_to_hour(value: str) -> int:
    """``"13:00"`` → ``13``."""
    return int(value.split(":", 1)[0])


def is_past_slot(slot_date: date, hour: int, now: datetime) -> bool:
    """A slot is in the past once its starting hour has fully elapsed.

    The slot that is currently in progress stays bookable.
    """
    today = now.date()
    return slot_date < today or (slot_date == today and hour < now.hour)


def parse_iso_date(value: object) -> date | None:
    """``"2026-03-02"`` → a date; ``None`` for anything else, other ISO spellings included."""
    if not isinstance(value, str):
        return None
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.isoformat() == value else None
