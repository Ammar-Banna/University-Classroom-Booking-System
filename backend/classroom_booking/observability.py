"""Structured JSON logs with a request id and timing for every request.

One line per request, e.g.::

    {"ts": "2026-03-02T10:30:00.123Z", "level": "INFO", "event": "request",
     "request_id": "9f…", "method": "POST", "path": "/api/bookings",
     "status": 201, "duration_ms": 12.4, "user_id": 1}

Never logged: request bodies, query strings, passwords, tokens, IP addresses.
"""
from __future__ import annotations

import json
import logging
import re
import sys
import time
import uuid
from datetime import datetime, timezone

from flask import Flask, Response, g, request

_REQUEST_ID = re.compile(r"^[A-Za-z0-9\-]{1,64}$")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "ts": datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "event": record.getMessage(),
        }
        entry.update(getattr(record, "fields", {}))
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False)


def configure_logging(app: Flask) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    app.logger.handlers[:] = [handler]
    app.logger.setLevel(logging.INFO)
    app.logger.propagate = False


def init_app(app: Flask) -> None:
    if not app.config.get("TESTING"):
        configure_logging(app)

    @app.before_request
    def start_timer() -> None:
        incoming = request.headers.get("X-Request-ID", "")
        g.request_id = incoming if _REQUEST_ID.match(incoming) else uuid.uuid4().hex
        g.request_started = time.perf_counter()

    @app.after_request
    def log_request(response: Response) -> Response:
        duration_ms = round((time.perf_counter() - g.get("request_started", time.perf_counter())) * 1000, 1)
        response.headers["X-Request-ID"] = g.get("request_id", "")
        user = g.get("user")
        fields = {
            "request_id": g.get("request_id"),
            "method": request.method,
            "path": request.path,
            "status": response.status_code,
            "duration_ms": duration_ms,
            "user_id": user["id"] if user is not None else None,
        }
        slow = duration_ms >= app.config.get("SLOW_REQUEST_MS", 1000)
        level = logging.ERROR if response.status_code >= 500 else logging.WARNING if slow else logging.INFO
        # Static assets succeed constantly; only log them when something is off.
        if request.path.startswith("/api/") or level > logging.INFO:
            app.logger.log(level, "slow_request" if slow else "request", extra={"fields": fields})
        return response
