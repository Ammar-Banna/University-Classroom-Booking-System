from datetime import datetime

import pytest

from classroom_booking import create_app

# A Monday at 10:30 — Sunday 2026-03-01 starts the week.
FROZEN_NOW = datetime(2026, 3, 2, 10, 30)


@pytest.fixture
def app(tmp_path):
    return create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret",
            "DATABASE_PATH": str(tmp_path / "test.db"),
            "SEED_DEMO_BOOKINGS": False,
            "FIXED_NOW": FROZEN_NOW,
        }
    )


@pytest.fixture
def client(app):
    return app.test_client()


def _login(client, email, password):
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.get_json()
    return {"Authorization": f"Bearer {response.get_json()['token']}"}


@pytest.fixture
def teacher_headers(client):
    return _login(client, "teacher@demo.local", "teacher123")


@pytest.fixture
def other_headers(client):
    return _login(client, "teacher2@demo.local", "teacher123")
