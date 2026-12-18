"""Production entry point for WSGI servers.

    gunicorn -c gunicorn.conf.py wsgi:app      # Linux / Docker
    waitress-serve --port=5000 wsgi:app        # Windows
"""
from classroom_booking import create_app

app = create_app()
