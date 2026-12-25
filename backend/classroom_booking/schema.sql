-- =============================================================
--  University Classroom Booking System — database schema (SQLite)
--  This file always describes the LATEST schema. Existing databases are
--  upgraded in place by the migrations in database.py.
-- =============================================================

PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS rate_limits;
DROP TABLE IF EXISTS logs;
DROP TABLE IF EXISTS bookings;
DROP TABLE IF EXISTS halls;
DROP TABLE IF EXISTS users;

-- People who can sign in. Passwords are stored as salted hashes, never in plain text.
CREATE TABLE users (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    name           TEXT    NOT NULL,
    email          TEXT    NOT NULL UNIQUE COLLATE NOCASE,
    password_hash  TEXT    NOT NULL,
    university_id  TEXT    NOT NULL UNIQUE,
    -- Kept for old databases: the app treats every account as a teacher.
    role           TEXT    NOT NULL CHECK (role IN ('teacher', 'admin')),
    -- Bumped on logout: every token issued before becomes invalid.
    token_version  INTEGER NOT NULL DEFAULT 0
);

-- Bookable rooms. "corridor" groups rooms on the map (e.g. 1200, 300) and
-- "floor" is either 'G' (ground) or 'F1' (first floor).
CREATE TABLE halls (
    id        TEXT    PRIMARY KEY,
    capacity  INTEGER NOT NULL CHECK (capacity > 0),
    corridor  INTEGER NOT NULL,
    floor     TEXT    NOT NULL CHECK (floor IN ('G', 'F1'))
);

-- One row per booked hour. A multi-hour reservation is stored as several
-- consecutive rows sharing the same "group_id".
CREATE TABLE bookings (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id    TEXT    NOT NULL,
    hall_id     TEXT    NOT NULL REFERENCES halls (id) ON DELETE CASCADE,
    user_id     INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    date        TEXT    NOT NULL,              -- ISO date: YYYY-MM-DD
    start_time  TEXT    NOT NULL,              -- 24h: HH:00
    end_time    TEXT    NOT NULL,              -- 24h: HH:00
    purpose     TEXT    NOT NULL,
    status      TEXT    NOT NULL DEFAULT 'approved',
    created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    -- The database itself guarantees a room can never be double-booked.
    UNIQUE (hall_id, date, start_time)
);

CREATE INDEX idx_bookings_hall_date ON bookings (hall_id, date);
CREATE INDEX idx_bookings_user_date ON bookings (user_id, date);

-- Simple audit trail (sign-ins, bookings, cancellations).
CREATE TABLE logs (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER REFERENCES users (id) ON DELETE SET NULL,
    action     TEXT    NOT NULL,
    timestamp  TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- Fixed-window counters for rate limiting, shared by every worker process.
CREATE TABLE rate_limits (
    key           TEXT    PRIMARY KEY,
    window_start  INTEGER NOT NULL,            -- unix seconds
    count         INTEGER NOT NULL
);
