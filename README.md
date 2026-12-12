<div align="center">

# 🏛️ University Classroom Booking System

**A web app for browsing, scheduling and booking classrooms at the University of Hafr Al-Batin**

[![Tests](https://github.com/Ammar-Banna/University-Classroom-Booking-System/actions/workflows/tests.yml/badge.svg)](https://github.com/Ammar-Banna/University-Classroom-Booking-System/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3-000000?logo=flask&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white)
![JavaScript](https://img.shields.io/badge/Vanilla_JS-F7DF1E?logo=javascript&logoColor=black)
![RTL](https://img.shields.io/badge/UI-Arabic_RTL-8c321e)
![License](https://img.shields.io/badge/License-All_Rights_Reserved-red)

[العربية](README.ar.md) · [API Reference](docs/API.md) · [Architecture](docs/ARCHITECTURE.md)

<img src="docs/screenshots/room-schedule.png" alt="Weekly schedule of a classroom" width="820">

</div>

---

## ✨ Features

| | Feature | Details |
|---|---|---|
| 🗺️ | **Interactive floor maps** | Clickable rooms drawn over the real ground-floor and first-floor plans |
| 📋 | **Room directory** | 59 rooms grouped by floor and corridor, with their capacity |
| 📅 | **Weekly schedule** | Sunday → Thursday, 08:00–19:00. You can browse the current week and the next 3 |
| ⚡ | **Instant booking** | Book 1–4 consecutive hours with a purpose. Conflicts are rejected atomically |
| ↩️ | **Cancellation** | Owners cancel their own bookings. Admins can cancel any booking |
| 🔐 | **Secure accounts** | Hashed passwords, signed expiring tokens, server-side permission checks |
| 📱 | **Responsive & accessible** | Works on mobile. Keyboard focus styles, a skip link and ARIA tabs |

## 📸 Screenshots

| Home | Floor map |
|---|---|
| <img src="docs/screenshots/home.png" width="420"> | <img src="docs/screenshots/map.png" width="420"> |
| **Room directory** | **Booking form** |
| <img src="docs/screenshots/rooms.png" width="420"> | <img src="docs/screenshots/reservation.png" width="420"> |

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
| 🛡️ Admin | `admin@demo.local` | `admin123` |

> [!WARNING]
> These accounts are for local demos only. Set a strong `SECRET_KEY` and replace the demo users before deploying anywhere.

### 🛠️ Useful commands

```bash
flask --app app init-db             # reset the database (with demo bookings)
flask --app app init-db --no-demo   # reset without sample bookings
pip install -r requirements-dev.txt && pytest -v   # run the test suite
```

## ⚙️ Configuration

You configure everything with environment variables. See [`.env.example`](.env.example) for the full list.

| Variable | Default | Purpose |
|---|---|---|
| `SECRET_KEY` | dev value | Signs login tokens. **Change it in production** |
| `PORT` / `HOST` | `5000` / `127.0.0.1` | Where the server listens |
| `FLASK_DEBUG` | `0` | Turns on auto-reload and the debugger |
| `DATABASE_PATH` | `backend/instance/database.db` | Location of the SQLite file |
| `SEED_DEMO_BOOKINGS` | `1` | Adds sample bookings when the database is created |
| `TOKEN_MAX_AGE` | `28800` | How long a session lasts, in seconds |

The booking rules (opening hours, maximum duration, how many weeks ahead you can book) are in [`backend/classroom_booking/config.py`](backend/classroom_booking/config.py).

## 🧱 Tech stack & structure

```
backend/    Flask REST API + static file server (application factory, blueprint, pytest)
frontend/   Plain HTML / CSS / JavaScript, Arabic right-to-left (RTL), no build step
docs/       API reference, architecture diagrams, screenshots
```

```mermaid
flowchart LR
    B[Browser<br/>HTML · CSS · JS] -- "JSON + Bearer token" --> F[Flask API]
    F --> S[(SQLite)]
    F -. serves static files .-> B
```

Read **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)** for the data model, the booking flow and the design decisions, and **[docs/API.md](docs/API.md)** for every endpoint.

## 🧪 Testing

The suite has **29 tests** covering authentication, permissions, validation, double-booking protection, the week logic and regressions. It runs on every push through GitHub Actions on Python 3.10, 3.12 and 3.13.

```bash
cd backend
pip install -r requirements-dev.txt
pytest -v
```

## 🗺️ Roadmap

- [ ] An admin dashboard to manage rooms and users
- [ ] A "My bookings" page
- [ ] Email notifications for confirmations and cancellations
- [ ] Recurring bookings (every week for a semester)
- [ ] Single sign-on with the university portal

## 👤 Author

**Ammar Banna**: [@Ammar-Banna](https://github.com/Ammar-Banna)

## 📄 License

**© 2025 Ammar Banna. All rights reserved.** This is proprietary software. The source is visible for review and demonstration only, and it may not be used, copied, modified or distributed without the author's written permission. The university name and logos belong to their owners, and this project is not affiliated with the university. See [LICENSE](LICENSE).
