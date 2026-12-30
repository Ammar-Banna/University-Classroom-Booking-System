<div align="center">

# 🏛️ University Classroom Booking System

**A web app for browsing, scheduling and booking classrooms at the University of Hafr Al-Batin**

[![Tests](https://github.com/Ammar-Banna/University-Classroom-Booking-System/actions/workflows/tests.yml/badge.svg)](https://github.com/Ammar-Banna/University-Classroom-Booking-System/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3-000000?logo=flask&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white)
![JavaScript](https://img.shields.io/badge/Vanilla_JS-F7DF1E?logo=javascript&logoColor=black)
![RTL](https://img.shields.io/badge/UI-Arabic_|_English-8c321e)
![License](https://img.shields.io/badge/License-All_Rights_Reserved-red)

### 🌐 [Live demo: ammarmbanna.pythonanywhere.com](https://ammarmbanna.pythonanywhere.com)

[العربية](README.ar.md) · [API Reference](docs/API.md) · [Architecture](docs/ARCHITECTURE.md) · [Production readiness](docs/PRODUCTION-READINESS.md)

<img src="docs/screenshots/room-schedule-en.png" alt="Weekly schedule of a classroom" width="820">

</div>

---

## ✨ Features

| | Feature | Details |
|---|---|---|
| 🗺️ | **Interactive floor maps** | Clickable rooms drawn over the real ground-floor and first-floor plans |
| 📋 | **Room directory** | 59 rooms grouped by floor and corridor, with their capacity |
| 📅 | **Weekly schedule** | Sunday → Thursday, 08:00–19:00. You can browse the current week and the next 3 |
| ⚡ | **Instant booking** | Book 1–4 consecutive hours with a purpose. Conflicts are rejected atomically |
| 🗂️ | **My bookings** | All upcoming bookings on one page. Cancel a whole booking in one step, or a single hour from the schedule |
| 🌐 | **Arabic and English** | One button switches the whole interface, its direction (RTL/LTR) and the server's messages |
| 🔍 | **Search & filters** | Find a room by number or corridor, filter by capacity, jump back to recently viewed rooms |
| 🔐 | **Secure accounts** | Hashed passwords, signed expiring tokens revoked on logout, server-side permission checks |
| 🛡️ | **Abuse protection** | Login lockout and rate limits, per-teacher booking quota, strict security headers (CSP) |
| 🚦 | **Built for peak load** | Load-tested with 600 concurrent users (zero errors). When 200 users race for one slot, exactly one wins |
| 🔒 | **Private by design** | No third-party requests: fonts, icons and images are self-hosted; no trackers |
| ♿ | **Accessible** | WCAG AA contrast, keyboard-friendly tabs and dialogs, labelled slots. axe-core: 0 violations, except the smallest rooms on the phone map (about 21 px; the room list has full-size links) |
| 📱 | **Responsive** | Works on mobile, with a compact schedule, a pinned time column, large touch targets (36 px schedule slots, 44 px main controls) and an offline banner |

## 📸 Screenshots

| Home | Floor map |
|---|---|
| <img src="docs/screenshots/home.png" width="420"> | <img src="docs/screenshots/map.png" width="420"> |
| **Room directory** | **Booking form** |
| <img src="docs/screenshots/rooms.png" width="420"> | <img src="docs/screenshots/reservation.png" width="420"> |

| My bookings |
|---|
| <img src="docs/screenshots/my-bookings.png" width="860"> |

<details>
<summary>📱 Mobile view & login</summary>

| Mobile schedule | Login |
|---|---|
| <img src="docs/screenshots/mobile-schedule.png" width="260"> | <img src="docs/screenshots/login.png" width="420"> |

</details>

## 🚀 Quick start

> **Requirements:** Python 3.10 or later. Nothing else is needed: no Node.js and no database server.

```bash
# 1. Clone
git clone https://github.com/Ammar-Banna/University-Classroom-Booking-System.git
cd University-Classroom-Booking-System/backend

# 2. Create a virtual environment and install the dependencies
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 3. Run
python app.py
```

Open **http://127.0.0.1:5000**. The SQLite database is created and filled with demo data automatically the first time you run the app.

### 🔑 Demo accounts

| Role | Email | Password |
|---|---|---|
| 👨‍🏫 Teacher | `teacher@demo.local` | `teacher123` |
| 👩‍🏫 Another teacher | `teacher2@demo.local` | `teacher123` |

> [!WARNING]
> These accounts are for local demos only. For real use, start without them (`SEED_DEMO_USERS=0` or `init-db --no-demo`), create your own with `create-user`, and set your own `SECRET_KEY`.

### 🛠️ Useful commands

```bash
flask --app app create-user                       # add an account (asks for the details)
flask --app app set-password EMAIL                # change a password and sign the account out
flask --app app list-users                        # list the accounts
flask --app app delete-user EMAIL                 # delete an account and its bookings
flask --app app init-db                           # reset the database (with demo data)
flask --app app init-db --no-demo                 # reset with rooms only: no accounts, no bookings
flask --app app backup-db --dest ../backups       # consistent online backup
flask --app app purge-old-data --days 365         # data-retention clean-up
python -m classroom_booking.restore BACKUP_FILE   # restore (works even if the live DB is corrupt)
pip install -r requirements-dev.txt && pytest -v  # run the test suite
```

## 🐳 Production deployment (Docker)

```bash
cp .env.example .env    # then set SECRET_KEY (required) and SITE_ADDRESS (your domain → automatic HTTPS)
docker compose up -d --build
docker compose --profile monitoring up -d   # optional: Uptime Kuma on 127.0.0.1:3001
```

| Service | Role |
|---|---|
| `caddy` | HTTPS (automatic certificates), compression, HSTS, request-size cap, health checks |
| `app` | Gunicorn (multi-process) running the Flask app as a non-root user; SQLite in WAL mode on the `app-data` volume |
| `backup` | Daily verified backup (14 kept) and data-retention purge |
| `uptime-kuma` | Optional uptime monitoring and alerts |

Copy the `backups` volume off the server regularly. The full checklist, measured limits and known risks are in **[docs/PRODUCTION-READINESS.md](docs/PRODUCTION-READINESS.md)**.

## 🔄 Automatic deployment (PythonAnywhere)

Every merge into `main` runs the tests and then deploys to PythonAnywhere through its API, with no console. The workflow uploads only the changed files, copies the database first, checks `/api/health` and a demo login, and rolls back if a check fails. Setup and troubleshooting (in Arabic): **[deploy/pythonanywhere/README.md](deploy/pythonanywhere/README.md)**.

## ⚙️ Configuration

You configure everything with environment variables. See [`.env.example`](.env.example) for the full list.

| Variable | Default | Purpose |
|---|---|---|
| `SECRET_KEY` | random, generated on first start | Signs login tokens. Saved next to the database when unset; Docker Compose requires you to set it |
| `PORT` / `HOST` | `5000` / `127.0.0.1` | Where the server listens |
| `FLASK_DEBUG` | `0` | Turns on auto-reload and the debugger |
| `DATABASE_PATH` | `backend/instance/database.db` | Location of the SQLite file |
| `SEED_DEMO_USERS` | `1` (Docker: `0`) | Adds the two demo accounts when the database is created |
| `SEED_DEMO_BOOKINGS` | `1` (Docker: `0`) | Adds sample bookings when the database is created |
| `UTC_OFFSET_HOURS` | `3` | Local time of the university, whatever the server's time zone |
| `TOKEN_MAX_AGE` | `28800` | How long a session lasts, in seconds |
| `MAX_FUTURE_HOURS_PER_USER` | `20` | Upcoming booked hours a teacher may hold |
| `TRUSTED_PROXY_COUNT` | `0` (Docker and PythonAnywhere: `1`) | Reverse proxies whose `X-Forwarded-For` is trusted |
| `LOGIN_*`, `WRITE_LIMIT_*` | see `.env.example` | Brute-force lockout and rate limits |

The booking rules (opening hours, maximum duration, how many weeks ahead you can book) are in [`backend/classroom_booking/config.py`](backend/classroom_booking/config.py), and the frontend reads them from `GET /api/config`.

## 🧱 Tech stack & structure

```
backend/    Flask REST API + static file server (application factory, blueprint, pytest)
frontend/   Plain HTML / CSS / JavaScript, Arabic (RTL) and English (LTR), no build step
deploy/     Caddyfile (HTTPS reverse proxy) and the PythonAnywhere deployment guide
loadtest/   Locust scenarios + "worst day" contention script
tools/      Asset generators (icon subset, CSS/JS cache-busting stamps)
docs/       API reference, architecture, production readiness, screenshots
```

```mermaid
flowchart LR
    B[Browser<br/>HTML · CSS · JS] -- "JSON + Bearer token" --> F[Flask API]
    F --> S[(SQLite)]
    F -. serves static files .-> B
```

Read **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)** for the data model, the booking flow and the design decisions, and **[docs/API.md](docs/API.md)** for every endpoint.

## 🧪 Testing

The suite has **113 tests**. They cover authentication, account management, permissions, validation, double-booking and quota races (with real threads), brute-force lockout, token revocation, security headers, migrations, backup and restore, asset stamps, translations, and the week logic. CI runs them on Python 3.10, 3.12 and 3.13, and also builds and smoke-tests the Docker image.

> [!IMPORTANT]
> After editing any file in `frontend/css` or `frontend/js`, run `python tools/stamp_assets.py` from the project root. It updates the `?v=` stamps that make browsers fetch the new version. The tests fail if a stamp is out of date.
>
> New text needs an English version: add it to `frontend/js/i18n.js` (pages) or `backend/classroom_booking/i18n.py` (API). The tests fail if one is missing.

Load tests live in [`loadtest/`](loadtest/) (`pip install -r loadtest/requirements.txt`).

```bash
cd backend
pip install -r requirements-dev.txt
pytest -v
```

## 🗺️ Roadmap

- [ ] Email notifications for confirmations and cancellations
- [ ] Recurring bookings (every week for a semester)
- [ ] Single sign-on with the university portal

## 👤 Author

**Ammar Banna**: [@Ammar-Banna](https://github.com/Ammar-Banna)

## 📄 License

**© 2025 Ammar Banna. All rights reserved.** This is proprietary software. The source is visible for review and demonstration only, and it may not be used, copied, modified or distributed without the author's written permission. The university name belongs to its owner, and this project is not affiliated with the university. See [LICENSE](LICENSE).
