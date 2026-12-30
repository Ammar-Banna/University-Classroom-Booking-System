"""Consistent JSON error responses for the API: ``{"error": "<message>"}``."""
from __future__ import annotations

from flask import Flask, g, jsonify, request
from werkzeug.exceptions import HTTPException, RequestEntityTooLarge

from .i18n import translate as _


class ApiError(Exception):
    def __init__(self, message: str, status: int = 400, headers: dict | None = None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.headers = headers or {}


def _http_message(status: int | None) -> str:
    if status == 404:
        return _("العنوان المطلوب غير موجود")
    if status == 405:
        return _("هذا العنوان لا يدعم العملية المطلوبة")
    return _("تعذّر تنفيذ الطلب")


def register_error_handlers(app: Flask) -> None:
    @app.errorhandler(ApiError)
    def handle_api_error(err: ApiError):
        return jsonify({"error": err.message}), err.status, err.headers

    @app.errorhandler(RequestEntityTooLarge)
    def handle_too_large(err: RequestEntityTooLarge):
        return jsonify({"error": _("حجم الطلب أكبر من المسموح")}), 413

    @app.errorhandler(HTTPException)
    def handle_http_error(err: HTTPException):
        # Keep Flask's default HTML pages for the website, JSON for the API.
        if request.path.startswith("/api/"):
            return jsonify({"error": _http_message(err.code)}), err.code
        return err

    @app.errorhandler(Exception)
    def handle_unexpected(err: Exception):
        if isinstance(err, HTTPException):
            return handle_http_error(err)
        # The traceback goes to the server log; the client never sees internals.
        app.logger.exception("unhandled_error", extra={"fields": {"request_id": g.get("request_id")}})
        return jsonify({"error": _("حدث خطأ غير متوقع في الخادم")}), 500
