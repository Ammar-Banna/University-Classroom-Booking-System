# syntax=docker/dockerfile:1
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DATABASE_PATH=/data/database.db \
    TRUSTED_PROXY_COUNT=1

WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
# Behind a TLS-intercepting corporate proxy, pass its CA certificate as a build
# secret (never stored in the image):
#   docker build --secret id=pip_ca,src=/path/to/proxy-ca.crt .
RUN --mount=type=secret,id=pip_ca,required=false \
    if [ -f /run/secrets/pip_ca ]; then export PIP_CERT=/run/secrets/pip_ca; fi; \
    pip install -r backend/requirements.txt

COPY backend/ backend/
COPY frontend/ frontend/

# Run as an unprivileged user; only /data is writable.
RUN useradd --system --uid 10001 --home /app app \
    && mkdir -p /data /backups \
    && chown app:app /data /backups
USER app
VOLUME ["/data", "/backups"]

WORKDIR /app/backend
EXPOSE 5000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:5000/api/health', timeout=4).status == 200 else 1)"
CMD ["gunicorn", "-c", "gunicorn.conf.py", "wsgi:app"]
