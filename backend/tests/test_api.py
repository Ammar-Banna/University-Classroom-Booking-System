"""End-to-end tests of the REST API (frozen clock: Monday 2026-03-02 10:30)."""
import pytest
from werkzeug.security import generate_password_hash

from classroom_booking.database import connect

MONDAY = "2026-03-02"
TUESDAY = "2026-03-03"


def book(client, headers, **overrides):
    payload = {"hall_id": "1204", "date": TUESDAY, "start_hour": 9, "duration": 1, "purpose": "محاضرة"}
    payload.update(overrides)
    return client.post("/api/bookings", json=payload, headers=headers)


def schedule(client, headers, hall="1204", week=0):
    response = client.get(f"/api/halls/{hall}/schedule?week_offset={week}", headers=headers)
    assert response.status_code == 200, response.get_json()
    return response.get_json()


def slot(data, date, hour):
    day = next(d for d in data["days"] if d["date"] == date)
    return next(s for s in day["slots"] if s["hour"] == hour)


# --- Health & frontend ------------------------------------------------------
def test_health(client):
    assert client.get("/api/health").get_json() == {"status": "ok", "database": "ok"}


def test_frontend_is_served(client):
    assert client.get("/").status_code == 200
    assert client.get("/css/style.css").status_code == 200


def test_unknown_api_route_returns_json_404(client):
    response = client.get("/api/does-not-exist")
    assert response.status_code == 404
    assert "error" in response.get_json()


# --- Authentication ---------------------------------------------------------
def test_login_returns_token_without_password(client):
    response = client.post("/api/auth/login", json={"email": "TEACHER@demo.local", "password": "teacher123"})
    assert response.status_code == 200
    body = response.get_json()
    assert body["token"]
    assert body["user"]["role"] == "teacher"
    assert "password" not in body["user"] and "password_hash" not in body["user"]


def test_login_rejects_wrong_password(client):
    response = client.post("/api/auth/login", json={"email": "teacher@demo.local", "password": "nope"})
    assert response.status_code == 401


def test_login_rejects_missing_body(client):
    assert client.post("/api/auth/login", data="not json").status_code == 400


def test_passwords_are_hashed(app):
    db = connect(app.config["DATABASE_PATH"])
    hashes = [row["password_hash"] for row in db.execute("SELECT password_hash FROM users")]
    db.close()
    assert all(h not in {"teacher123"} for h in hashes)


def test_me_requires_valid_token(client, teacher_headers):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer forged"}).status_code == 401
    assert client.get("/api/auth/me", headers=teacher_headers).get_json()["user"]["email"] == "teacher@demo.local"


# --- Halls ------------------------------------------------------------------
def test_list_halls(client):
    halls = client.get("/api/halls").get_json()["halls"]
    ids = {h["id"] for h in halls}
    assert len(halls) == 59
    assert "304" in ids  # matches the ground-floor map


def test_hall_not_found(client):
    assert client.get("/api/halls/9999").status_code == 404


def test_schedule_requires_login(client):
    assert client.get("/api/halls/1204/schedule").status_code == 401


def test_schedule_shape_and_past_slots(client, teacher_headers):
    data = schedule(client, teacher_headers)
    assert data["week_start"] == "2026-03-01" and data["week_end"] == "2026-03-05"
    assert [d["key"] for d in data["days"]] == ["sunday", "monday", "tuesday", "wednesday", "thursday"]
    assert data["hours"] == list(range(8, 19))
    assert slot(data, "2026-03-01", 15)["status"] == "past"   # yesterday
    assert slot(data, MONDAY, 9)["status"] == "past"          # earlier today
    assert slot(data, MONDAY, 10)["status"] == "available"    # in progress → still bookable
    assert slot(data, TUESDAY, 9)["status"] == "available"


def test_schedule_rejects_out_of_range_week(client, teacher_headers):
    assert client.get("/api/halls/1204/schedule?week_offset=4", headers=teacher_headers).status_code == 400
    assert client.get("/api/halls/1204/schedule?week_offset=-1", headers=teacher_headers).status_code == 400
    assert client.get("/api/halls/1204/schedule?week_offset=abc", headers=teacher_headers).status_code == 400


# --- Creating bookings ------------------------------------------------------
def test_booking_requires_login(client):
    assert book(client, {}).status_code == 401


def test_multi_hour_booking_across_noon(client, teacher_headers):
    """Regression: hours after 12:00 used to be stored as 01:00, 02:00 … and collide with the morning."""
    response = book(client, teacher_headers, start_hour=11, duration=3)
    assert response.status_code == 201
    assert len(response.get_json()["booking_ids"]) == 3

    data = schedule(client, teacher_headers)
    for hour in (11, 12, 13):
        assert slot(data, TUESDAY, hour)["status"] == "booked"
        assert slot(data, TUESDAY, hour)["booking"]["is_mine"] is True
    assert slot(data, TUESDAY, 8)["status"] == "available"
    assert slot(data, TUESDAY, 14)["status"] == "available"


def test_evening_booking_does_not_spill_into_morning(client, teacher_headers):
    assert book(client, teacher_headers, start_hour=15, duration=4).status_code == 201
    data = schedule(client, teacher_headers)
    assert all(slot(data, TUESDAY, h)["status"] == "booked" for h in (15, 16, 17, 18))
    assert all(slot(data, TUESDAY, h)["status"] == "available" for h in (8, 9, 10))


def test_double_booking_is_rejected_atomically(client, teacher_headers, other_headers):
    assert book(client, teacher_headers, start_hour=10, duration=1).status_code == 201
    response = book(client, other_headers, start_hour=9, duration=3)  # 9, 10 (taken), 11
    assert response.status_code == 409
    data = schedule(client, other_headers)
    assert slot(data, TUESDAY, 9)["status"] == "available"   # nothing partially saved
    assert slot(data, TUESDAY, 11)["status"] == "available"


def test_booking_validation(client, teacher_headers):
    cases = [
        {"start_hour": 18, "duration": 2},           # runs past 19:00
        {"start_hour": 7},                           # before opening
        {"duration": 5},                             # too long
        {"duration": 0},
        {"purpose": "   "},                          # empty purpose
        {"purpose": "x" * 301},
        {"date": "2026-03-06"},                      # Friday
        {"date": "2026-03-01"},                      # past
        {"date": MONDAY, "start_hour": 9},           # earlier today
        {"date": "2026-04-01"},                      # beyond allowed weeks
        {"date": "not-a-date"},
        {"start_hour": "nine"},
        {"hall_id": "9999"},
    ]
    for overrides in cases:
        response = book(client, teacher_headers, **overrides)
        assert response.status_code in (400, 404), (overrides, response.get_json())


def test_booking_current_in_progress_slot_is_allowed(client, teacher_headers):
    assert book(client, teacher_headers, date=MONDAY, start_hour=10).status_code == 201


@pytest.mark.parametrize("raw", [
    '{"start_hour": Infinity}', '{"start_hour": 1e400}', '{"start_hour": 9.9}', '{"start_hour": true}',
    '{"purpose": "\\ud800"}', '{"hall_id": "\\ud800"}', '{"purpose": {"a": 1}}',
    '{"purpose": "\\u200f\\u200b"}',                      # nothing visible
    '{"date": "20260303"}', '{"date": "2026-W10-2"}',      # ISO, but not YYYY-MM-DD
])
def test_malformed_values_are_refused_not_crashed_on(client, teacher_headers, raw):
    base = '{"hall_id": "1204", "date": "2026-03-03", "start_hour": 9, "duration": 1, "purpose": "x", '
    response = client.post("/api/bookings", data=base + raw[1:], content_type="application/json", headers=teacher_headers)
    assert response.status_code == 400, response.get_json()


def test_control_characters_are_removed_from_the_purpose(client, teacher_headers):
    assert book(client, teacher_headers, purpose="  a\x00b\nc ").status_code == 201
    assert slot(schedule(client, teacher_headers), TUESDAY, 9)["booking"]["purpose"] == "ab\nc"


def test_login_with_broken_unicode_is_a_bad_request(client):
    response = client.post("/api/auth/login", data='{"email": "\\ud800", "password": "x"}', content_type="application/json")
    assert response.status_code == 400


def test_http_errors_are_translated(client):
    for method, path in (("get", "/api/nope"), ("put", "/api/halls")):
        arabic = getattr(client, method)(path).get_json()["error"]
        english = getattr(client, method)(path, headers={"Accept-Language": "en"}).get_json()["error"]
        assert not arabic.isascii() and english.isascii()


# --- The user's own bookings --------------------------------------------------
def my_bookings(client, headers):
    return client.get("/api/bookings", headers=headers).get_json()["bookings"]


def test_my_bookings_lists_only_mine_grouped_and_upcoming(client, teacher_headers, other_headers):
    book(client, teacher_headers, date="2026-03-10", start_hour=11, duration=3)
    book(client, teacher_headers, date=MONDAY, start_hour=10, hall_id="1206")
    book(client, other_headers, start_hour=15)
    mine = my_bookings(client, teacher_headers)
    assert [(b["hall_id"], b["date"], b["hours"], b["week_offset"]) for b in mine] == [
        ("1206", MONDAY, [10], 0),
        ("1204", "2026-03-10", [11, 12, 13], 1),
    ]
    assert mine[0]["day_name"] == "الإثنين" and mine[0]["purpose"] == "محاضرة"
    assert client.get("/api/bookings").status_code == 401


def test_cancel_a_whole_booking(client, teacher_headers, other_headers):
    book(client, teacher_headers, start_hour=9, duration=3)
    url = f"/api/bookings/group/{my_bookings(client, teacher_headers)[0]['group_id']}"
    assert client.delete(url, headers=other_headers).status_code == 404  # not theirs
    assert client.delete(url, headers=teacher_headers).get_json()["cancelled_hours"] == 3
    assert client.delete(url, headers=teacher_headers).status_code == 404
    assert my_bookings(client, teacher_headers) == []


def test_cancelling_a_running_booking_keeps_the_hours_that_passed(app, client, teacher_headers):
    book(client, teacher_headers, date=MONDAY, start_hour=10, duration=3)
    group_id = my_bookings(client, teacher_headers)[0]["group_id"]
    app.config["FIXED_NOW"] = app.config["FIXED_NOW"].replace(hour=11)
    assert client.delete(f"/api/bookings/group/{group_id}", headers=teacher_headers).get_json()["cancelled_hours"] == 2
    assert slot(schedule(client, teacher_headers), MONDAY, 10)["booking"]["is_mine"] is True


# --- Cancelling bookings ----------------------------------------------------
def _other_teacher_headers(app, client):
    db = connect(app.config["DATABASE_PATH"])
    db.execute(
        "INSERT INTO users (name, email, password_hash, university_id, role) VALUES (?, ?, ?, ?, 'teacher')",
        ("Other", "other@demo.local", generate_password_hash("pw"), "2000000002"),
    )
    db.commit()
    db.close()
    token = client.post("/api/auth/login", json={"email": "other@demo.local", "password": "pw"}).get_json()["token"]
    return {"Authorization": f"Bearer {token}"}


def test_owner_can_cancel(client, teacher_headers):
    booking_id = book(client, teacher_headers).get_json()["booking_ids"][0]
    assert client.delete(f"/api/bookings/{booking_id}", headers=teacher_headers).status_code == 200
    assert slot(schedule(client, teacher_headers), TUESDAY, 9)["status"] == "available"


def test_other_user_cannot_cancel_or_see_purpose(app, client, teacher_headers):
    booking_id = book(client, teacher_headers).get_json()["booking_ids"][0]
    other = _other_teacher_headers(app, client)

    info = slot(schedule(client, other), TUESDAY, 9)["booking"]
    assert info["is_mine"] is False and info["can_cancel"] is False and info["purpose"] is None

    assert client.delete(f"/api/bookings/{booking_id}", headers=other).status_code == 403


def test_cancel_unknown_booking(client, teacher_headers):
    assert client.delete("/api/bookings/12345", headers=teacher_headers).status_code == 404
    assert client.delete(f"/api/bookings/{10**30}", headers=teacher_headers).status_code == 404  # beyond SQLite's integers


def test_weekend_shows_upcoming_week(tmp_path):
    from datetime import datetime

    from classroom_booking import create_app

    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "weekend.db"),
            "SEED_DEMO_BOOKINGS": True,
            "FIXED_NOW": datetime(2026, 3, 7, 12, 0),  # Saturday
        }
    )
    client = app.test_client()
    token = client.post("/api/auth/login", json={"email": "teacher2@demo.local", "password": "teacher123"}).get_json()["token"]
    data = client.get("/api/halls/1204/schedule", headers={"Authorization": f"Bearer {token}"}).get_json()
    assert data["week_start"] == "2026-03-08"
    statuses = {s["status"] for d in data["days"] for s in d["slots"]}
    assert "past" not in statuses and "booked" in statuses  # demo bookings are visible
