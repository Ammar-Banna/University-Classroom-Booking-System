/**
 * api.js — shared helpers: session storage, authenticated fetch, formatting.
 *
 * Loaded on every page before the page-specific script.
 */

/**
 * Base URL of the backend API.
 * Empty string = same origin (the Flask server also serves the frontend).
 * When the frontend is opened from another server (e.g. VS Code Live Server on
 * port 5500), define `window.APP_CONFIG = { apiBase: 'http://127.0.0.1:5000' }`
 * before this script.
 */
const API_BASE = (window.APP_CONFIG && window.APP_CONFIG.apiBase) || '';

const SESSION_KEY = 'classroomBooking.session';

/* ------------------------------------------------------------------ */
/* Session                                                            */
/* ------------------------------------------------------------------ */
const Session = {
    get() {
        try {
            const raw = localStorage.getItem(SESSION_KEY);
            const session = raw ? JSON.parse(raw) : null;
            return session && session.token && session.user ? session : null;
        } catch {
            return null;
        }
    },
    save(token, user) {
        localStorage.setItem(SESSION_KEY, JSON.stringify({ token, user }));
    },
    clear() {
        localStorage.removeItem(SESSION_KEY);
    },
    get user() {
        const session = this.get();
        return session ? session.user : null;
    },
};

/* ------------------------------------------------------------------ */
/* Flash messages (shown on the next page load)                        */
/* ------------------------------------------------------------------ */
function setFlash(message) {
    sessionStorage.setItem('flashMessage', message);
}

/** Send the user to the login page and come back here afterwards. */
function redirectToLogin(message) {
    sessionStorage.setItem('redirectUrl', window.location.href);
    if (message) setFlash(message);
    window.location.href = 'login.html';
}

/* ------------------------------------------------------------------ */
/* HTTP                                                               */
/* ------------------------------------------------------------------ */
class ApiError extends Error {
    constructor(message, status) {
        super(message);
        this.status = status;
    }
}

/**
 * fetch() wrapper that sends JSON, attaches the auth token and turns API
 * errors (`{"error": "..."}`) into thrown ApiError instances.
 */
async function apiFetch(path, { method = 'GET', body, auth = true } = {}) {
    const headers = { Accept: 'application/json' };
    if (body !== undefined) headers['Content-Type'] = 'application/json';

    const session = Session.get();
    if (auth && session) headers.Authorization = `Bearer ${session.token}`;

    let response;
    try {
        response = await fetch(`${API_BASE}${path}`, {
            method,
            headers,
            body: body === undefined ? undefined : JSON.stringify(body),
            cache: 'no-store',
        });
    } catch {
        throw new ApiError('تعذّر الاتصال بالخادم. تأكد من تشغيل الخادم ثم أعد المحاولة.', 0);
    }

    const data = await response.json().catch(() => ({}));

    if (response.status === 401 && auth) {
        // Token missing or expired: force a fresh login.
        Session.clear();
        redirectToLogin(data.error || 'انتهت الجلسة، الرجاء تسجيل الدخول مجدداً.');
        throw new ApiError(data.error || 'Unauthorized', 401);
    }
    if (!response.ok) {
        throw new ApiError(data.error || `خطأ غير متوقع (${response.status})`, response.status);
    }
    return data;
}

/* ------------------------------------------------------------------ */
/* Formatting & safety                                                */
/* ------------------------------------------------------------------ */

/** Escape text before inserting it into HTML (prevents XSS). */
function escapeHtml(value) {
    return String(value ?? '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

/** 13 → "01:00" (12-hour clock, as used on the university timetable). */
function formatHour(hour) {
    const h12 = ((hour + 11) % 12) + 1;
    return `${String(h12).padStart(2, '0')}:00`;
}

/** 13 → "01:00-02:00" */
function formatSlot(hour, duration = 1) {
    return `${formatHour(hour)}-${formatHour(hour + duration)}`;
}

/** 9 → "ص" (AM) / 13 → "م" (PM) */
function periodLabel(hour) {
    return hour < 12 ? 'ص' : 'م';
}

/** (11, 3) → "من 11:00 ص إلى 02:00 م" */
function formatTimeRange(hour, duration = 1) {
    const end = hour + duration;
    return `من ${formatHour(hour)} ${periodLabel(hour)} إلى ${formatHour(end)} ${periodLabel(end)}`;
}

const dateFormatter = new Intl.DateTimeFormat('ar-SA-u-ca-gregory-nu-latn', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
});
const shortDateFormatter = new Intl.DateTimeFormat('ar-SA-u-ca-gregory-nu-latn', {
    day: 'numeric',
    month: 'short',
});

/** Parse "YYYY-MM-DD" as a local date (avoids the UTC shift of `new Date(str)`). */
function parseIsoDate(iso) {
    const [y, m, d] = iso.split('-').map(Number);
    return new Date(y, m - 1, d);
}

function formatDate(iso) {
    return dateFormatter.format(parseIsoDate(iso));
}

function formatShortDate(iso) {
    return shortDateFormatter.format(parseIsoDate(iso));
}
