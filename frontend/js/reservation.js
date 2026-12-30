/**
 * reservation.js — booking form (reservation.html).
 *
 * Expects the URL: reservation.html?id=<hall>&date=<YYYY-MM-DD>&hour=<8..18>&week=<offset>
 * Booking rules (opening hours, max duration, quota) come from /api/config so
 * they are never duplicated in the frontend.
 *
 * The submit button is disabled in the HTML and enabled once the form is ready:
 * submitting earlier would send the fields to the page's own address.
 */
const DRAFT_KEY = 'bookingDraft';
const DURATION_LABELS = { 1: t('ساعة واحدة'), 2: t('ساعتان') };
const durationLabel = (n) => DURATION_LABELS[n] || t('{n} ساعات', { n });

document.addEventListener('DOMContentLoaded', async () => {
    const user = Session.user;
    if (!user) return; // auth.js already redirected

    const target = readTarget();
    if (!target) return rejectLink();

    const form = document.getElementById('booking-form');
    const detailsUrl = `room-details.html?id=${encodeURIComponent(target.hallId)}&week=${target.week}`;
    document.getElementById('hall-id-placeholder').textContent = `( ${target.hallId} )`;
    document.getElementById('booking-date').textContent = formatDate(target.date);
    document.getElementById('name').value = user.name;
    document.getElementById('student-id').value = user.university_id;
    document.getElementById('cancel-btn').href = detailsUrl;

    let rules, quota;
    try {
        const [config, me] = await Promise.all([getBookingRules(), apiFetch('/api/auth/me')]);
        rules = config;
        quota = me.booking_quota;
    } catch (error) {
        if (error.status !== 401) showLoadError(form, error);
        return;
    }
    if (target.startHour < rules.first_hour || target.startHour >= rules.last_hour) return rejectLink();

    const draft = takeDraft();
    const duration = initDuration(target.startHour, rules, quota, draft);
    const purpose = initPurpose(rules.max_purpose_length, draft);
    document.addEventListener('beforelanguagechange', () => {
        sessionStorage.setItem(DRAFT_KEY, JSON.stringify({ purpose: purpose.input.value, duration: duration.value }));
    });
    showQuota(quota);

    const submitButton = form.querySelector('button[type="submit"]');
    form.addEventListener('submit', async (event) => {
        event.preventDefault();
        if (!purpose.validate({ show: true })) {
            purpose.input.focus();
            return;
        }
        submitButton.disabled = true;
        submitButton.setAttribute('aria-busy', 'true');
        try {
            await apiFetch('/api/bookings', {
                method: 'POST',
                body: {
                    hall_id: target.hallId,
                    date: target.date,
                    start_hour: target.startHour,
                    duration: Number(duration.value),
                    purpose: purpose.input.value.trim(),
                },
            });
            setFlash(t('تم تأكيد حجزك لقاعة {id} بنجاح!', { id: target.hallId }));
            window.location.href = detailsUrl;
        } catch (error) {
            if (error.status !== 401) showNote(error.message, 'error');
            submitButton.disabled = false;
            submitButton.removeAttribute('aria-busy');
        }
    });
    submitButton.disabled = quota.remaining <= 0;
});

/** The room and time named in the URL, or null if the link is damaged. */
function readTarget() {
    const params = new URLSearchParams(window.location.search);
    const target = {
        hallId: params.get('id'),
        date: params.get('date'),
        startHour: Number.parseInt(params.get('hour'), 10),
        week: Math.max(0, Number.parseInt(params.get('week'), 10) || 0),
    };
    return target.hallId && isIsoDate(target.date) && !Number.isNaN(target.startHour) ? target : null;
}

function rejectLink() {
    setFlash(t('رابط الحجز غير صالح، الرجاء اختيار الوقت من جدول القاعة.'));
    window.location.replace('rooms.html');
}

function showLoadError(form, error) {
    form.innerHTML = emptyState({
        icon: 'fa-solid fa-triangle-exclamation',
        title: t('تعذّر تحميل نموذج الحجز'),
        message: error.message,
        action: `<button type="button" class="btn btn-primary" data-reload>${t('إعادة المحاولة')}</button>`,
    });
}

/** What was typed before switching language (which reloads the page), once. */
function takeDraft() {
    const draft = JSON.parse(sessionStorage.getItem(DRAFT_KEY) || 'null');
    sessionStorage.removeItem(DRAFT_KEY);
    return draft;
}

/** Offer only durations that end before closing time and fit the quota. */
function initDuration(startHour, rules, quota, draft) {
    const select = document.getElementById('duration');
    const longest = Math.max(1, Math.min(rules.max_duration_hours, rules.last_hour - startHour, quota.remaining));
    select.innerHTML = Array.from({ length: longest }, (_, i) => i + 1)
        .map((n) => `<option value="${n}">${durationLabel(n)}</option>`)
        .join('');
    if (draft && Number(draft.duration) <= longest) select.value = draft.duration;

    const updateTime = () => {
        document.getElementById('booking-time').textContent = formatTimeRange(startHour, Number(select.value));
    };
    select.addEventListener('change', updateTime);
    updateTime();
    return select;
}

/** Live character counter and inline validation of the purpose. */
function initPurpose(maxLength, draft) {
    const input = document.getElementById('purpose');
    const errorElem = document.getElementById('purpose-error');
    const counter = document.getElementById('purpose-counter');

    input.maxLength = maxLength;
    if (draft) input.value = draft.purpose;

    function validate({ show }) {
        const length = input.value.length;
        counter.textContent = `${length} / ${maxLength}`;
        counter.classList.toggle('char-counter--near', length > maxLength * 0.9);
        const message = input.value.trim() ? '' : t('الرجاء كتابة الغرض من الحجز.');
        if (show || !message) {
            errorElem.textContent = message;
            input.setAttribute('aria-invalid', String(Boolean(message)));
        }
        return !message;
    }
    input.addEventListener('input', () => validate({ show: false }));
    input.addEventListener('blur', () => validate({ show: true }));
    validate({ show: false });
    return { input, validate };
}

function showQuota(quota) {
    const info = document.getElementById('quota-info');
    info.hidden = false;
    if (quota.remaining > 0) {
        info.textContent = t('رصيدك المتاح: {remaining} من {limit} ساعة للحجوزات القادمة.', quota);
        return;
    }
    info.classList.add('quota-info--empty');
    info.textContent = t('استنفدت الحد الأقصى ({limit} ساعة من الحجوزات القادمة). ألغِ حجزًا قائمًا لتتمكن من الحجز.', quota);
    info.insertAdjacentHTML('beforeend', ` <a class="text-link" href="my-bookings.html">${t('حجوزاتي')}</a>`);
}
