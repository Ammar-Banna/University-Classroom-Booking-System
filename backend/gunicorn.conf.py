"""Gunicorn settings for production (all overridable by environment variables)."""
import multiprocessing
import os

bind = os.environ.get("GUNICORN_BIND", "0.0.0.0:5000")

# Password hashing is CPU-bound, so use real processes (one per core, capped).
workers = int(os.environ.get("WEB_CONCURRENCY") or min(multiprocessing.cpu_count() * 2 + 1, 8))
threads = int(os.environ.get("GUNICORN_THREADS") or 4)
worker_class = "gthread"

# Load the app once in the master: the database and the secret key are created
# a single time before the workers fork.
preload_app = True

# A request may never hold a worker for more than 30 s.
timeout = 30
graceful_timeout = 30
keepalive = 5

# Recycle workers periodically to bound memory growth.
max_requests = 2000
max_requests_jitter = 200

# Reject absurd request lines / headers early.
limit_request_line = 4094
limit_request_fields = 50
limit_request_field_size = 8190

# The app writes one structured JSON line per request, so Gunicorn's own
# access log is off; errors still go to stderr.
accesslog = None
errorlog = "-"
loglevel = os.environ.get("GUNICORN_LOG_LEVEL", "warning")
