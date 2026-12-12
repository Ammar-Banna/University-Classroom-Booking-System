"""Application configuration.

Every value can be overridden with an environment variable so the same code
runs unchanged in development, tests and production.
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


def _env_list(name: str, default: list[str]) -> list[str]:
    value = os.environ.get(name)
    if not value:
        return default
    return [item.strip() for item in value.split(",") if item.strip()]


class Config:
    # --- Security -----------------------------------------------------------
    # Signs the authentication tokens. ALWAYS override it in production.
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-insecure-secret-key")
    # How long a login token stays valid (seconds). Default: 8 hours.
    TOKEN_MAX_AGE = int(os.environ.get("TOKEN_MAX_AGE", 8 * 60 * 60))

    # --- Storage ------------------------------------------------------------
    DATABASE_PATH = os.environ.get(
        "DATABASE_PATH", str(BACKEND_DIR / "instance" / "database.db")
    )
    # Insert a few sample bookings when the database is created for the first time.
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

    # --- Testing ------------------------------------------------------------
    # Freeze "now" (a datetime) to make time-dependent logic deterministic in tests.
    FIXED_NOW = None
