"""University Classroom Booking System — Flask application factory."""
from __future__ import annotations

from pathlib import Path

from flask import Flask, send_from_directory
from flask_cors import CORS

from . import cli, database, observability, security
from .api import bp as api_bp
from .config import Config
from .errors import register_error_handlers

__version__ = "1.3.0"

# Browser cache lifetime per file type (seconds). HTML is always revalidated
# so a new deploy shows up immediately; assets are revalidated via ETag.
_STATIC_MAX_AGE = {
    ".html": 0,
    ".css": 60 * 60,
    ".js": 60 * 60,
    ".svg": 7 * 24 * 60 * 60,
    ".webp": 7 * 24 * 60 * 60,
    ".png": 7 * 24 * 60 * 60,
    ".woff2": 30 * 24 * 60 * 60,
}


def create_app(overrides: dict | None = None) -> Flask:
    """Build and configure the Flask app.

    ``overrides`` lets tests (or scripts) replace any configuration value.
    """
    app = Flask(__name__, static_folder=None)
    app.config.from_object(Config)
    if overrides:
        app.config.update(overrides)
    app.json.ensure_ascii = False  # return readable Arabic in JSON responses

    security.init_app(app)
    observability.init_app(app)
    CORS(app, resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}})
    register_error_handlers(app)
    database.init_app(app)
    app.register_blueprint(cli.bp)
    app.register_blueprint(api_bp)
    _register_frontend(app)
    return app


def _register_frontend(app: Flask) -> None:
    """Serve the static frontend so the whole system runs from one origin."""
    frontend_dir = Path(app.config["FRONTEND_DIR"])

    def serve(filename: str):
        # send_from_directory rejects paths that escape frontend_dir.
        max_age = _STATIC_MAX_AGE.get(Path(filename).suffix.lower(), 0)
        response = send_from_directory(frontend_dir, filename, max_age=max_age)
        if max_age == 0:
            response.headers["Cache-Control"] = "no-cache"
        return response

    @app.get("/")
    def index():
        return serve("index.html")

    @app.get("/<path:filename>")
    def frontend_file(filename: str):
        return serve(filename)
