/**
 * reservation.js — booking form (reservation.html).
 *
 * Expects the URL: reservation.html?id=<hall>&date=<YYYY-MM-DD>&hour=<8..18>&week=<offset>
 */
const LAST_HOUR = 19; // must match Config.LAST_HOUR on the backend
const MAX_DURATION = 4; // must match Config.MAX_DURATION_HOURS

document.addEventListener('DOMContentLoaded', () => {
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
    const submitButton = form.querySelector('button[type="submit"]');

    if (!hallId || !/^\d{4}-\d{2}-\d{2}$/.test(date || '') || Number.isNaN(startHour)) {
        setFlash('رابط الحجز غير صالح، الرجاء اختيار الوقت من جدول القاعة.');
        window.location.replace('rooms.html');
        return;
    }

    document.getElementById('hall-id-placeholder').textContent = `( ${hallId} )`;
    document.getElementById('booking-date').textContent = formatDate(date);
    document.getElementById('name').value = user.name;
    document.getElementById('student-id').value = user.university_id;
    document.getElementById('cancel-btn').href = detailsUrl;

    // Only offer durations that end before closing time.
    const maxDuration = Math.max(1, Math.min(MAX_DURATION, LAST_HOUR - startHour));
    const labels = { 1: 'ساعة واحدة', 2: 'ساعتان', 3: '3 ساعات', 4: '4 ساعات' };
    durationSelect.innerHTML = Array.from({ length: maxDuration }, (_, i) => i + 1)
        .map((n) => `<option value="${n}">${labels[n]}</option>`)
        .join('');

    const updateTime = () => {
        const duration = Number(durationSelect.value);
        timeElem.textContent = formatTimeRange(startHour, duration);
    };
    durationSelect.addEventListener('change', updateTime);
    updateTime();

    form.addEventListener('submit', async (event) => {
        event.preventDefault();
        submitButton.disabled = true;

        try {
            await apiFetch('/api/bookings', {
                method: 'POST',
                body: {
                    hall_id: hallId,
                    date,
                    start_hour: startHour,
                    duration: Number(durationSelect.value),
                    purpose: document.getElementById('purpose').value.trim(),
                },
            });
            setFlash(`تم تأكيد حجزك لقاعة ${hallId} بنجاح!`);
            window.location.href = detailsUrl;
        } catch (error) {
            if (error.status !== 401) showNote(error.message, 'error');
            submitButton.disabled = false;
        }
    });
});
