"""Attack-driven tests: each one reproduces an attack and proves it now fails.

Frozen clock: Monday 2026-03-02 10:30 (see conftest.py).
"""
import statistics
import threading
import time

import pytest
from werkzeug.security import generate_password_hash

from classroom_booking import create_app
from classroom_booking.database import connect

from .conftest import FROZEN_NOW

TUESDAY = "2026-03-03"


def make_app(tmp_path, **overrides):
    config = {
        "TESTING": True,
        "SECRET_KEY": "test-secret",
        "DATABASE_PATH": str(tmp_path / "sec.db"),
        "SEED_DEMO_BOOKINGS": False,
        "FIXED_NOW": FROZEN_NOW,
    }
    config.update(overrides)
    return create_app(config)


def login(client, email="teacher@demo.local", password="teacher123", ip="10.0.0.1", **headers):
    return client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
        environ_base={"REMOTE_ADDR": ip},
        headers=headers,
    )


def auth(client, email="teacher@demo.local", password="teacher123"):
    return {"Authorization": f"Bearer {login(client, email, password).get_json()['token']}"}


def add_teacher(app, email, password="pw"):
    db = connect(app.config["DATABASE_PATH"])
    db.execute(
        "INSERT INTO users (name, email, password_hash, university_id, role) VALUES (?, ?, ?, ?, 'teacher')",
        (email, email, generate_password_hash(password), email),
    )
    db.commit()
    db.close()


# ---------------------------------------------------------------------------
# Brute force & account lockout
# ---------------------------------------------------------------------------
def test_password_guessing_is_locked_out(client):
    for _ in range(5):
        assert login(client, password="wrong").status_code == 401
    blocked = login(client, password="wrong")
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 0
    # Even the right password is refused while the lockout lasts.
    assert login(client).status_code == 429


def test_lockout_from_one_ip_does_not_lock_the_owner_elsewhere(client):
    for _ in range(6):
        login(client, password="wrong", ip="203.0.113.66")  # attacker
    assert login(client, ip="10.0.0.1").status_code == 200  # owner on campus


def test_distributed_guessing_is_capped_per_account(tmp_path):
    app = make_app(tmp_path, LOGIN_FAILURES_PER_ACCOUNT=8)
    client = app.test_client()
    for i in range(8):  # 8 different IPs, 1 guess each
        assert login(client, password="wrong", ip=f"198.51.100.{i}").status_code == 401
    assert login(client, password="wrong", ip="198.51.100.200").status_code == 429


def test_parallel_guesses_do_not_slip_past_the_limit(tmp_path):
    """Regression: 33 of 40 simultaneous guesses used to be checked instead of 5."""
    app = make_app(tmp_path)
    statuses = []
    barrier = threading.Barrier(20)

    def guess():
        client = app.test_client()
        barrier.wait()
        statuses.append(login(client, password="wrong").status_code)

    threads = [threading.Thread(target=guess) for _ in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert statuses.count(401) == 5 and statuses.count(429) == 15


def test_one_locked_out_address_cannot_lock_the_account_for_everyone(tmp_path):
    client = make_app(tmp_path, LOGIN_FAILURES_PER_ACCOUNT=8).test_client()
    for _ in range(30):
        login(client, password="wrong", ip="203.0.113.66")
    assert login(client, ip="10.0.0.1").status_code == 200


def test_successful_logins_do_not_use_up_the_account_limit(tmp_path):
    client = make_app(tmp_path, LOGIN_FAILURES_PER_ACCOUNT=3).test_client()
    assert [login(client, ip=f"10.0.1.{i}").status_code for i in range(6)] == [200] * 6


def test_successful_login_resets_failures(client):
    for _ in range(4):
        login(client, password="wrong")
    assert login(client).status_code == 200
    for _ in range(4):
        assert login(client, password="wrong").status_code == 401  # counter started again


def test_per_ip_login_limit(tmp_path):
    app = make_app(tmp_path, LOGIN_LIMIT_PER_IP=3)
    client = app.test_client()
    for _ in range(3):
        assert login(client, ip="192.0.2.9").status_code == 200
    assert login(client, ip="192.0.2.9").status_code == 429
    assert login(client, ip="192.0.2.10").status_code == 200


def test_spoofed_forwarded_for_does_not_reset_limits(tmp_path):
    """Without a trusted proxy, X-Forwarded-For is ignored entirely."""
    app = make_app(tmp_path, LOGIN_LIMIT_PER_IP=3, TRUSTED_PROXY_COUNT=0)
    client = app.test_client()
    for i in range(3):
        login(client, ip="192.0.2.9", **{"X-Forwarded-For": f"1.2.3.{i}"})
    assert login(client, ip="192.0.2.9", **{"X-Forwarded-For": "9.9.9.9"}).status_code == 429


def test_behind_one_trusted_proxy_only_the_proxy_supplied_ip_counts(tmp_path):
    """Caddy appends the real client IP; anything the client added before it is ignored."""
    app = make_app(tmp_path, LOGIN_LIMIT_PER_IP=3, TRUSTED_PROXY_COUNT=1)
    client = app.test_client()
    for i in range(3):
        login(client, ip="172.18.0.2", **{"X-Forwarded-For": f"6.6.6.{i}, 203.0.113.5"})
    assert login(client, ip="172.18.0.2", **{"X-Forwarded-For": "7.7.7.7, 203.0.113.5"}).status_code == 429
    assert login(client, ip="172.18.0.2", **{"X-Forwarded-For": "203.0.113.6"}).status_code == 200


# ---------------------------------------------------------------------------
# Account enumeration by timing
# ---------------------------------------------------------------------------
def test_login_time_does_not_reveal_whether_an_account_exists(tmp_path):
    app = make_app(tmp_path, RATE_LIMIT_ENABLED=False)
    client = app.test_client()

    def median_ms(email):
        samples = []
        for _ in range(7):
            start = time.perf_counter()
            login(client, email=email, password="wrong")
            samples.append(time.perf_counter() - start)
        return statistics.median(samples) * 1000

    known, unknown = median_ms("teacher@demo.local"), median_ms("nobody@example.com")
    # Before the fix: ~63 ms vs ~1 ms. Now both run one password hash.
    assert unknown > known * 0.6, (known, unknown)


# ---------------------------------------------------------------------------
# Tokens
# ---------------------------------------------------------------------------
def test_logout_revokes_the_token(client):
    headers = auth(client)
    assert client.get("/api/auth/me", headers=headers).status_code == 200
    assert client.post("/api/auth/logout", headers=headers).status_code == 200
    assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_token_signed_with_another_key_is_rejected(tmp_path):
    from itsdangerous import URLSafeTimedSerializer

    app = make_app(tmp_path)
    forged = URLSafeTimedSerializer("guessed-key", salt="classroom-booking-auth").dumps({"uid": 2, "v": 0})
    response = app.test_client().get("/api/auth/me", headers={"Authorization": f"Bearer {forged}"})
    assert response.status_code == 401


def test_secret_key_is_generated_once_and_reused(tmp_path):
    first = make_app(tmp_path, SECRET_KEY=None)
    second = make_app(tmp_path, SECRET_KEY=None)
    key = first.config["SECRET_KEY"]
    assert len(key) == 64 and key == second.config["SECRET_KEY"]
    assert (tmp_path / "secret_key").stat().st_mode & 0o077 == 0  # owner-only file
    # Tokens survive a restart (new process, same key file).
    token = login(first.test_client()).get_json()["token"]
    assert second.test_client().get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 200


# ---------------------------------------------------------------------------
# Abuse: oversized bodies, write floods, hoarding
# ---------------------------------------------------------------------------
def test_oversized_body_is_rejected_before_parsing(client, teacher_headers):
    response = client.post(
        "/api/bookings",
        data='{"purpose": "' + "x" * 100_000 + '"}',
        content_type="application/json",
        headers=teacher_headers,
    )
    assert response.status_code == 413
    assert "error" in response.get_json()


def test_write_flood_is_rate_limited(tmp_path):
    app = make_app(tmp_path, WRITE_LIMIT_PER_USER_PER_MINUTE=3)
    client = app.test_client()
    headers = auth(client)
    codes = [
        client.post("/api/bookings", headers=headers, json={
            "hall_id": "1204", "date": TUESDAY, "start_hour": 8 + i, "duration": 1, "purpose": "x"}).status_code
        for i in range(4)
    ]
    assert codes == [201, 201, 201, 429]


def test_quota_stops_one_account_from_hoarding_halls(client, teacher_headers, other_headers):
    for i in range(5):  # 5 × 4h = 20h = the default quota
        response = client.post("/api/bookings", headers=teacher_headers, json={
            "hall_id": f"120{2 * (i % 4) + 2}" if i < 4 else "1210",
            "date": TUESDAY, "start_hour": 8, "duration": 4, "purpose": "x"})
        assert response.status_code == 201, response.get_json()
    over = client.post("/api/bookings", headers=teacher_headers, json={
        "hall_id": "1211", "date": TUESDAY, "start_hour": 8, "duration": 1, "purpose": "x"})
    assert over.status_code == 409 and "الحد الأقصى" in over.get_json()["error"]

    quota = client.get("/api/auth/me", headers=teacher_headers).get_json()["booking_quota"]
    assert quota == {"used": 20, "limit": 20, "remaining": 0}
    # The quota is per account: a colleague can still book.
    assert client.post("/api/bookings", headers=other_headers, json={
        "hall_id": "1211", "date": TUESDAY, "start_hour": 8, "duration": 4, "purpose": "x"}).status_code == 201
    assert client.get("/api/auth/me", headers=other_headers).get_json()["booking_quota"]["remaining"] == 16


def test_quota_cannot_be_bypassed_with_parallel_requests(tmp_path):
    """Race: 12 simultaneous 3-hour requests (36 h) from ONE user, quota 20 h."""
    app = make_app(tmp_path, RATE_LIMIT_ENABLED=False)
    headers = auth(app.test_client())
    halls = ["1202", "1204", "1206", "1208", "1210", "1211", "1212", "1213", "1214", "1215", "1216", "1220"]
    results = [None] * len(halls)
    barrier = threading.Barrier(len(halls))

    def worker(i):
        client = app.test_client()
        barrier.wait()
        results[i] = client.post("/api/bookings", headers=headers, json={
            "hall_id": halls[i], "date": TUESDAY, "start_hour": 9, "duration": 3, "purpose": "race"}).status_code

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(len(halls))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results.count(201) == 6  # 6 × 3 = 18 ≤ 20 < 21
    assert set(results) == {201, 409}
    used = app.test_client().get("/api/auth/me", headers=headers).get_json()["booking_quota"]["used"]
    assert used == 18


def test_same_slot_race_has_exactly_one_winner(tmp_path):
    app = make_app(tmp_path, RATE_LIMIT_ENABLED=False)
    for i in range(30):
        add_teacher(app, f"racer{i}@demo.local")
    tokens = [auth(app.test_client(), f"racer{i}@demo.local", "pw") for i in range(30)]
    results = [None] * 30
    barrier = threading.Barrier(30)

    def worker(i):
        client = app.test_client()
        barrier.wait()
        results[i] = client.post("/api/bookings", headers=tokens[i], json={
            "hall_id": "1204", "date": TUESDAY, "start_hour": 11, "duration": 2, "purpose": "race"}).status_code

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(30)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results.count(201) == 1 and results.count(409) == 29


def test_double_cancel_is_idempotent(client, teacher_headers):
    booking_id = client.post("/api/bookings", headers=teacher_headers, json={
        "hall_id": "1204", "date": TUESDAY, "start_hour": 9, "duration": 1, "purpose": "x"}).get_json()["booking_ids"][0]
    assert client.delete(f"/api/bookings/{booking_id}", headers=teacher_headers).status_code == 200
    assert client.delete(f"/api/bookings/{booking_id}", headers=teacher_headers).status_code == 404


def _make_admin(app, email):
    """Simulate an administrator left over in a database from an older version."""
    db = connect(app.config["DATABASE_PATH"])
    db.execute("UPDATE users SET role = 'admin' WHERE email = ?", (email,))
    db.commit()
    db.close()


def test_retired_admin_account_cannot_sign_in(app, client):
    add_teacher(app, "admin@demo.local")
    _make_admin(app, "admin@demo.local")
    for email in ("admin@demo.local", "ADMIN@demo.local"):
        response = client.post("/api/auth/login", json={"email": email, "password": "pw"})
        assert response.status_code == 401
    # A token issued before the upgrade stops working too.
    with app.app_context():
        from classroom_booking.auth import issue_token
        from classroom_booking.database import get_db

        token = issue_token(get_db().execute("SELECT * FROM users WHERE email = 'admin@demo.local'").fetchone())
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_legacy_admin_is_an_ordinary_teacher(app, client):
    add_teacher(app, "boss@demo.local")
    _make_admin(app, "boss@demo.local")
    me = client.get("/api/auth/me", headers=auth(client, "boss@demo.local", "pw")).get_json()
    assert me["user"]["role"] == "teacher" and me["booking_quota"]["limit"] == 20


# ---------------------------------------------------------------------------
# Authorization matrix (the API-level equivalent of row-level security)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "actor, can_cancel_teachers_booking, sees_purpose",
    [("anonymous", None, None), ("teacher", True, True), ("other", False, False), ("legacy_admin", False, False)],
)
def test_role_matrix(app, client, actor, can_cancel_teachers_booking, sees_purpose):
    teacher = auth(client)
    booking_id = client.post("/api/bookings", headers=teacher, json={
        "hall_id": "1204", "date": TUESDAY, "start_hour": 9, "duration": 1, "purpose": "سري"}).get_json()["booking_ids"][0]
    add_teacher(app, "other@demo.local")
    add_teacher(app, "boss@demo.local")
    _make_admin(app, "boss@demo.local")
    headers = {
        "anonymous": {},
        "teacher": teacher,
        "other": auth(client, "other@demo.local", "pw"),
        "legacy_admin": auth(client, "boss@demo.local", "pw"),
    }[actor]

    schedule = client.get("/api/halls/1204/schedule", headers=headers)
    if actor == "anonymous":
        assert schedule.status_code == 401
        assert client.delete(f"/api/bookings/{booking_id}").status_code == 401
        assert client.post("/api/bookings", json={}).status_code == 401
        return
    slot = next(s for d in schedule.get_json()["days"] if d["date"] == TUESDAY for s in d["slots"] if s["hour"] == 9)
    assert (slot["booking"]["purpose"] == "سري") is sees_purpose
    expected = 200 if can_cancel_teachers_booking else 403
    assert client.delete(f"/api/bookings/{booking_id}", headers=headers).status_code == expected


def test_user_id_in_body_cannot_book_for_someone_else(app, client):
    add_teacher(app, "victim@demo.local")
    attacker = auth(client)
    client.post("/api/bookings", headers=attacker, json={
        "hall_id": "1204", "date": TUESDAY, "start_hour": 9, "duration": 1, "purpose": "x", "user_id": 999, "userId": 999})
    victim = auth(client, "victim@demo.local", "pw")
    slot = next(s for d in client.get("/api/halls/1204/schedule", headers=victim).get_json()["days"]
                if d["date"] == TUESDAY for s in d["slots"] if s["hour"] == 9)
    assert slot["booking"]["user_name"] == "د. أحمد العتيبي"  # booked as the signed-in user, not 999


# ---------------------------------------------------------------------------
# HTTP hardening
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("path", ["/", "/rooms.html", "/api/health", "/api/halls"])
def test_security_headers_everywhere(client, path):
    headers = client.get(path).headers
    csp = headers["Content-Security-Policy"]
    assert "default-src 'self'" in csp and "frame-ancestors 'none'" in csp and "script-src 'self'" in csp
    assert "unsafe-inline" not in csp.split("script-src")[1].split(";")[0]
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["X-Frame-Options"] == "DENY"
    assert headers["X-Request-ID"]


def test_path_traversal_is_blocked(client):
    for path in ["/../backend/classroom_booking/config.py", "/%2e%2e/backend/app.py", "/..%2f..%2fetc/passwd"]:
        assert client.get(path).status_code in (400, 404)


def test_errors_do_not_leak_internals(client, teacher_headers):
    body = client.post("/api/bookings", headers=teacher_headers, json={"hall_id": {"$ne": 1}}).get_data(as_text=True)
    assert "Traceback" not in body and "sqlite" not in body.lower()


def test_logs_never_contain_passwords_or_tokens(client, caplog):
    caplog.set_level("INFO")
    response = login(client, password="teacher123")
    token = response.get_json()["token"]
    client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    login(client, password="Wr0ng-Secret!")
    assert "teacher123" not in caplog.text and "Wr0ng-Secret!" not in caplog.text and token not in caplog.text


def test_frontend_loads_nothing_from_third_parties():
    """Pages must only reference local assets (privacy + the strict CSP)."""
    import re
    from pathlib import Path

    frontend = Path(__file__).resolve().parents[2] / "frontend"
    pattern = re.compile(r"""(?:src|href)\s*=\s*["']\s*(?:https?:)?//|url\(\s*["']?\s*(?:https?:)?//|@import\s+["']?(?:https?:)?//""", re.I)
    offenders = []
    for path in list(frontend.glob("*.html")) + list(frontend.glob("js/*.js")) + list(frontend.glob("css/*.css")):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if pattern.search(line):
                offenders.append(f"{path.name}:{number}")
    assert offenders == []
