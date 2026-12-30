"""REST API, mounted under ``/api``. See ``docs/API.md``.

One module per subject; importing them registers their routes on ``bp``.
"""
from __future__ import annotations

from flask import Blueprint

bp = Blueprint("api", __name__, url_prefix="/api")

from . import accounts, bookings, halls, system  # noqa: E402,F401  (after bp: the modules use it)
