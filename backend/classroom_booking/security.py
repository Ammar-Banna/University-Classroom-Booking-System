"""HTTP hardening: secret key bootstrap, trusted proxies, security headers."""
from __future__ import annotations

import os
import secrets
import tempfile
import time
from pathlib import Path

from flask import Flask, Response
from werkzeug.middleware.proxy_fix import ProxyFix

# Only our own origin may load scripts, styles, fonts, images and API calls.
# style-src-attr allows the per-room position/shape attributes on the floor maps.
CONTENT_SECURITY_POLICY = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self'",
        "style-src-attr 'unsafe-inline'",
        "img-src 'self' data:",
        "font-src 'self'",
        "connect-src 'self'",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)

SECURITY_HEADERS = {
    "Content-Security-Policy": CONTENT_SECURITY_POLICY,
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "X-Robots-Tag": "noindex, nofollow",  # internal tool: keep it out of search engines
}


def ensure_secret_key(app: Flask) -> None:
    """Use SECRET_KEY from the environment, or a random key generated once and
    kept in ``<database dir>/secret_key``. Never a guessable built-in default."""
    if app.config.get("SECRET_KEY"):
        return
    key_file = Path(app.config["DATABASE_PATH"]).parent / "secret_key"
    app.config["SECRET_KEY"] = _read_or_create_key(key_file)


def _read_or_create_key(key_file: Path) -> str:
    key_file.parent.mkdir(parents=True, exist_ok=True)
    if not key_file.exists():
        fd, tmp = tempfile.mkstemp(dir=key_file.parent, prefix=".secret-")
        try:
            with os.fdopen(fd, "w") as handle:
                handle.write(secrets.token_hex(32))
            os.chmod(tmp, 0o600)
            os.link(tmp, key_file)  # atomic: concurrent workers agree on one key
        except FileExistsError:
            pass
        finally:
            os.remove(tmp)
    for _ in range(50):  # another process may still be finishing the link
        key = key_file.read_text().strip()
        if key:
            return key
        time.sleep(0.01)
    raise RuntimeError(f"secret key file {key_file} is empty")


def init_app(app: Flask) -> None:
    ensure_secret_key(app)

    proxies = app.config.get("TRUSTED_PROXY_COUNT", 0)
    if proxies:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=proxies, x_proto=proxies, x_host=proxies)

    @app.after_request
    def add_security_headers(response: Response) -> Response:
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        return response
