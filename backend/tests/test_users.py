"""Account management commands, and what a new database starts with."""
from contextlib import closing

import pytest

from classroom_booking import create_app
from classroom_booking.database import connect

from .conftest import FROZEN_NOW


@pytest.fixture
def run(app):
    def _run(*args, **kwargs):
        return app.test_cli_runner().invoke(args=list(args), **kwargs)

    return _run


def _login(client, email, password):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def _create(run, email="new@uni.test", password="long-enough", university_id="42"):
    return run("create-user", "--name", "د. جديد", "--email", email,
               "--university-id", university_id, "--password", password)


def test_create_user_can_sign_in(run, client):
    assert _create(run).exit_code == 0
    assert _login(client, "new@uni.test", "long-enough").status_code == 200
    assert "new@uni.test" in run("list-users").output


@pytest.mark.parametrize("overrides", [
    {"email": "TEACHER@demo.local"},      # email taken (any letter case)
    {"university_id": "1000000001"},      # ID taken
    {"password": "short"},
    {"email": "not-an-email"},
])
def test_create_user_refuses_bad_input(run, overrides):
    result = _create(run, **overrides)
    assert result.exit_code == 1 and "Error:" in result.output
    assert len(run("list-users").output.splitlines()) == 2  # only the demo accounts


def test_set_password_signs_out_everywhere(run, client, teacher_headers):
    assert run("set-password", "teacher@demo.local", input="new-password\nnew-password\n").exit_code == 0
    assert client.get("/api/auth/me", headers=teacher_headers).status_code == 401
    assert _login(client, "teacher@demo.local", "teacher123").status_code == 401
    assert _login(client, "teacher@demo.local", "new-password").status_code == 200


def test_delete_user_removes_the_bookings_too(run, app, client, teacher_headers):
    client.post("/api/bookings", headers=teacher_headers, json={
        "hall_id": "1204", "date": "2026-03-03", "start_hour": 9, "duration": 2, "purpose": "x"})
    assert run("delete-user", "teacher@demo.local", input="n\n").exit_code == 1  # asks first
    assert run("delete-user", "teacher@demo.local", "--yes").exit_code == 0
    assert run("delete-user", "teacher@demo.local", "--yes").exit_code == 1  # already gone
    with closing(connect(app.config["DATABASE_PATH"])) as db:
        assert db.execute("SELECT COUNT(*) FROM bookings").fetchone()[0] == 0


def test_no_demo_leaves_no_account_with_a_published_password(run):
    assert run("init-db", "--no-demo").exit_code == 0
    assert run("list-users").output == ""


def test_seed_demo_users_can_be_turned_off(tmp_path):
    app = create_app({"TESTING": True, "SECRET_KEY": "k", "DATABASE_PATH": str(tmp_path / "real.db"),
                      "SEED_DEMO_USERS": False, "FIXED_NOW": FROZEN_NOW})
    assert app.test_cli_runner().invoke(args=["list-users"]).output == ""


def test_backup_and_purge_commands(run, tmp_path):
    result = run("backup-db", "--dest", str(tmp_path / "out"))
    assert result.exit_code == 0 and len(list((tmp_path / "out").glob("database-*.db"))) == 1
    assert "Deleted" in run("purge-old-data").output
