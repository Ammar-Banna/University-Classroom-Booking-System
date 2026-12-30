/**
 * my-bookings.js — the signed-in user's upcoming bookings (my-bookings.html).
 */
document.addEventListener('DOMContentLoaded', () => {
    if (!Session.user) return; // auth.js already redirected

    const list = document.getElementById('bookings-list');
    list.addEventListener('click', (event) => {
        const button = event.target.closest('[data-group-id]');
        if (button) cancelGroup(button);
    });
    renderBookings();
});

async function renderBookings() {
    const list = document.getElementById('bookings-list');
    const quotaInfo = document.getElementById('bookings-quota');
    let bookings, quota;
    try {
        const [mine, me] = await Promise.all([apiFetch('/api/bookings'), apiFetch('/api/auth/me')]);
        bookings = mine.bookings;
        quota = me.booking_quota;
    } catch (error) {
        if (error.status === 401) return;
        quotaInfo.textContent = '';
        list.innerHTML = `<li>${emptyState({
            icon: 'fa-solid fa-triangle-exclamation',
            title: t('تعذّر تحميل حجوزاتك'),
            message: error.message,
            action: `<button type="button" class="btn btn-primary" data-reload>${t('إعادة المحاولة')}</button>`,
        })}</li>`;
        return;
    }

    quotaInfo.textContent = t('حجزت {used} من {limit} ساعة متاحة لك.', quota);
    list.innerHTML = bookings.length
        ? bookings.map(bookingItem).join('')
        : `<li>${emptyState({
              icon: 'fa-solid fa-calendar-days',
              title: t('لا توجد حجوزات قادمة'),
              message: t('اختر قاعة ووقتًا، وسيظهر حجزك هنا.'),
              action: `<a class="btn btn-primary" href="rooms.html">${t('تصفّح القاعات')}</a>`,
          })}</li>`;
}

function bookingItem(booking) {
    const room = t('قاعة {id}', { id: booking.hall_id });
    const day = `${booking.day_name} ${formatDate(booking.date)}`;
    const time = hourRuns(booking.hours).map(({ start, length }) => formatTimeRange(start, length)).join(' + ');
    const when = t('{room}، {day}، {time}', { room, day, time });
    const schedule = `room-details.html?id=${encodeURIComponent(booking.hall_id)}&week=${booking.week_offset}`;
    return `
        <li class="booking-item">
            <h2 class="booking-item__room"><a class="text-link" href="${schedule}">${escapeHtml(room)}</a></h2>
            <p class="booking-item__when">
                <span><i class="fa-solid fa-calendar-days" aria-hidden="true"></i> ${escapeHtml(day)}</span>
                <span><i class="fa-solid fa-clock" aria-hidden="true"></i> ${escapeHtml(time)}</span>
            </p>
            <p class="booking-item__purpose">${escapeHtml(booking.purpose)}</p>
            <button type="button" class="btn btn-secondary booking-item__cancel" data-group-id="${escapeHtml(booking.group_id)}"
                data-when="${escapeHtml(when)}" aria-label="${escapeHtml(t('إلغاء حجزك، {when}', { when }))}">${t('إلغاء الحجز')}</button>
        </li>`;
}

/** [9, 10, 12] → 9–11 and 12–13: an hour in the middle may have been cancelled. */
function hourRuns(hours) {
    const runs = [];
    hours.forEach((hour) => {
        const last = runs.at(-1);
        if (last && last.start + last.length === hour) last.length += 1;
        else runs.push({ start: hour, length: 1 });
    });
    return runs;
}

async function cancelGroup(button) {
    if (!(await confirmCancellation(button.dataset.when))) return;
    button.disabled = true;
    await sendCancellation(`/api/bookings/group/${encodeURIComponent(button.dataset.groupId)}`);
    renderBookings();
}
