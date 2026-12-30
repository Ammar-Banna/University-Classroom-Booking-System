# Architecture

## Overview

```mermaid
flowchart LR
    subgraph Browser
        P[HTML pages<br/>Arabic RTL · English LTR] --> JS[Vanilla JS<br/>api.js · common.js · page scripts]
    end
    JS -- "fetch /api/* (JSON + Bearer token)" --> API
    subgraph Flask["Flask app (backend/)"]
        API[api/<br/>REST blueprint] --> AUTH[auth.py<br/>signed tokens]
        API --> SCHED[scheduling.py<br/>pure date logic]
        API --> DB[(SQLite<br/>instance/database.db)]
        STATIC[Static file server] -. serves .-> P
    end
```

The Flask server serves the **frontend** and the **API** from the same origin, so development needs nothing beyond `python app.py`. In production the same app runs under Gunicorn behind Caddy (see [Deployment](#deployment)).

## Repository layout

```
.
├── backend/
│   ├── app.py                    # Entry point (python app.py)
│   ├── classroom_booking/
│   │   ├── __init__.py           # create_app() application factory
│   │   ├── config.py             # Settings + booking rules (env-overridable)
│   │   ├── api/                  # REST endpoints (/api/*)
│   │   │   ├── accounts.py       #   sign-in, sign-out, current user
│   │   │   ├── bookings.py       #   create, list, cancel
│   │   │   ├── halls.py          #   rooms and weekly schedules
│   │   │   ├── system.py         #   health check, booking rules
│   │   │   └── helpers.py        #   reading and validating request data
│   │   ├── auth.py               # Token issue/verify/revoke, constant-time login, @login_required
│   │   ├── database.py           # WAL connections, booking queries, creation, migrations
│   │   ├── maintenance.py        # Backup, restore, data retention
│   │   ├── users.py              # Create / delete accounts, change passwords
│   │   ├── cli.py                # The `flask --app app …` commands
│   │   ├── restore.py            # Standalone restore tool (works when the live DB is corrupt)
│   │   ├── ratelimit.py          # Fixed-window limits shared by all workers (SQLite)
│   │   ├── security.py           # Security headers/CSP, proxy handling, secret key
│   │   ├── observability.py      # JSON logs, request ids, slow-request warnings
│   │   ├── scheduling.py         # Week / slot helpers (no Flask, easy to test)
│   │   ├── errors.py             # JSON error handling
│   │   ├── i18n.py               # English version of the API messages
│   │   ├── time_utils.py         # Single source of "now": Saudi time, freezable in tests
│   │   ├── schema.sql            # Database schema
│   │   └── seed_data.py          # Halls + demo accounts + demo bookings
│   ├── tests/                    # pytest suite (API, security, operations)
│   ├── wsgi.py + gunicorn.conf.py
│   └── requirements*.txt
├── frontend/
│   ├── *.html                    # index, login, map, rooms, room-details, reservation, my-bookings, privacy
│   ├── css/                      # style.css (design tokens) + fonts.css + generated icons.css
│   ├── fonts/                    # Self-hosted Tajawal (OFL)
│   ├── js/
│   │   ├── i18n.js               # Language switch, t() and the English text (loaded first)
│   │   ├── api.js                # Browser storage, apiFetch(), formatting, escapeHtml()
│   │   ├── auth.js               # Redirects guests away from protected pages
│   │   ├── common.js             # Toasts, header, tabs, dialogs
│   │   └── <page>.js             # One script per page
│   └── img/                      # Floor plans + artwork (WebP), favicon
├── deploy/Caddyfile              # HTTPS reverse proxy
├── Dockerfile · docker-compose.yml
├── loadtest/                     # Locust + worst-day contention script
├── tools/build_icons.py          # Regenerates css/icons.css
├── tools/stamp_assets.py         # Stamps CSS/JS links with ?v=<hash> (run after editing them; a test enforces it)
└── docs/                         # API, architecture, production readiness, screenshots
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
        text role "legacy, unused"
        int token_version "bumped on logout"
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
    rate_limits {
        text key PK "sha256 of scope + subject"
        int window_start
        int count
    }
```

The schema version lives in `PRAGMA user_version`. On start-up the app applies any missing migrations inside one `BEGIN IMMEDIATE` transaction, so several workers starting together cannot race.

**Key decisions**

- **One row per booked hour.** This makes checking for conflicts trivial. `UNIQUE(hall_id, date, start_time)` lets the database itself prevent double bookings, even when two requests arrive at the same time.
- **24-hour times in storage.** The 12-hour labels (`01:00` = 1 PM) are produced only by the frontend. Storing 12-hour times caused afternoon bookings to collide with morning ones in the original version.
- **The server decides slot state.** The schedule endpoint returns `available`, `booked` or `past`, plus `can_cancel`, so the UI and the API can never disagree.
- **SQLite in WAL mode** with a 15 s busy timeout: readers never block the single writer. Writes are short transactions, so one database file comfortably serves a single university (see the measured limits in [PRODUCTION-READINESS.md](PRODUCTION-READINESS.md)).
- **The clock is the university's, not the server's.** `time_utils.now()` applies `UTC_OFFSET_HOURS` (3) to UTC. Hosts such as PythonAnywhere run on UTC; using their local time kept slots bookable for three hours after they had passed.
- **Quota check + insert are atomic.** `BEGIN IMMEDIATE` takes the write lock before counting the user's hours, so 12 parallel requests cannot squeeze past the limit.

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
| Passwords | Salted scrypt hashes (`werkzeug.security`); never returned by the API |
| Authentication | `itsdangerous` signed tokens with an expiry, sent as a Bearer header. Tokens carry `token_version`; logout bumps it, revoking every token |
| Brute force | Per-IP, per-account+IP (lockout) and per-account (distributed) limits; attempts are counted before the password is checked, so parallel guesses cannot slip through; failed logins for unknown accounts take the same time (dummy hash) |
| Abuse | Write rate limit per user, booking quota, 16 KB body cap (64 KB at the proxy) |
| Client IPs | `X-Forwarded-For` is trusted only for `TRUSTED_PROXY_COUNT` hops (ProxyFix), so it cannot be spoofed to dodge limits |
| Browser hardening | Strict CSP (`script-src 'self'`, no third-party origins), `frame-ancestors 'none'`, nosniff, Referrer-Policy, Permissions-Policy, COOP, HSTS at the proxy |
| Authorization | Bookings are always created for the signed-in user. Only the owner can cancel. There is one kind of account (teacher): an `admin` role left in an older database gives no extra rights, and accounts in `DISABLED_ACCOUNTS` cannot sign in |
| Double booking | Database `UNIQUE` constraint + atomic transaction |
| XSS | Every value that comes from users goes through `escapeHtml()` before it is inserted into HTML |
| Path traversal | Static files are served with `send_from_directory` |
| Secrets | `SECRET_KEY` comes from the environment, or is generated once into a 0600 file next to the database. The database is generated, never committed |
| Privacy | No third-party requests (fonts, icons, images self-hosted). Logs hold no bodies, query strings, IPs, emails or tokens |

## Deployment

```mermaid
flowchart LR
    U[Browsers] -- HTTPS --> C[Caddy<br/>TLS · gzip/zstd · HSTS · 64 KB cap]
    C -- HTTP --> G[Gunicorn<br/>N processes × 4 threads]
    G --> D[(SQLite WAL<br/>app-data volume)]
    B[backup sidecar<br/>daily, verified, keep 14] --> D
    B --> V[(backups volume)]
    K[Uptime Kuma<br/>optional] -. /api/health .-> C
```

- **Containers:** the app runs as a non-root user (uid 10001) with a health check. `restart: unless-stopped` brings it back after a crash (measured: ~2 s).
- **Backups:** `backup-db` uses SQLite's online backup API, then checks the copy (`PRAGMA integrity_check` and the expected tables) before keeping it. A restore copies the backup next to the live file, checks it, and only then swaps them. Restore with `python -m classroom_booking.restore`, which also works when the live database is corrupt (drill performed: corrupt DB → restore → healthy, data as of the last backup).
- **Retention:** `purge-old-data` deletes past bookings and logs older than `RETENTION_DAYS`. Docker runs it daily; elsewhere, schedule it yourself.

## Observability

- One JSON log line per API request: `request_id`, method, path, status, `duration_ms`, `user_id`. Slow requests (`SLOW_REQUEST_MS`) are logged as warnings, 5xx as errors.
- `duration_ms` measures time **inside** the app. Time spent waiting for a free worker appears only in Caddy's access log `duration`. Watch both when diagnosing load.
- `/api/health` checks the database, so monitors detect a broken volume, not just a running process.
