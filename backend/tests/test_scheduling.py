import time
from datetime import date, datetime, timedelta, timezone

from classroom_booking import scheduling, time_utils


def test_week_start_is_sunday():
    assert scheduling.week_start(date(2026, 3, 1)) == date(2026, 3, 1)   # Sunday
    assert scheduling.week_start(date(2026, 3, 5)) == date(2026, 3, 1)   # Thursday
    # The weekend already belongs to the upcoming week.
    assert scheduling.week_start(date(2026, 3, 6)) == date(2026, 3, 8)   # Friday
    assert scheduling.week_start(date(2026, 3, 7)) == date(2026, 3, 8)   # Saturday
    assert scheduling.week_start(date(2026, 3, 2), 2) == date(2026, 3, 15)


def test_working_days():
    days = scheduling.working_days(date(2026, 3, 1))
    assert [d["date"] for d in days] == ["2026-03-01", "2026-03-02", "2026-03-03", "2026-03-04", "2026-03-05"]
    assert days[0]["name"] == "الأحد"
    assert not scheduling.is_working_day(date(2026, 3, 6))  # Friday
    assert not scheduling.is_working_day(date(2026, 3, 7))  # Saturday


def test_time_conversion():
    assert scheduling.hour_to_time(8) == "08:00"
    assert scheduling.hour_to_time(13) == "13:00"
    assert scheduling.time_to_hour("13:00") == 13


def test_is_past_slot():
    now = datetime(2026, 3, 2, 10, 30)
    assert scheduling.is_past_slot(date(2026, 3, 1), 18, now)
    assert scheduling.is_past_slot(date(2026, 3, 2), 9, now)
    assert not scheduling.is_past_slot(date(2026, 3, 2), 10, now)
    assert not scheduling.is_past_slot(date(2026, 3, 3), 8, now)


def test_parse_iso_date():
    assert scheduling.parse_iso_date("2026-03-02") == date(2026, 3, 2)
    assert scheduling.parse_iso_date("02/03/2026") is None
    assert scheduling.parse_iso_date(None) is None


def test_now_is_saudi_time_whatever_the_server_time_zone(app, monkeypatch):
    """Regression: on a UTC server, slots stayed bookable for 3 hours after they passed."""
    app.config["FIXED_NOW"] = None
    utc = datetime.now(timezone.utc).replace(tzinfo=None)
    for zone in ("UTC", "America/New_York", "Asia/Riyadh"):
        monkeypatch.setenv("TZ", zone)
        time.tzset()
        with app.app_context():
            assert abs(time_utils.now() - (utc + timedelta(hours=3))) < timedelta(seconds=30)
    monkeypatch.undo()
    time.tzset()
