/**
 * rooms.js — list of halls grouped by corridor (rooms.html), with search,
 * a capacity filter and the halls the user opened recently.
 */
document.addEventListener('DOMContentLoaded', async () => {
    const container = document.querySelector('.halls-container');
    const searchInput = document.getElementById('hall-search');
    const capacityFilter = document.getElementById('capacity-filter');
    const status = document.getElementById('search-status');
    const emptyState = document.getElementById('search-empty');
    const tabsNav = container.querySelector('.tabs-nav');
    const tabContents = container.querySelectorAll('.tab-content');

    // Skeleton while loading, so the layout does not jump.
    document.querySelectorAll('.halls-list').forEach((list) => {
        list.innerHTML = '<li class="hall-item hall-item--skeleton"><span class="skeleton"></span></li>'.repeat(3);
    });

    let halls;
    try {
        ({ halls } = await apiFetch('/api/halls', { auth: false }));
    } catch (error) {
        container.innerHTML = `
            <div class="empty-state">
                <i class="fa-solid fa-triangle-exclamation"></i>
                <h2>${t('خطأ في الاتصال بالخادم')}</h2>
                <p>${escapeHtml(error.message)}</p>
                <button type="button" class="btn btn-primary" id="reload">${t('إعادة المحاولة')}</button>
            </div>`;
        document.getElementById('reload').addEventListener('click', () => window.location.reload());
        return;
    }

    const hallItem = (hall) => `
        <li class="hall-item" data-hall="${escapeHtml(hall.id)}" data-corridor="${escapeHtml(hall.corridor)}" data-capacity="${Number(hall.capacity)}">
            <span class="hall-item__name">${t('قاعة {id}', { id: escapeHtml(hall.id) })}</span>
            <span class="hall-item__capacity" title="${t('السعة الاستيعابية')}">
                <i class="fa-solid fa-users" aria-hidden="true"></i> ${escapeHtml(hall.capacity)}<span class="visually-hidden"> ${t('طالب')}</span>
            </span>
            <a href="room-details.html?id=${encodeURIComponent(hall.id)}" class="hall-item__btn"
                aria-label="${t('تفاصيل وحجز القاعة {id}', { id: escapeHtml(hall.id) })}">${t('تفاصيل / حجز')}</a>
        </li>`;

    // Group halls by corridor (the API already returns them sorted).
    document.querySelectorAll('.halls-list').forEach((list) => {
        list.innerHTML = '';
    });
    const byCorridor = new Map();
    halls.forEach((hall) => {
        if (!byCorridor.has(hall.corridor)) byCorridor.set(hall.corridor, []);
        byCorridor.get(hall.corridor).push(hall);
    });
    byCorridor.forEach((corridorHalls, corridor) => {
        const list = document.getElementById(`halls-list-${corridor}`);
        if (list) list.innerHTML = corridorHalls.map(hallItem).join('');
    });

    // --- Recently viewed ------------------------------------------------------
    try {
        const known = new Set(halls.map((hall) => hall.id));
        const recent = JSON.parse(localStorage.getItem('classroomBooking.recentHalls') || '[]').filter((id) => known.has(id));
        if (recent.length) {
            const section = document.getElementById('recent-halls');
            section.querySelector('ul').innerHTML = recent
                .map((id) => `<li><a class="chip" href="room-details.html?id=${encodeURIComponent(id)}">${t('قاعة {id}', { id: escapeHtml(id) })}</a></li>`)
                .join('');
            section.hidden = false;
        }
    } catch {
        /* ignore corrupt storage */
    }

    // --- Search & filter -------------------------------------------------------
    // While searching, every floor is shown at once (tabs would hide matches).
    function applyFilter() {
        const query = searchInput.value.trim().replace(/[٠-٩]/g, (d) => '٠١٢٣٤٥٦٧٨٩'.indexOf(d));
        const minCapacity = Number(capacityFilter.value);
        const filtering = query !== '' || minCapacity > 0;

        let visible = 0;
        container.querySelectorAll('.hall-item').forEach((item) => {
            const match =
                (!query || item.dataset.hall.includes(query) || item.dataset.corridor.startsWith(query)) &&
                Number(item.dataset.capacity) >= minCapacity;
            item.hidden = !match;
            if (match) visible += 1;
        });
        // Hide corridor headings whose list became empty.
        container.querySelectorAll('.halls-list').forEach((list) => {
            const empty = !list.querySelector('.hall-item:not([hidden])');
            list.hidden = empty;
            if (list.previousElementSibling?.tagName === 'H2') list.previousElementSibling.hidden = empty;
        });

        container.classList.toggle('is-filtering', filtering);
        tabsNav.hidden = filtering;
        tabContents.forEach((content) => content.classList.toggle('is-forced', filtering));
        emptyState.hidden = !filtering || visible > 0;
        status.textContent = filtering ? t('{n} قاعة مطابقة', { n: visible }) : '';

        // Keep the search in the URL so back/forward and sharing restore it.
        const url = new URL(window.location.href);
        if (query) url.searchParams.set('q', query);
        else url.searchParams.delete('q');
        if (minCapacity) url.searchParams.set('min', String(minCapacity));
        else url.searchParams.delete('min');
        window.history.replaceState(null, '', url);
    }

    const params = new URLSearchParams(window.location.search);
    searchInput.value = params.get('q') || '';
    if ([...capacityFilter.options].some((o) => o.value === params.get('min'))) capacityFilter.value = params.get('min');

    searchInput.addEventListener('input', applyFilter);
    capacityFilter.addEventListener('change', applyFilter);
    document.getElementById('clear-search').addEventListener('click', () => {
        searchInput.value = '';
        capacityFilter.value = '0';
        applyFilter();
        searchInput.focus();
    });
    applyFilter();

    // The list renders after an async fetch, so the browser's own scroll
    // restoration fires too early: restore it ourselves.
    const scrollKey = `scroll:${window.location.pathname}`;
    const savedScroll = Number(sessionStorage.getItem(scrollKey));
    if (savedScroll) window.scrollTo(0, savedScroll);
    window.addEventListener('pagehide', () => sessionStorage.setItem(scrollKey, String(window.scrollY)));
});
