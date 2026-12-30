# API Reference

Base URL: `http://127.0.0.1:5000/api`. Every request and response body is JSON.

## Conventions

| Topic | Rule |
|---|---|
| **Authentication** | Send `Authorization: Bearer <token>`. You get the token from `POST /auth/login`. It stays valid for 8 hours (`TOKEN_MAX_AGE`) or until `POST /auth/logout`. |
| **Request size** | Bodies over 16 KB are rejected with `413`. |
| **Tracing** | Every response carries `X-Request-ID` (it echoes yours if it is up to 64 letters, digits or dashes). Quote it when you report a problem: it matches the server log line. |
| **Errors** | Every error has the same shape: `{"error": "<message>"}`, with a matching HTTP status. |
| **Language** | Messages and day names are in Arabic. Send `Accept-Language: en` to get them in English. |
| **Dates** | ISO `YYYY-MM-DD`. |
| **Hours** | Integers on the 24-hour clock (`8` … `18`). Slot `13` means 13:00–14:00. |
| **Week** | Sunday → Thursday. On Friday and Saturday the "current" week is the upcoming one. |

### Status codes

| Code | Meaning |
|---|---|
| `200` / `201` | Success / created |
| `400` | Validation error, such as a past slot, a weekend day or a duration that is too long |
| `401` | Token missing, invalid or expired |
| `403` | Signed in, but not allowed (for example, cancelling someone else's booking) |
| `404` | Hall or booking not found (or already cancelled) |
| `409` | A requested hour is already booked, or the booking would exceed the teacher's quota |
| `413` | Request body too large |
| `429` | Too many requests. Wait for the number of seconds in the `Retry-After` header |
| `503` | `GET /health` only: the database is unreachable |

---

## Health

### `GET /health`
Checks the database too, so load balancers and monitors see real failures.
```json
{ "status": "ok", "database": "ok" }          // 200
{ "status": "error", "database": "unavailable" } // 503
```

### `GET /config`
The booking rules, so clients never hard-code them. Cached for 5 minutes.
```json
{
  "first_hour": 8,
  "last_hour": 19,
  "max_duration_hours": 4,
  "max_weeks_ahead": 3,
  "max_future_hours_per_user": 20,
  "max_purpose_length": 300
}
```

---

## Authentication

### `POST /auth/login`

```json
// request
{ "email": "teacher@demo.local", "password": "teacher123" }

// 200 response
{
  "token": "eyJ1aWQiOjF9.Z...",
  "user": {
    "id": 1,
    "name": "د. أحمد العتيبي",
    "email": "teacher@demo.local",
    "university_id": "1000000001",
    "role": "teacher"
  }
}
```

The email is not case-sensitive. A wrong email or password returns `401`, and takes the same time whether or not the account exists (no account enumeration).

**Brute-force protection** (per 15-minute window, all configurable):

| Limit | Default | Result |
|---|---|---|
| Attempts from one IP | 100 | `429` |
| Failed attempts for one account from one IP | 5 | `429` (lockout; a successful login resets it) |
| Failed attempts for one account from all IPs | 25 | `429` (stops distributed guessing) |

An attempt is counted before the password is checked, so parallel guesses cannot get past the limits.

### `POST /auth/logout` 🔒
Revokes **every** token issued to the user so far (all devices).
```json
{ "message": "تم تسجيل الخروج" }
```

### `GET /auth/me` 🔒
Returns the token's owner and their booking quota.
```json
{
  "user": { "id": 1, "name": "…", "email": "…", "university_id": "…", "role": "teacher" },
  "booking_quota": { "used": 6, "limit": 20, "remaining": 14 }
}
```

---

## Halls

### `GET /halls`
A public list of halls, sorted by corridor and then by number. Sent with `Cache-Control: public, max-age=300` and an `ETag`; send `If-None-Match` to get a bodiless `304` when nothing changed.
```json
{ "halls": [ { "id": "304", "capacity": 50, "corridor": 300, "floor": "G" }, ... ] }
```
`floor` is `G` (ground floor) or `F1` (first floor).

### `GET /halls/{hall_id}`
```json
{ "hall": { "id": "1204", "capacity": 50, "corridor": 1200, "floor": "F1" } }
```

### `GET /halls/{hall_id}/schedule?week_offset=0` 🔒

The weekly grid. The server works out the status of every slot, so all clients follow the same rules.

| Query param | Default | Range |
|---|---|---|
| `week_offset` | `0` | `0` … `MAX_WEEKS_AHEAD` (3) |

```json
{
  "hall": { "id": "1204", "capacity": 50, "corridor": 1200, "floor": "F1" },
  "week_offset": 0,
  "max_week_offset": 3,
  "week_start": "2026-03-01",
  "week_end": "2026-03-05",
  "hours": [8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18],
  "days": [
    {
      "key": "sunday",
      "name": "الأحد",
      "date": "2026-03-01",
      "slots": [
        { "hour": 8, "status": "past" },
        { "hour": 9, "status": "available" },
        {
          "hour": 10,
          "status": "booked",
          "booking": {
            "id": 42,
            "group_id": "4f0c…",
            "user_name": "د. أحمد العتيبي",
            "is_mine": true,
            "can_cancel": true,
            "purpose": "محاضرة تعويضية"
          }
        }
      ]
    }
  ]
}
```

- `status` is one of `available`, `booked` or `past`. A past slot keeps its `booking` object if it had one.
- `purpose` is shown only to the booking's owner. Everyone else gets `null`.
- `can_cancel` is `true` for the owner, as long as the slot has not passed.

---

## Bookings

### `POST /bookings` 🔒

Books `duration` consecutive hours in a single atomic transaction: either every hour is saved, or none is.

```json
// request
{
  "hall_id": "1204",
  "date": "2026-03-03",
  "start_hour": 11,
  "duration": 3,
  "purpose": "محاضرة تعويضية لمادة قواعد البيانات"
}

// 201 response
{ "message": "تم الحجز بنجاح", "booking_ids": [51, 52, 53] }
```

**Validation rules**

| Rule | Limit |
|---|---|
| Working days | Sunday → Thursday |
| Opening hours | `FIRST_HOUR` (8) ≤ `start_hour` and `start_hour + duration` ≤ `LAST_HOUR` (19) |
| Duration | 1 … `MAX_DURATION_HOURS` (4) |
| Not in the past | The current hour can still be booked |
| Booking window | Up to the end of the week `MAX_WEEKS_AHEAD` weeks from now |
| Purpose | Required, at most `MAX_PURPOSE_LENGTH` (300) characters. Control characters are removed |
| Conflicts | Any hour already taken → `409` (enforced by a `UNIQUE(hall_id, date, start_time)` constraint) |
| Quota | A teacher may hold at most `MAX_FUTURE_HOURS_PER_USER` (20) upcoming hours → `409`. Checked and written in one `BEGIN IMMEDIATE` transaction, so parallel requests cannot exceed it. |
| Rate limit | At most 30 bookings/cancellations per user per minute → `429` |

### `GET /bookings` 🔒

The signed-in user's bookings from the current hour onwards, in time order. The hours of one booking are grouped.

```json
{
  "bookings": [
    {
      "group_id": "4f0c…",
      "hall_id": "1204",
      "date": "2026-03-03",
      "day_name": "الثلاثاء",
      "week_offset": 0,
      "purpose": "محاضرة تعويضية",
      "hours": [11, 12, 13]
    }
  ]
}
```

`week_offset` is the value to pass to the schedule endpoint to see the booking.

### `DELETE /bookings/group/{group_id}` 🔒

Cancels every hour of a booking that has not passed yet. Someone else's booking returns `404`, like one that does not exist.

```json
{ "message": "تم إلغاء الحجز بنجاح", "cancelled_hours": 3 }
```

### `DELETE /bookings/{booking_id}` 🔒

Cancels **one booked hour**. Only the booking's owner can do this, and only before the slot has passed. Cancelling twice (e.g. from two tabs) returns `404` the second time.

```json
{ "message": "تم إلغاء الحجز بنجاح" }
```

---

## Example with `curl`

```bash
TOKEN=$(curl -s -X POST http://127.0.0.1:5000/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"teacher@demo.local","password":"teacher123"}' | python -c 'import sys,json;print(json.load(sys.stdin)["token"])')

curl -s http://127.0.0.1:5000/api/halls/1204/schedule -H "Authorization: Bearer $TOKEN"
```
