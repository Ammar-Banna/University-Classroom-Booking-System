/**
 * room-details.js — hall information and weekly booking grid (room-details.html).
 *
 * The backend decides the status of every slot (available / booked / past)
 * and whether the current user may cancel it, so the grid only renders.
 */
document.addEventListener('DOMContentLoaded', async () => {
    const params = new URLSearchParams(window.location.search);
    const hallId = params.get('id');

    const container = document.querySelector('.hall-details-container');
    const titleElem = document.getElementById('hall-title');
    const capacityElem = document.getElementById('hall-capacity');
    const floorElem = document.getElementById('hall-floor');
    const headRow = document.getElementById('schedule-head');
    const body = document.getElementById('schedule-body');
    const weekTitle = document.getElementById('week-title');
    const weekRange = document.getElementById('week-range');
    const prevBtn = document.getElementById('prev-week-btn');
    const nextBtn = document.getElementById('next-week-btn');

    const FLOOR_NAMES = { G: 'الطابق الأرضي', F1: 'الطابق الأول' };
    // Optional ?week=N lets other pages link straight to a given week.
    let weekOffset = Math.max(0, Number.parseInt(params.get('week'), 10) || 0);

    function showFatalError(title, message) {
        container.innerHTML = `
            <div class="empty-state">
                <i class="fa-solid fa-circle-exclamation"></i>
                <h2>${escapeHtml(title)}</h2>
                <p>${escapeHtml(message)}</p>
                <a class="btn btn-primary" href="rooms.html">العودة لقائمة القاعات</a>
            </div>`;
    }

    // --- Static hall information ------------------------------------------
    if (!hallId) {
        showFatalError('القاعة غير محددة', 'الرجاء اختيار قاعة من القائمة أو الخريطة.');
        return;
    }
    try {
        const { hall } = await apiFetch(`/api/halls/${encodeURIComponent(hallId)}`, { auth: false });
        document.title = `القاعة ${hall.id} | نظام حجز القاعات`;
        titleElem.textContent = hall.id;
        capacityElem.textContent = `${hall.capacity} طالب`;
        floorElem.textContent = `${FLOOR_NAMES[hall.floor] || hall.floor} — ممر ${hall.corridor}`;
    } catch (error) {
        if (error.status === 404) showFatalError('القاعة غير موجودة', 'الرجاء التأكد من الرابط والمحاولة مرة أخرى.');
        else showFatalError('تعذّر تحميل بيانات القاعة', error.message);
        return;
    }

    // --- Weekly grid --------------------------------------------------------
    /** "الأسبوع الحالي" / "الأسبوع القادم" / "بعد 3 أسابيع" relative to today. */
    function weekLabel(startIso, endIso) {
        const today = new Date();
        today.setHours(0, 0, 0, 0);
        if (parseIsoDate(startIso) <= today && today <= parseIsoDate(endIso)) return 'الأسبوع الحالي';
        const weeksAhead = Math.ceil((parseIsoDate(startIso) - today) / (7 * 24 * 60 * 60 * 1000));
        if (weeksAhead <= 1) return 'الأسبوع القادم';
        return weeksAhead === 2 ? 'بعد أسبوعين' : `بعد ${weeksAhead} أسابيع`;
    }

    function renderCell(day, slot) {
        const booking = slot.booking;

        if (slot.status === 'past') {
            return booking
                ? `<td class="slot slot--past" title="انتهى الوقت">${escapeHtml(booking.user_name)}</td>`
                : '<td class="slot slot--past">انتهى الوقت</td>';
        }

        if (slot.status === 'booked') {
            const purpose = booking.purpose ? ` title="${escapeHtml(booking.purpose)}"` : '';
            if (booking.can_cancel) {
                const css = booking.is_mine ? 'btn-cancel-slot' : 'btn-cancel-slot btn-cancel-slot--admin';
                return `
                    <td class="slot"${purpose}>
                        <button type="button" class="${css}" data-booking-id="${booking.id}">
                            إلغاء الحجز<br><small>${escapeHtml(booking.user_name)}</small>
                        </button>
                    </td>`;
            }
            return `<td class="slot slot--booked"${purpose}>${escapeHtml(booking.user_name)}</td>`;
        }

        const href = `reservation.html?id=${encodeURIComponent(hallId)}&date=${day.date}&hour=${slot.hour}&week=${weekOffset}`;
        return `<td class="slot"><a class="btn-book-slot" href="${href}">حجز</a></td>`;
    }

    async function renderWeek() {
        body.innerHTML = '<tr><td colspan="6" class="schedule-message">جاري تحميل الجدول...</td></tr>';
        prevBtn.disabled = true;
        nextBtn.disabled = true;

        let data;
        try {
            data = await apiFetch(`/api/halls/${encodeURIComponent(hallId)}/schedule?week_offset=${weekOffset}`);
        } catch (error) {
            body.innerHTML = `<tr><td colspan="6" class="schedule-message">${escapeHtml(error.message)}</td></tr>`;
            if (weekOffset > 0) prevBtn.disabled = false;
            return;
        }

        // Keep the URL in sync so refreshing / sharing keeps the selected week.
        const url = new URL(window.location.href);
        url.searchParams.set('week', String(data.week_offset));
        window.history.replaceState(null, '', url);

        headRow.innerHTML =
            '<th scope="col">الوقت</th>' +
            data.days
                .map((day) => `<th scope="col">${escapeHtml(day.name)}<span class="th-date">${formatShortDate(day.date)}</span></th>`)
                .join('');

        body.innerHTML = data.hours
            .map((hour, rowIndex) => {
                const cells = data.days.map((day) => renderCell(day, day.slots[rowIndex])).join('');
                return `<tr><th scope="row" class="time-slot">${formatSlot(hour)}</th>${cells}</tr>`;
            })
            .join('');

        weekTitle.textContent = weekLabel(data.week_start, data.week_end);
        weekRange.textContent = `${formatShortDate(data.week_start)} – ${formatDate(data.week_end)}`;
        prevBtn.disabled = data.week_offset <= 0;
        nextBtn.disabled = data.week_offset >= data.max_week_offset;
    }

    async function cancelBooking(bookingId) {
        if (!confirm('هل أنت متأكد أنك تريد إلغاء هذا الحجز؟')) return;
        try {
            await apiFetch(`/api/bookings/${bookingId}`, { method: 'DELETE' });
            showNote('تم إلغاء الحجز بنجاح', 'success');
            renderWeek();
        } catch (error) {
            showNote(error.message, 'error');
        }
    }

    body.addEventListener('click', (event) => {
        const button = event.target.closest('.btn-cancel-slot');
        if (button) cancelBooking(button.dataset.bookingId);
    });
    prevBtn.addEventListener('click', () => {
        weekOffset -= 1;
        renderWeek();
    });
    nextBtn.addEventListener('click', () => {
        weekOffset += 1;
        renderWeek();
    });

    renderWeek();
});
