"""Application configuration.

Every value can be overridden with an environment variable so the same code
runs unchanged in development, tests and production. See ``.env.example``.
"""
from __future__ import annotations

import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent


def _env_bool(name: str, default: bool) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    value = os.environ.get(name)
    return int(value) if value not in (None, "") else default


def _env_list(name: str, default: list[str]) -> list[str]:
    value = os.environ.get(name)
    if not value:
        return default
    return [item.strip() for item in value.split(",") if item.strip()]


def _on_pythonanywhere() -> bool:
    """PythonAnywhere keeps each site's WSGI file at /var/www/<site>_pythonanywhere_com_wsgi.py."""
    return any(Path("/var/www").glob("*_pythonanywhere_com_wsgi.py"))


class Config:
    # --- Security -----------------------------------------------------------
    # Signs the authentication tokens. When unset, a random key is generated
    # once and stored next to the database (instance/secret_key), so there is
    # never a guessable default key.
    SECRET_KEY = os.environ.get("SECRET_KEY") or None
    # How long a login token stays valid (seconds). Default: 8 hours.
    TOKEN_MAX_AGE = _env_int("TOKEN_MAX_AGE", 8 * 60 * 60)
    # Largest accepted request body. Every legitimate request is < 1 KB.
    MAX_CONTENT_LENGTH = _env_int("MAX_CONTENT_LENGTH", 16 * 1024)
    # Number of reverse proxies in front of the app whose X-Forwarded-* headers
    # are trusted (1 behind Caddy/nginx). 0 = trust none, so clients cannot
    # spoof their IP address to dodge rate limits.
    # PythonAnywhere always puts its load balancer in front, hence its default of 1.
    TRUSTED_PROXY_COUNT = _env_int("TRUSTED_PROXY_COUNT", 1 if _on_pythonanywhere() else 0)

    # Accounts refused at sign-in. Earlier versions seeded this administrator with
    # a published password, so databases created back then still contain it.
    DISABLED_ACCOUNTS = frozenset({"admin@demo.local"})

    # --- Rate limits (fixed windows, shared by all workers via SQLite) -------
    RATE_LIMIT_ENABLED = _env_bool("RATE_LIMIT_ENABLED", True)
    LOGIN_WINDOW_SECONDS = _env_int("LOGIN_WINDOW_SECONDS", 15 * 60)
    # Any login attempt from one IP (generous: a campus shares few public IPs).
    LOGIN_LIMIT_PER_IP = _env_int("LOGIN_LIMIT_PER_IP", 100)
    # Failed passwords for one account from one IP before it is locked out there.
    LOGIN_FAILURES_PER_ACCOUNT_IP = _env_int("LOGIN_FAILURES_PER_ACCOUNT_IP", 5)
    # Failed passwords for one account from all IPs together (distributed guessing).
    LOGIN_FAILURES_PER_ACCOUNT = _env_int("LOGIN_FAILURES_PER_ACCOUNT", 25)
    # Booking / cancelling requests per user per minute.
    WRITE_LIMIT_PER_USER_PER_MINUTE = _env_int("WRITE_LIMIT_PER_USER_PER_MINUTE", 30)

    # --- Storage ------------------------------------------------------------
    DATABASE_PATH = os.environ.get(
        "DATABASE_PATH", str(BACKEND_DIR / "instance" / "database.db")
    )
    # How long a request waits for SQLite's write lock before failing (ms).
    DB_BUSY_TIMEOUT_MS = _env_int("DB_BUSY_TIMEOUT_MS", 15_000)
    # What a newly created database contains besides the halls. The demo accounts
    # have published passwords: turn them off for real use.
    SEED_DEMO_USERS = _env_bool("SEED_DEMO_USERS", True)
    SEED_DEMO_BOOKINGS = _env_bool("SEED_DEMO_BOOKINGS", True)

    # --- Frontend / CORS ----------------------------------------------------
    FRONTEND_DIR = os.environ.get("FRONTEND_DIR", str(PROJECT_ROOT / "frontend"))
    # Only needed when the frontend is served from another origin (e.g. VS Code Live Server).
    CORS_ORIGINS = _env_list(
        "CORS_ORIGINS", ["http://localhost:5500", "http://127.0.0.1:5500"]
    )

    # --- Booking rules ------------------------------------------------------
    FIRST_HOUR = 8          # first bookable slot starts at 08:00
    LAST_HOUR = 19          # last bookable slot ends at 19:00
    MAX_DURATION_HOURS = 4  # a single reservation may span up to 4 consecutive hours
    MAX_WEEKS_AHEAD = 3     # current week + 3 upcoming weeks
    MAX_PURPOSE_LENGTH = 300
    # Upcoming hours one teacher may hold at once.
    # Stops a single account from reserving every hall.
    MAX_FUTURE_HOURS_PER_USER = _env_int("MAX_FUTURE_HOURS_PER_USER", 20)

    # --- Clock --------------------------------------------------------------
    # Hours between UTC and the university. Servers often run on UTC, so the
    # machine's own time zone is never used. Saudi Arabia has no daylight saving.
    UTC_OFFSET_HOURS = _env_int("UTC_OFFSET_HOURS", 3)

    # --- Observability ------------------------------------------------------
    # Requests slower than this are logged as warnings.
    SLOW_REQUEST_MS = _env_int("SLOW_REQUEST_MS", 1000)

    # --- Testing ------------------------------------------------------------
    # Freeze "now" (a datetime) to make time-dependent logic deterministic in tests.
    FIXED_NOW = None
