/**
 * api.js — shared helpers: browser storage, authenticated fetch, formatting.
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

/** The last halls the user opened, newest first. */
const RecentHalls = {
    KEY: 'classroomBooking.recentHalls',
    get() {
        try {
            const recent = JSON.parse(localStorage.getItem(this.KEY) || '[]');
            return Array.isArray(recent) ? recent : [];
        } catch {
            return [];
        }
    },
    add(hallId) {
        const recent = [hallId, ...this.get().filter((id) => id !== hallId)].slice(0, 5);
        try {
            localStorage.setItem(this.KEY, JSON.stringify(recent));
        } catch {
            /* storage full or disabled: not important */
        }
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

/** Requests that take longer than this are aborted with a clear message. */
const REQUEST_TIMEOUT_MS = 15000;

/** "Retry-After: 90" → " Try again in 2 min." for rate-limit messages. */
function retryAfterHint(response) {
    const seconds = Number.parseInt(response.headers.get('Retry-After'), 10);
    if (!Number.isFinite(seconds) || seconds <= 0) return '';
    if (seconds < 60) return ` ${t('حاول مجددًا بعد {n} ثانية.', { n: seconds })}`;
    return ` ${t('حاول مجددًا بعد {n} دقيقة.', { n: Math.ceil(seconds / 60) })}`;
}

/**
 * fetch() wrapper that sends JSON, attaches the auth token and turns API
 * errors (`{"error": "..."}`) into thrown ApiError instances.
 */
async function apiFetch(path, { method = 'GET', body, auth = true, timeout = REQUEST_TIMEOUT_MS } = {}) {
    const headers = { Accept: 'application/json', 'Accept-Language': LANG };
    if (body !== undefined) headers['Content-Type'] = 'application/json';

    const session = Session.get();
    if (auth && session) headers.Authorization = `Bearer ${session.token}`;

    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeout);

    let response;
    try {
        response = await fetch(`${API_BASE}${path}`, {
            method,
            headers,
            body: body === undefined ? undefined : JSON.stringify(body),
            // GET requests may use the HTTP cache (the server sends ETags and
            // short max-age values); writes always go to the network.
            cache: method === 'GET' ? 'default' : 'no-store',
            signal: controller.signal,
        });
    } catch (error) {
        if (error.name === 'AbortError') {
            throw new ApiError(t('استغرق الخادم وقتًا أطول من المعتاد. تحقق من الاتصال ثم أعد المحاولة.'), 0);
        }
        if (!navigator.onLine) {
            throw new ApiError(t('لا يوجد اتصال بالإنترنت. أعد المحاولة بعد عودة الاتصال.'), 0);
        }
        throw new ApiError(t('تعذّر الاتصال بالخادم. تأكد من تشغيل الخادم ثم أعد المحاولة.'), 0);
    } finally {
        clearTimeout(timer);
    }

    const data = await response.json().catch(() => ({}));

    if (response.status === 401 && auth) {
        // Token missing, expired or revoked: force a fresh login.
        Session.clear();
        redirectToLogin(data.error || t('انتهت الجلسة، الرجاء تسجيل الدخول مجدداً.'));
        throw new ApiError(data.error || 'Unauthorized', 401);
    }
    if (response.status === 429) {
        const message = data.error || t('طلبات كثيرة في وقت قصير.');
        // Add the wait time unless the server message already states it.
        throw new ApiError(/(بعد|in) \d/.test(message) ? message : message + retryAfterHint(response), 429);
    }
    if (response.status === 413) {
        throw new ApiError(data.error || t('حجم البيانات المرسلة أكبر من المسموح.'), 413);
    }
    if (response.status >= 500) {
        throw new ApiError(t('حدث خطأ في الخادم. حاول مرة أخرى بعد قليل.'), response.status);
    }
    if (!response.ok) {
        throw new ApiError(data.error || t('خطأ غير متوقع ({status})', { status: response.status }), response.status);
    }
    return data;
}

/** Booking rules published by the server (/api/config), cached per page. */
let rulesPromise = null;
function getBookingRules() {
    rulesPromise ??= apiFetch('/api/config', { auth: false }).catch((error) => {
        rulesPromise = null;
        throw error;
    });
    return rulesPromise;
}

/* ------------------------------------------------------------------ */
/* Page address                                                       */
/* ------------------------------------------------------------------ */

/** Set (or, with null, remove) query parameters without reloading the page. */
function updateUrl(params) {
    const url = new URL(window.location.href);
    Object.entries(params).forEach(([name, value]) => {
        if (value === null) url.searchParams.delete(name);
        else url.searchParams.set(name, String(value));
    });
    window.history.replaceState(null, '', url);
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
    return hour < 12 ? t('ص') : t('م');
}

/** (11, 3) → "من 11:00 ص إلى 02:00 م" */
function formatTimeRange(hour, duration = 1) {
    const end = hour + duration;
    return t('من {from} إلى {to}', {
        from: `${formatHour(hour)} ${periodLabel(hour)}`,
        to: `${formatHour(end)} ${periodLabel(end)}`,
    });
}

const DATE_LOCALE = LANG === 'en' ? 'en-GB' : 'ar-SA-u-ca-gregory-nu-latn';
const dateFormatter = new Intl.DateTimeFormat(DATE_LOCALE, {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
});
const shortDateFormatter = new Intl.DateTimeFormat(DATE_LOCALE, {
    day: 'numeric',
    month: 'short',
});

/** Parse "YYYY-MM-DD" as a local date (avoids the UTC shift of `new Date(str)`). */
function parseIsoDate(iso) {
    const [y, m, d] = iso.split('-').map(Number);
    return new Date(y, m - 1, d);
}

/** True for a real calendar day: "2026-02-30" has the right shape but is refused. */
function isIsoDate(value) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(value || '')) return false;
    const date = parseIsoDate(value);
    return date.getMonth() + 1 === Number(value.slice(5, 7)) && date.getDate() === Number(value.slice(8));
}

function formatDate(iso) {
    return dateFormatter.format(parseIsoDate(iso));
}

function formatShortDate(iso) {
    return shortDateFormatter.format(parseIsoDate(iso));
}
