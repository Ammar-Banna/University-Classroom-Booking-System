/**
 * room-details.js — hall information and weekly booking grid (room-details.html).
 *
 * The backend decides the status of every slot (available / booked / past)
 * and whether the current user may cancel it, so the grid only renders.
 * One request per week: the schedule response also carries the hall details.
 */
const FLOOR_NAMES = { G: t('الطابق الأرضي'), F1: t('الطابق الأول') };

document.addEventListener('DOMContentLoaded', () => {
    const params = new URLSearchParams(window.location.search);
    const hallId = params.get('id');

    const container = document.querySelector('.hall-details-container');
    const titleElem = document.getElementById('hall-title');
    const capacityElem = document.getElementById('hall-capacity');
    const floorElem = document.getElementById('hall-floor');
    const table = document.querySelector('.booking-schedule');
    const headRow = document.getElementById('schedule-head');
    const body = document.getElementById('schedule-body');
    const weekTitle = document.getElementById('week-title');
    const weekRange = document.getElementById('week-range');
    const prevBtn = document.getElementById('prev-week-btn');
    const nextBtn = document.getElementById('next-week-btn');

    // Optional ?week=N lets other pages link straight to a given week.
    let weekOffset = Math.max(0, Number.parseInt(params.get('week'), 10) || 0);
    let hallShown = false;
    let requestSeq = 0;

    function showFatalError(title, message) {
        container.innerHTML = emptyState({
            icon: 'fa-solid fa-circle-exclamation',
            title,
            message,
            action: `<a class="btn btn-primary" href="rooms.html">${t('العودة لقائمة القاعات')}</a>`,
        });
    }

    if (!hallId) {
        showFatalError(t('القاعة غير محددة'), t('الرجاء اختيار قاعة من القائمة أو الخريطة.'));
        return;
    }

    function showHall(hall) {
        if (hallShown) return;
        hallShown = true;
        document.title = `${t('القاعة {id}', { id: hall.id })} | ${t('نظام حجز القاعات')}`;
        titleElem.textContent = hall.id;
        capacityElem.textContent = t('{n} طالب', { n: hall.capacity });
        floorElem.textContent = t('{floor} — ممر {corridor}', {
            floor: FLOOR_NAMES[hall.floor] || hall.floor,
            corridor: hall.corridor,
        });
        RecentHalls.add(hall.id);
    }

    /** "This week" / "Next week" / "In 3 weeks", relative to today. */
    function weekLabel(startIso, endIso) {
        const today = new Date();
        today.setHours(0, 0, 0, 0);
        if (parseIsoDate(startIso) <= today && today <= parseIsoDate(endIso)) return t('الأسبوع الحالي');
        const weeksAhead = Math.ceil((parseIsoDate(startIso) - today) / (7 * 24 * 60 * 60 * 1000));
        if (weeksAhead <= 1) return t('الأسبوع القادم');
        return weeksAhead === 2 ? t('بعد أسبوعين') : t('بعد {n} أسابيع', { n: weeksAhead });
    }

    /** Placeholder rows with the final layout, so nothing jumps when data arrives. */
    function renderSkeleton(rows = 11) {
        const cell = '<td class="slot"><span class="skeleton"></span></td>';
        body.innerHTML = Array.from(
            { length: rows },
            () => `<tr><th scope="row" class="time-slot"><span class="skeleton skeleton--short"></span></th>${cell.repeat(5)}</tr>`
        ).join('');
    }

    function renderCell(day, slot) {
        const booking = slot.booking;
        const when = t('{day} {date}، {time}', {
            day: day.name,
            date: formatShortDate(day.date),
            time: formatTimeRange(slot.hour),
        });
        const name = booking ? escapeHtml(booking.user_name) : '';

        if (slot.status === 'past') {
            return booking
                ? `<td class="slot slot--past"><span class="slot__name" title="${name}">${name}</span></td>`
                : `<td class="slot slot--past"><span aria-hidden="true">—</span><span class="visually-hidden">${t('انتهى الوقت')}</span></td>`;
        }

        if (slot.status === 'booked') {
            const purpose = booking.purpose ? ` — ${escapeHtml(booking.purpose)}` : '';
            if (booking.can_cancel) {
                return `
                    <td class="slot">
                        <button type="button" class="btn-cancel-slot" data-booking-id="${booking.id}"
                            data-when="${escapeHtml(when)}"
                            aria-label="${escapeHtml(t('إلغاء حجزك، {when}', { when }))}" title="${name}${purpose}">
                            ${t('إلغاء الحجز')}<small class="slot__name">${name}</small>
                        </button>
                    </td>`;
            }
            return `<td class="slot slot--booked" title="${name}${purpose}"><span class="slot__name">${name}</span><span class="visually-hidden"> (${t('محجوز')})</span></td>`;
        }

        const href = `reservation.html?id=${encodeURIComponent(hallId)}&date=${day.date}&hour=${slot.hour}&week=${weekOffset}`;
        return `<td class="slot"><a class="btn-book-slot" href="${href}" aria-label="${escapeHtml(t('حجز {when}', { when }))}">${t('حجز')}</a></td>`;
    }

    function updateWeekButtons(offset, maxOffset) {
        prevBtn.disabled = offset <= 0;
        nextBtn.disabled = offset >= maxOffset;
        prevBtn.title = prevBtn.disabled ? t('لا يمكن عرض الأسابيع السابقة') : t('الأسبوع السابق');
        nextBtn.title = nextBtn.disabled ? t('يمكن الحجز حتى {n} أسابيع قادمة فقط', { n: maxOffset }) : t('الأسبوع القادم');
    }

    function renderGrid(data) {
        headRow.innerHTML =
            `<th scope="col">${t('الوقت')}</th>` +
            data.days
                .map((day) => `<th scope="col">${escapeHtml(day.name)}<span class="th-date">${formatShortDate(day.date)}</span></th>`)
                .join('');

        body.innerHTML = data.hours
            .map((hour, rowIndex) => {
                const cells = data.days.map((day) => renderCell(day, day.slots[rowIndex])).join('');
                return `<tr><th scope="row" class="time-slot"><span class="time-from">${formatHour(hour)}</span><span class="time-sep">-</span><span class="time-to">${formatHour(hour + 1)}</span></th>${cells}</tr>`;
            })
            .join('');

        weekTitle.textContent = weekLabel(data.week_start, data.week_end);
        weekRange.textContent = `${formatShortDate(data.week_start)} – ${formatDate(data.week_end)}`;
        updateWeekButtons(data.week_offset, data.max_week_offset);
    }

    function showLoadError(error) {
        if (error.status === 400 && weekOffset > 0) {
            // Old link to a week that is no longer bookable: show this week.
            weekOffset = 0;
            renderWeek();
        } else if (error.status === 404) {
            showFatalError(t('القاعة غير موجودة'), t('الرجاء التأكد من الرابط والمحاولة مرة أخرى.'));
        } else if (!hallShown && error.status !== 401) {
            showFatalError(t('تعذّر تحميل بيانات القاعة'), error.message);
        } else {
            body.innerHTML = `<tr><td colspan="6" class="schedule-message">${escapeHtml(error.message)}
                <button type="button" class="btn btn-secondary btn-retry">${t('إعادة المحاولة')}</button></td></tr>`;
            updateWeekButtons(weekOffset, Infinity);
        }
    }

    async function renderWeek() {
        const seq = ++requestSeq; // ignore responses of weeks the user already left
        renderSkeleton();
        table.setAttribute('aria-busy', 'true');
        prevBtn.disabled = true;
        nextBtn.disabled = true;

        let data, failure;
        try {
            data = await apiFetch(`/api/halls/${encodeURIComponent(hallId)}/schedule?week_offset=${weekOffset}`);
        } catch (error) {
            failure = error;
        }
        if (seq !== requestSeq) return;

        table.removeAttribute('aria-busy');
        if (failure) {
            showLoadError(failure);
            return;
        }
        showHall(data.hall);
        updateUrl({ week: data.week_offset }); // refreshing or sharing keeps the selected week
        renderGrid(data);
    }

    async function cancelBooking(button) {
        if (!(await confirmCancellation(button.dataset.when))) return;
        button.disabled = true;
        await sendCancellation(`/api/bookings/${button.dataset.bookingId}`);
        renderWeek();
    }

    body.addEventListener('click', (event) => {
        const button = event.target.closest('.btn-cancel-slot');
        if (button) cancelBooking(button);
        if (event.target.closest('.btn-retry')) renderWeek();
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
