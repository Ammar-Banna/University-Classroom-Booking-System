/**
 * rooms.js — list of halls grouped by corridor (rooms.html), with search,
 * a capacity filter and the halls the user opened recently.
 */
document.addEventListener('DOMContentLoaded', async () => {
    const lists = document.querySelectorAll('.halls-list');
    lists.forEach((list) => {
        // Same height as the real rows, so the page does not jump.
        list.innerHTML = '<li class="hall-item hall-item--skeleton"><span class="skeleton"></span></li>'.repeat(3);
    });

    let halls;
    try {
        ({ halls } = await apiFetch('/api/halls', { auth: false }));
    } catch (error) {
        document.querySelector('.halls-container').innerHTML = emptyState({
            icon: 'fa-solid fa-triangle-exclamation',
            title: t('خطأ في الاتصال بالخادم'),
            message: error.message,
            action: `<button type="button" class="btn btn-primary" data-reload>${t('إعادة المحاولة')}</button>`,
        });
        return;
    }

    lists.forEach((list) => {
        list.innerHTML = halls.filter((hall) => list.id === `halls-list-${hall.corridor}`).map(hallItem).join('');
    });
    showRecentHalls(halls);
    initFilter();
    restoreScroll();
});

function hallItem(hall) {
    const id = escapeHtml(hall.id);
    return `
        <li class="hall-item" data-hall="${id}" data-corridor="${Number(hall.corridor)}" data-capacity="${Number(hall.capacity)}">
            <span class="hall-item__name">${t('قاعة {id}', { id })}</span>
            <span class="hall-item__capacity" title="${t('السعة الاستيعابية')}">
                <i class="fa-solid fa-users" aria-hidden="true"></i> ${Number(hall.capacity)}<span class="visually-hidden"> ${t('طالب')}</span>
            </span>
            <a href="room-details.html?id=${encodeURIComponent(hall.id)}" class="hall-item__btn"
                aria-label="${t('تفاصيل وحجز القاعة {id}', { id })}">${t('تفاصيل / حجز')}</a>
        </li>`;
}

function showRecentHalls(halls) {
    const known = new Set(halls.map((hall) => hall.id));
    const recent = RecentHalls.get().filter((id) => known.has(id));
    if (!recent.length) return;

    const section = document.getElementById('recent-halls');
    section.querySelector('ul').innerHTML = recent
        .map((id) => `<li><a class="chip" href="room-details.html?id=${encodeURIComponent(id)}">${t('قاعة {id}', { id: escapeHtml(id) })}</a></li>`)
        .join('');
    section.hidden = false;
}

/** Search box and capacity filter. Their values live in the URL (?q=…&min=…). */
function initFilter() {
    const container = document.querySelector('.halls-container');
    const searchInput = document.getElementById('hall-search');
    const capacityFilter = document.getElementById('capacity-filter');

    function apply() {
        const query = searchInput.value.trim().replace(/[٠-٩]/g, (d) => '٠١٢٣٤٥٦٧٨٩'.indexOf(d));
        const minCapacity = Number(capacityFilter.value);
        const filtering = query !== '' || minCapacity > 0;

        let visible = 0;
        container.querySelectorAll('.hall-item').forEach((item) => {
            const { hall, corridor, capacity } = item.dataset;
            const match = (hall.includes(query) || corridor.startsWith(query)) && Number(capacity) >= minCapacity;
            item.hidden = !match;
            if (match) visible += 1;
        });
        // Hide a corridor's heading together with its empty list.
        container.querySelectorAll('.halls-list').forEach((list) => {
            list.hidden = !list.querySelector('.hall-item:not([hidden])');
            list.previousElementSibling.hidden = list.hidden;
        });

        // While searching, every floor is shown at once (tabs would hide matches).
        container.classList.toggle('is-filtering', filtering);
        container.querySelector('.tabs-nav').hidden = filtering;
        document.getElementById('search-empty').hidden = !filtering || visible > 0;
        document.getElementById('search-status').textContent = filtering ? t('{n} قاعة مطابقة', { n: visible }) : '';

        updateUrl({ q: query || null, min: minCapacity || null });
    }

    const params = new URLSearchParams(window.location.search);
    searchInput.value = params.get('q') || '';
    if ([...capacityFilter.options].some((option) => option.value === params.get('min'))) {
        capacityFilter.value = params.get('min');
    }

    searchInput.addEventListener('input', apply);
    capacityFilter.addEventListener('change', apply);
    document.getElementById('clear-search').addEventListener('click', () => {
        searchInput.value = '';
        capacityFilter.value = '0';
        apply();
        searchInput.focus();
    });
    apply();
}

/** The list arrives after the browser's own scroll restoration, so redo it here. */
function restoreScroll() {
    const key = `scroll:${window.location.pathname}`;
    const saved = Number(sessionStorage.getItem(key));
    if (saved) window.scrollTo(0, saved);
    window.addEventListener('pagehide', () => sessionStorage.setItem(key, String(window.scrollY)));
}
