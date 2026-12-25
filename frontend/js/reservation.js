/**
 * reservation.js — booking form (reservation.html).
 *
 * Expects the URL: reservation.html?id=<hall>&date=<YYYY-MM-DD>&hour=<8..18>&week=<offset>
 * Booking rules (closing hour, max duration, quota) come from /api/config so
 * they are never duplicated in the frontend.
 */
const DURATION_LABELS = { 1: t('ساعة واحدة'), 2: t('ساعتان') };
const durationLabel = (n) => DURATION_LABELS[n] || t('{n} ساعات', { n });

document.addEventListener('DOMContentLoaded', async () => {
    const user = Session.user;
    if (!user) return; // auth.js already redirected

    const params = new URLSearchParams(window.location.search);
    const hallId = params.get('id');
    const date = params.get('date');
    const startHour = Number.parseInt(params.get('hour'), 10);
    const week = Math.max(0, Number.parseInt(params.get('week'), 10) || 0);
    const detailsUrl = `room-details.html?id=${encodeURIComponent(hallId)}&week=${week}`;

    const form = document.getElementById('booking-form');
    const durationSelect = document.getElementById('duration');
    const timeElem = document.getElementById('booking-time');
    const purposeInput = document.getElementById('purpose');
    const purposeError = document.getElementById('purpose-error');
    const purposeCounter = document.getElementById('purpose-counter');
    const quotaInfo = document.getElementById('quota-info');
    const submitButton = form.querySelector('button[type="submit"]');

    if (!hallId || !/^\d{4}-\d{2}-\d{2}$/.test(date || '') || Number.isNaN(startHour)) {
        setFlash(t('رابط الحجز غير صالح، الرجاء اختيار الوقت من جدول القاعة.'));
        window.location.replace('rooms.html');
        return;
    }

    document.getElementById('hall-id-placeholder').textContent = `( ${hallId} )`;
    document.getElementById('booking-date').textContent = formatDate(date);
    document.getElementById('name').value = user.name;
    document.getElementById('student-id').value = user.university_id;
    document.getElementById('cancel-btn').href = detailsUrl;

    // Rules and the user's remaining quota are independent: fetch in parallel.
    const [rulesResult, meResult] = await Promise.allSettled([getBookingRules(), apiFetch('/api/auth/me')]);
    const rules = rulesResult.status === 'fulfilled' ? rulesResult.value : { last_hour: 19, max_duration_hours: 4, max_purpose_length: 300 };
    const quota = meResult.status === 'fulfilled' ? meResult.value.booking_quota : null;

    // --- Keep what was typed when the user switches language (the page reloads).
    const draft = JSON.parse(sessionStorage.getItem('bookingDraft') || 'null');
    sessionStorage.removeItem('bookingDraft');
    document.addEventListener('beforelanguagechange', () => {
        sessionStorage.setItem('bookingDraft', JSON.stringify({ purpose: purposeInput.value, duration: durationSelect.value }));
    });

    // --- Duration: only offer what ends before closing time and fits the quota.
    let maxDuration = Math.max(1, Math.min(rules.max_duration_hours, rules.last_hour - startHour));
    if (quota) {
        maxDuration = Math.max(1, Math.min(maxDuration, quota.remaining));
    }
    durationSelect.innerHTML = Array.from({ length: maxDuration }, (_, i) => i + 1)
        .map((n) => `<option value="${n}">${durationLabel(n)}</option>`)
        .join('');

    const updateTime = () => {
        timeElem.textContent = formatTimeRange(startHour, Number(durationSelect.value));
    };
    if (draft && Number(draft.duration) <= maxDuration) durationSelect.value = draft.duration;
    durationSelect.addEventListener('change', updateTime);
    updateTime();

    // --- Quota notice
    if (quota) {
        quotaInfo.hidden = false;
        if (quota.remaining <= 0) {
            quotaInfo.classList.add('quota-info--empty');
            quotaInfo.textContent = t(
                'استنفدت الحد الأقصى ({limit} ساعة من الحجوزات القادمة). ألغِ حجزًا قائمًا لتتمكن من الحجز.',
                quota
            );
            submitButton.disabled = true;
        } else {
            quotaInfo.textContent = t('رصيدك المتاح: {remaining} من {limit} ساعة للحجوزات القادمة.', quota);
        }
    }

    // --- Purpose: live counter + inline validation
    const maxLength = rules.max_purpose_length;
    purposeInput.maxLength = maxLength;
    if (draft) purposeInput.value = draft.purpose;
    const validatePurpose = ({ show }) => {
        const length = purposeInput.value.trim().length;
        purposeCounter.textContent = `${purposeInput.value.length} / ${maxLength}`;
        purposeCounter.classList.toggle('char-counter--near', purposeInput.value.length > maxLength * 0.9);
        const message = length === 0 ? t('الرجاء كتابة الغرض من الحجز.') : '';
        if (show || !message) {
            purposeError.textContent = message;
            purposeInput.setAttribute('aria-invalid', String(Boolean(message)));
        }
        return !message;
    };
    purposeInput.addEventListener('input', () => validatePurpose({ show: false }));
    purposeInput.addEventListener('blur', () => validatePurpose({ show: true }));
    validatePurpose({ show: false });

    form.addEventListener('submit', async (event) => {
        event.preventDefault();
        if (!validatePurpose({ show: true })) {
            purposeInput.focus();
            return;
        }
        submitButton.disabled = true;
        submitButton.setAttribute('aria-busy', 'true');

        try {
            await apiFetch('/api/bookings', {
                method: 'POST',
                body: {
                    hall_id: hallId,
                    date,
                    start_hour: startHour,
                    duration: Number(durationSelect.value),
                    purpose: purposeInput.value.trim(),
                },
            });
            setFlash(t('تم تأكيد حجزك لقاعة {id} بنجاح!', { id: hallId }));
            window.location.href = detailsUrl;
        } catch (error) {
            if (error.status !== 401) showNote(error.message, 'error');
            submitButton.disabled = false;
            submitButton.removeAttribute('aria-busy');
        }
    });
});
