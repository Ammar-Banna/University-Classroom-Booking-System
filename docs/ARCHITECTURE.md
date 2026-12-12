# Architecture

## Overview

```mermaid
flowchart LR
    subgraph Browser
        P[HTML pages<br/>RTL · Arabic] --> JS[Vanilla JS<br/>api.js · common.js · page scripts]
    end
    JS -- "fetch /api/* (JSON + Bearer token)" --> API
    subgraph Flask["Flask app (backend/)"]
        API[api.py<br/>REST blueprint] --> AUTH[auth.py<br/>signed tokens]
        API --> SCHED[scheduling.py<br/>pure date logic]
        API --> DB[(SQLite<br/>instance/database.db)]
        STATIC[Static file server] -. serves .-> P
    end
```

The Flask server serves the **frontend** and the **API** from the same origin, so the system needs nothing beyond `python app.py`.

## Repository layout

```
.
├── backend/
│   ├── app.py                    # Entry point (python app.py)
│   ├── classroom_booking/
│   │   ├── __init__.py           # create_app() application factory
│   │   ├── config.py             # Settings + booking rules (env-overridable)
│   │   ├── api.py                # REST endpoints (/api/*)
│   │   ├── auth.py               # Token issue/verify, @login_required
│   │   ├── database.py           # Connections, init-db, seeding
│   │   ├── scheduling.py         # Week / slot helpers (no Flask, easy to test)
│   │   ├── errors.py             # JSON error handling
│   │   ├── time_utils.py         # Single source of "now" (freezable in tests)
│   │   ├── schema.sql            # Database schema
│   │   └── seed_data.py          # Halls + demo accounts + demo bookings
│   ├── tests/                    # pytest suite
│   └── requirements*.txt
├── frontend/
│   ├── *.html                    # index, login, map, rooms, room-details, reservation
│   ├── css/style.css             # Single stylesheet with design tokens
│   ├── js/
│   │   ├── api.js                # Session, apiFetch(), formatting, escapeHtml()
│   │   ├── auth.js               # Redirects guests away from protected pages
│   │   ├── common.js             # Toasts, header, tabs, data-href links
│   │   └── <page>.js             # One script per page
│   └── img/                      # Floor plans + home page artwork
└── docs/                         # API reference, architecture, screenshots
```

## Data model

```mermaid
erDiagram
    users ||--o{ bookings : makes
    halls ||--o{ bookings : "is booked in"
    users ||--o{ logs : performs

    users {
        int id PK
        text name
        text email UK
        text password_hash
        text university_id UK
        text role "teacher | admin"
    }
    halls {
        text id PK
        int capacity
        int corridor
        text floor "G | F1"
    }
    bookings {
        int id PK
        text group_id "shared by a multi-hour booking"
        text hall_id FK
        int user_id FK
        text date "YYYY-MM-DD"
        text start_time "HH:00 (24h)"
        text end_time "HH:00 (24h)"
        text purpose
        text status
        text created_at
    }
    logs {
        int id PK
        int user_id FK
        text action
        text timestamp
    }
```

**Key decisions**

- **One row per booked hour.** This makes checking for conflicts trivial. `UNIQUE(hall_id, date, start_time)` lets the database itself prevent double bookings, even when two requests arrive at the same time.
- **24-hour times in storage.** The 12-hour labels (`01:00` = 1 PM) are produced only by the frontend. Storing 12-hour times caused afternoon bookings to collide with morning ones in the original version.
- **The server decides slot state.** The schedule endpoint returns `available`, `booked` or `past`, plus `can_cancel`, so the UI and the API can never disagree.

## Booking flow

```mermaid
sequenceDiagram
    actor U as Teacher
    participant RD as room-details.html
    participant RS as reservation.html
    participant API as Flask API
    participant DB as SQLite

    U->>RD: open hall 1204
    RD->>API: GET /api/halls/1204/schedule?week_offset=0
    API->>DB: bookings for Sun–Thu
    API-->>RD: grid with slot status
    U->>RD: click "حجز" (Tue 11:00)
    RD->>RS: ?id=1204&date=…&hour=11&week=0
    U->>RS: choose duration 3h + purpose
    RS->>API: POST /api/bookings
    API->>DB: INSERT 3 rows (one transaction)
    alt any hour taken
        DB-->>API: UNIQUE violation
        API-->>RS: 409 + message
    else ok
        API-->>RS: 201
        RS->>RD: redirect back to the same week
    end
```

## Security

| Concern | Measure |
|---|---|
| Passwords | Salted hashes (`werkzeug.security`); never returned by the API |
| Authentication | `itsdangerous` signed tokens with an expiry, sent as a Bearer header |
| Authorization | Bookings are always created for the signed-in user. Only the owner or an admin can cancel |
| Double booking | Database `UNIQUE` constraint + atomic transaction |
| XSS | Every value that comes from users goes through `escapeHtml()` before it is inserted into HTML |
| Path traversal | Static files are served with `send_from_directory` |
| Secrets | `SECRET_KEY` comes from the environment. The database is generated, never committed |
