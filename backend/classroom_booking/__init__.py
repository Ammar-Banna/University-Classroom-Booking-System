"""University Classroom Booking System — Flask application factory."""
from __future__ import annotations

from pathlib import Path

from flask import Flask, send_from_directory
from flask_cors import CORS

from . import database
from .api import bp as api_bp
from .config import Config
from .errors import register_error_handlers

__version__ = "1.0.0"


def create_app(overrides: dict | None = None) -> Flask:
    """Build and configure the Flask app.

    ``overrides`` lets tests (or scripts) replace any configuration value.
    """
    app = Flask(__name__, static_folder=None)
    app.config.from_object(Config)
    if overrides:
        app.config.update(overrides)
    app.json.ensure_ascii = False  # return readable Arabic in JSON responses

    CORS(app, resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}})
    register_error_handlers(app)
    database.init_app(app)
    app.register_blueprint(api_bp)
    _register_frontend(app)
    return app


def _register_frontend(app: Flask) -> None:
    """Serve the static frontend so the whole system runs from one origin."""
    frontend_dir = Path(app.config["FRONTEND_DIR"])

    @app.get("/")
    def index():
        return send_from_directory(frontend_dir, "index.html")

    @app.get("/<path:filename>")
    def frontend_file(filename: str):
        # send_from_directory rejects paths that escape frontend_dir.
        return send_from_directory(frontend_dir, filename)
