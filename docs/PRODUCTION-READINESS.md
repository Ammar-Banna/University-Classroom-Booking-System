# Production Readiness Report

What was checked, what was changed, what was **measured**, and what risk remains.
Every number below comes from a run in this repository (`loadtest/`, `backend/tests/`) on a 4-vCPU container. They are not estimates.

> **Verdict:** ready to serve a single university (hundreds of concurrent users, thousands of accounts) on **one server**. The weakest remaining points are the **single server** (no hot standby) and **login bursts** above ~50 logins per second. See [Remaining risks](#remaining-risks).

---

## 1. Before → after (measured)

### Load: 300 concurrent users for 60 s (Locust, mixed traffic)

| Metric | Before (Flask dev server) | After (Gunicorn, 8 workers) | Change |
|---|---|---|---|
| Failed requests | **67** (3 × HTTP 500 `database is locked`, 64 × 401 cascade) | **0** | ✅ fixed |
| Login p50 / p95 | 1 600 ms / 5 400 ms | 640 ms / 1 000 ms | **5.4× faster p95** |
| All requests p95 / p99 | 520 ms / 2 800 ms | 190 ms / 800 ms | **2.7× / 3.5×** |
| Booking p99 | 2 000 ms | 42 ms | **48×** |
| Throughput | 163 req/s | 171 req/s | same load generated, served faster |

### "Worst day" contention (200 users, `loadtest/worst_day.py`)

| Scenario | Before | After |
|---|---|---|
| 200 users book the same hall + hour | 1 winner, 199 × 409 · p95 1 084 ms | 1 winner, 199 × 409 · **p95 138 ms** |
| 200 overlapping 3-hour bookings | 3 winners, no overlap · p95 1 080 ms | 3 winners, no overlap · **p95 134 ms** |
| Cancel vs 50 simultaneous re-bookers | exactly one re-booking | exactly one re-booking |
| 1 user fires 12 parallel 3-hour bookings | **12 × 201 = 36 h (no limit existed)** | **6 × 201 = 18 h, quota held (max 20 h)** |
| 200 simultaneous schedule reads | p95 1 076 ms | **p95 114 ms** |
| Invariants (no double booking, no 5xx) | pass | pass |

### Stress: 600 concurrent users, 100 new users/second

* **0 failed requests** out of 16 344, 272 req/s.
* Reads stay fast (median 3 ms), but the login burst queues: login p95 **7.2 s**. scrypt hashing is CPU-bound (~70 ms per login per core). **This is the current ceiling**: about 50 logins/second on 4 cores. Students arriving gradually never hit it; a "everyone logs in at 08:00:00" spike would.
* The app's own maximum `duration_ms` was 737 ms. The rest was queueing for a free worker, which only the proxy log sees (see [Observability](#observability)).

### Frontend weight (home page, cold cache)

| | Before | After |
|---|---|---|
| Transferred | ≥ 2.6 MB (two PNGs alone: 2.29 MB, plus Font Awesome 260 KB) | **240 KB** (−91 %) |
| Third-party origins | 5 (Google Fonts ×2, cdnjs, university portal, saudipedia) | **0** |
| Floor maps | 398 KB PNG | 119 KB WebP |
| axe-core violations (7 pages, desktop) | not measured · 4 failing colour pairs (as low as 1.95:1) | **0** · all status colours ≥ 4.5:1 |

### Recovery drills

| Drill | Result |
|---|---|
| `kill -9` the app container | 502 for ~2 s, then auto-restart; no booking lost |
| Corrupt the live database file (random bytes) | App refuses to start (health check fails) → `python -m classroom_booking.restore` → healthy. Data as of the last backup (the booking made after it was lost, as expected for RPO 24 h) |
| 6 workers booting at once on an empty volume | exactly one creates the database; the integrity check passes |

---

## 2. Checklist: item by item

Legend: ✅ done · 🟡 partial or by design · ⏸️ deferred (decision needed) · ➖ not applicable at this scale (and why)

### Scalability

| # | Item | Status | What exists / why |
|---|---|---|---|
| 1 | Load balancer | ✅ | Caddy reverse proxy with active health checks; Gunicorn spreads load over worker processes |
| 2 | CDN | ➖ | All static files are small (240 KB per page), compressed (zstd/gzip) and cached (30 days fonts, 7 days images, 1 h CSS/JS, HTML revalidated). One campus: a CDN would add a third party for no measurable gain |
| 3 | Caching | ✅ | Hall list: `ETag` + `max-age=300` → bodiless `304`. Rules: `/api/config` cached 5 min. Schedules are `no-store` on purpose (must be live) |
| 4 | Rate limiting | ✅ | Login (IP, account+IP lockout, account-wide), writes per user, 429 + `Retry-After`, shared by every worker |
| 5 | Horizontal scaling | 🟡 | Vertical/multi-process on one host. The app is stateless (tokens are self-contained), so a second app host is only blocked by SQLite: see risk R1 |
| 6 | Indexing | ✅ | `UNIQUE(hall_id, date, start_time)`, `(user_id, date)` for quotas; verified with `EXPLAIN QUERY PLAN` |
| 7 | Replication | ⏸️ | Daily verified backups (RPO 24 h). Continuous replication (Litestream to object storage) is the next step if RPO must be minutes |
| 8 | Sharding | ➖ | 59 halls × 11 hours × 5 days ≈ 3 000 bookable slots per week. One SQLite file holds decades of this |
| 9 | Consistent hashing | ➖ | Only meaningful with sharded caches or data, which this size does not need |
| 10 | Eventual consistency | ➖ | Bookings require **strong** consistency (no double booking), which a single writer gives for free. Nothing is eventually consistent by design |
| 11 | Message queue | ➖ | No slow side effects exist yet. Needed when email notifications arrive (roadmap): send them from a queue, never inside the request |
| 12 | Idempotency / atomicity / races | ✅ | Multi-hour booking is one transaction; double booking is impossible (DB constraint); quota check + insert under `BEGIN IMMEDIATE`; a duplicate POST cannot create a second booking; a second DELETE returns 404. All proven by threaded tests |
| 13 | Microservices | ➖ | One small domain, one team. A modular monolith (blueprint + modules) is the right shape; splitting would add network failure modes with no benefit |
| 14 | Circuit breakers | 🟡 | No downstream services to break. The frontend has 15 s request timeouts, retry buttons and clear 5xx/offline messages |
| 15 | Observability | ✅ | JSON logs with request ids, slow-request warnings, DB-aware `/api/health`, optional Uptime Kuma |

### Availability, storage and cost

| Item | Status | Notes |
|---|---|---|
| Single points of failure | 🟡 | One host and one disk. Mitigated by auto-restart, health checks, daily verified backups and a rehearsed restore. Targets: **RPO 24 h, RTO 4 h** |
| Object storage | ➖ | No uploads. Backups can be copied off-site with `docker compose cp backup:/backups …` (do this; see R2) |
| Cost caps | ✅ | Fixed-price single VPS; memory limit on the app container; body-size caps; no paid third-party APIs; booking quota and rate limits cap abuse |
| BaaS | ➖ | Not used: a self-hosted university system keeps data on infrastructure the university controls |

### Security

| Attack | Protection | Tested |
|---|---|---|
| Password guessing / credential stuffing | 3-layer login limits, scrypt, constant-time response | ✅ |
| Account enumeration by timing | Dummy hash for unknown emails | ✅ (and a mutation test: removing it fails the suite) |
| Stolen token after logout | `token_version` revocation | ✅ |
| Forged token | HMAC signature | ✅ |
| `X-Forwarded-For` spoofing to dodge limits | Trusted only for `TRUSTED_PROXY_COUNT` hops | ✅ |
| Acting as another user (IDOR) | `user_id` always from the token; cancel checks the owner | ✅ role matrix |
| Double booking / quota bypass races | DB constraint + `BEGIN IMMEDIATE` | ✅ 30-thread and 12-thread tests |
| XSS | `escapeHtml` on all user data + strict CSP (`script-src 'self'`) | ✅ CSP blocks inline scripts (verified in browser) |
| Clickjacking | `frame-ancestors 'none'`, `X-Frame-Options: DENY` | ✅ |
| Oversized / flood requests | 16 KB app cap, 64 KB proxy cap, write rate limit | ✅ |
| Path traversal | `send_from_directory` | ✅ |
| Information leaks | Generic 500 messages; no stack traces; logs hold no secrets | ✅ log scan: 0 emails, tokens, passwords, IPs in 27 502 lines |
| Row-level security (RLS) | Enforced in the API layer (single trusted backend; the browser never talks to the DB). Purpose of a booking is hidden from other users | ✅ |
| 2FA | Not implemented | ⏸️ decision: likely via university SSO instead |

### Legal and privacy

| Item | Status |
|---|---|
| Privacy notice | ✅ `privacy.html`, a draft describing what the system really does. **Needs legal review** against Saudi PDPL before official use |
| Data minimisation | ✅ No trackers, no third-party requests, no IPs in logs; booking purpose visible only to its owner |
| Retention | ✅ `purge-old-data` (default 365 days); the newest 14 backups are kept. Automatic with Docker; elsewhere it must be scheduled |
| Licensing | ✅ Proprietary licence; fonts OFL, icons CC BY 4.0 (attributed in `fonts/OFL.txt` and `css/icons.css`) |
| Trademarks | ✅ University logos and the hot-linked campus photo were removed. The site shows only the name, as text |
| Search engines | ✅ `noindex` meta + header, `robots.txt` |

### UX, accessibility and visual design

| Item | Status |
|---|---|
| Contrast | ✅ Book `#2e7d32` 5.1:1 · mine amber with dark text 9.0:1 · booked `#5a6268` 5.9:1 |
| Keyboard | ✅ Arrow-key ARIA tabs, focus-trapped native `<dialog>` (focus starts on the safe button), skip link, visible focus |
| Screen readers | ✅ Every slot labelled with day, date and time; live regions for search results and form errors; one `h1` per page |
| Loading | ✅ Skeletons with the final layout (no jumps); one request per schedule view |
| Errors | ✅ Inline validation with a character counter; specific messages for 401/404/409/413/429/5xx/timeout/offline; retry buttons; an offline banner |
| Motion | ✅ ≤ 200 ms transitions, press feedback `scale(.97)`, `prefers-reduced-motion` turns off all animation |
| Touch | ✅ 44 px main controls; 36 px schedule slots on phones. The smallest rooms on the floor map are about 21 px on phones, under the 24 px of WCAG 2.2 AA: their size follows the plan, and the room list offers the same links at 44 px |
| Real-data edge cases | ✅ Long names truncated with the full text in `title`; Arabic-Indic digits accepted in search; stale `?week=` links fall back to the current week; cancelling an already-cancelled booking is explained |
| Palette | ✅ Brand colours kept; only failing pairs changed |

### Maintainability

| Item | Status |
|---|---|
| Tests | ✅ 113 tests (API, accounts, security, operations, asset stamps, translations), CI on Python 3.10/3.12/3.13 + Docker build and smoke test |
| Schema changes | ✅ Versioned migrations (`PRAGMA user_version`), tested on a real v1.0 database |
| Config | ✅ Every limit is an environment variable (`.env.example`); the frontend reads the rules from `/api/config` |
| Regressions | ✅ Test that fails if any page loads a third-party resource |

---

## 3. Load-test protocol (repeatable)

```bash
pip install -r loadtest/requirements.txt
# fresh database, production server, login limit raised because every simulated user shares one IP
(cd backend && DATABASE_PATH=/tmp/bench.db LOGIN_LIMIT_PER_IP=1000000 gunicorn -c gunicorn.conf.py wsgi:app &)
sleep 3   # the app creates the database on start-up
python loadtest/seed_users.py /tmp/bench.db 300
python loadtest/worst_day.py http://127.0.0.1:5000            # correctness under contention → must print PASS
locust -f loadtest/locustfile.py --headless -u 300 -r 50 -t 60s --host http://127.0.0.1:5000
```

Accept a release when `worst_day.py` passes and the Locust run shows **0 failures** with p95 under 1 s.

---

## Remaining risks

Ordered by priority.

| # | Risk | Impact | Recommendation |
|---|---|---|---|
| R1 | **Single server** | Host failure = downtime until restore (RTO 4 h) | Accept for a pilot. For campus-wide use, add Litestream (continuous replication) and a documented re-provisioning script, or move to PostgreSQL if more than one app host is ever needed |
| R2 | **Backups on the same disk** | Disk loss loses backups too | Copy the `backups` volume off the server daily (another machine or object storage) |
| R3 | **Login burst > ~50/s** | Logins wait several seconds at peak | Raise CPU, or lower the scrypt cost slightly, or (best) delegate login to university SSO |
| R4 | **Demo accounts and old password in git history** | Anyone can read the old default password in history | Never deploy demo users (`SEED_DEMO_USERS=0` or `init-db --no-demo`; Docker leaves them out). Change any password that was ever committed (`set-password`) |
| R5 | **Privacy text not reviewed** | Legal exposure | Have the operator's legal team review `privacy.html` |
| R6 | **No 2FA** | Phished passwords work | Prefer university SSO (inherits its MFA) |

## Decisions taken (defaults, change any time)

| Decision | Default chosen |
|---|---|
| Booking quota | 20 upcoming hours per teacher |
| Scale assumption | < 1 000 accounts, ~200 concurrent at peak (tested to 600) |
| Deployment | Docker Compose on one VPS or university server |
| RPO / RTO | 24 h / 4 h |
| Monitoring | Self-hosted Uptime Kuma (optional profile) |
| Logos | None: the name is shown as text |
| Git history | Not rewritten; rotate passwords instead |
| 2FA | Deferred (SSO preferred) |
