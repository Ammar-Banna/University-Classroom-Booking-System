"""Operational behaviour: migrations, backups/restore, retention, caching, concurrency setup."""
import sqlite3
import threading
from contextlib import closing

import pytest
from werkzeug.security import generate_password_hash

from classroom_booking import create_app, restore
from classroom_booking.database import SCHEMA_VERSION, connect, create_db_if_missing
from classroom_booking.maintenance import backup_db, purge_old_data, restore_db

from .conftest import FROZEN_NOW

# The schema shipped in v1.0.0 (before migrations existed).
V0_SCHEMA = """
CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE, password_hash TEXT NOT NULL,
    university_id TEXT NOT NULL UNIQUE, role TEXT NOT NULL CHECK (role IN ('teacher', 'admin')));
CREATE TABLE halls (id TEXT PRIMARY KEY, capacity INTEGER NOT NULL CHECK (capacity > 0),
    corridor INTEGER NOT NULL, floor TEXT NOT NULL CHECK (floor IN ('G', 'F1')));
CREATE TABLE bookings (id INTEGER PRIMARY KEY AUTOINCREMENT, group_id TEXT NOT NULL,
    hall_id TEXT NOT NULL REFERENCES halls (id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    date TEXT NOT NULL, start_time TEXT NOT NULL, end_time TEXT NOT NULL, purpose TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'approved', created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (hall_id, date, start_time));
CREATE INDEX idx_bookings_hall_date ON bookings (hall_id, date);
CREATE INDEX idx_bookings_user ON bookings (user_id);
CREATE TABLE logs (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER REFERENCES users (id) ON DELETE SET NULL,
    action TEXT NOT NULL, timestamp TEXT NOT NULL DEFAULT (datetime('now')));
"""


def _count(path, table):
    with closing(connect(str(path))) as db:
        return db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def _config(path, **extra):
    config = {"TESTING": True, "SECRET_KEY": "k", "DATABASE_PATH": str(path),
              "SEED_DEMO_BOOKINGS": False, "FIXED_NOW": FROZEN_NOW}
    config.update(extra)
    return config


def test_existing_v1_0_database_is_upgraded_in_place(tmp_path):
    path = tmp_path / "old.db"
    db = sqlite3.connect(path)
    db.executescript(V0_SCHEMA)
    db.execute("INSERT INTO halls VALUES ('1204', 50, 1200, 'F1')")
    db.execute("INSERT INTO users (name, email, password_hash, university_id, role) VALUES (?,?,?,?,?)",
               ("Old", "old@demo.local", generate_password_hash("pw"), "1", "teacher"))
    db.execute("INSERT INTO bookings (group_id, hall_id, user_id, date, start_time, end_time, purpose)"
               " VALUES ('g', '1204', 1, '2026-03-03', '09:00', '10:00', 'kept')")
    db.commit()
    db.close()

    app = create_app(_config(path))
    client = app.test_client()
    token = client.post("/api/auth/login", json={"email": "old@demo.local", "password": "pw"}).get_json()["token"]
    schedule = client.get("/api/halls/1204/schedule", headers={"Authorization": f"Bearer {token}"}).get_json()
    slot = next(s for d in schedule["days"] if d["date"] == "2026-03-03" for s in d["slots"] if s["hour"] == 9)
    assert slot["booking"]["purpose"] == "kept"  # data preserved

    check = connect(str(path))
    assert check.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
    indexes = {row["name"] for row in check.execute("PRAGMA index_list(bookings)")}
    assert "idx_bookings_user_date" in indexes and "idx_bookings_user" not in indexes
    check.close()
    create_app(_config(path))  # running migrations again is a no-op


def test_parallel_first_start_creates_one_consistent_database(tmp_path):
    """Several Gunicorn workers booting at once must not corrupt or double-seed."""
    path = str(tmp_path / "fresh.db")
    results = []
    barrier = threading.Barrier(6)

    def boot():
        barrier.wait()
        results.append(create_db_if_missing(path, demo_users=True, demo_bookings=False))

    threads = [threading.Thread(target=boot) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results.count(True) == 1
    db = connect(path)
    assert db.execute("SELECT COUNT(*) FROM halls").fetchone()[0] == 59
    assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    db.close()
    assert not list(tmp_path.glob(".init-*"))  # no temp files left behind


def test_backup_and_restore_round_trip(tmp_path, app, client, teacher_headers):
    db_path = app.config["DATABASE_PATH"]
    client.post("/api/bookings", headers=teacher_headers, json={
        "hall_id": "1204", "date": "2026-03-03", "start_hour": 9, "duration": 2, "purpose": "before backup"})
    backup = backup_db(db_path, str(tmp_path / "backups"))

    # Disaster: the data is wiped after the backup.
    db = connect(db_path)
    db.execute("DELETE FROM bookings")
    db.commit()
    db.close()

    restore_db(str(backup), db_path)
    db = connect(db_path)
    assert db.execute("SELECT COUNT(*) FROM bookings WHERE purpose = 'before backup'").fetchone()[0] == 2
    db.close()


def test_backup_rotation_keeps_newest(tmp_path, app):
    dest = tmp_path / "rot"
    dest.mkdir()
    for i in range(5):
        (dest / f"database-2026010{i}-000000.db").write_bytes(b"")
    backup_db(app.config["DATABASE_PATH"], str(dest), keep=3)
    names = sorted(p.name for p in dest.glob("database-*.db"))
    assert len(names) == 3 and names[0] == "database-20260103-000000.db"


@pytest.mark.parametrize("content", [b"not a database" * 100, b""], ids=["corrupt", "empty"])
def test_restore_refuses_a_bad_backup_and_keeps_the_live_data(tmp_path, app, content):
    live = app.config["DATABASE_PATH"]
    bad = tmp_path / "bad.db"
    bad.write_bytes(content)
    with pytest.raises((RuntimeError, sqlite3.DatabaseError)):
        restore_db(str(bad), live)
    assert restore.main([str(bad), "--database", live, "--yes"]) == 1  # the command says no as well
    assert _count(live, "halls") == 59


def test_restore_refuses_the_live_database_as_its_own_backup(app):
    live = app.config["DATABASE_PATH"]
    with pytest.raises(RuntimeError, match="same file"):
        restore_db(live, live)
    assert _count(live, "halls") == 59


def test_purge_old_data(app):
    db = connect(app.config["DATABASE_PATH"])
    db.execute("INSERT INTO bookings (group_id, hall_id, user_id, date, start_time, end_time, purpose)"
               " VALUES ('g', '1204', 1, '2020-01-05', '09:00', '10:00', 'ancient')")
    db.commit()
    db.close()
    assert purge_old_data(app.config["DATABASE_PATH"], days=365, current=FROZEN_NOW)["bookings"] == 1


def test_halls_list_supports_conditional_requests(client):
    first = client.get("/api/halls")
    assert "max-age=300" in first.headers["Cache-Control"]
    again = client.get("/api/halls", headers={"If-None-Match": first.headers["ETag"]})
    assert again.status_code == 304 and again.data == b""


def test_static_cache_policy(client):
    assert client.get("/").headers["Cache-Control"] == "no-cache"
    assert "max-age=3600" in client.get("/css/style.css").headers["Cache-Control"]
    assert "no-store" in client.get("/api/auth/me").headers.get("Cache-Control", "no-store")


def test_public_config_matches_backend_rules(client, app):
    config = client.get("/api/config").get_json()
    assert config["last_hour"] == app.config["LAST_HOUR"]
    assert config["max_duration_hours"] == app.config["MAX_DURATION_HOURS"]


def test_health_reports_database_failure(tmp_path):
    app = create_app(_config(tmp_path / "h.db"))
    app.config["DATABASE_PATH"] = str(tmp_path / "missing-dir" / "nope.db")
    response = app.test_client().get("/api/health")
    assert response.status_code == 503 and response.get_json()["database"] == "unavailable"


def test_restore_tool_works_when_live_database_is_corrupt(tmp_path, app):
    """The restore CLI must not need a working app/database to run."""
    backup = backup_db(app.config["DATABASE_PATH"], str(tmp_path / "b"))
    live = tmp_path / "live.db"
    live.write_bytes(b"\x00garbage" * 1000)  # corrupt
    assert restore.main([str(backup), "--database", str(live), "--yes"]) == 0
    db = connect(str(live))
    assert db.execute("SELECT COUNT(*) FROM halls").fetchone()[0] == 59
    db.close()
