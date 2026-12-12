/**
 * rooms.js — list of halls grouped by corridor (rooms.html).
 */
document.addEventListener('DOMContentLoaded', async () => {
    let halls;
    try {
        ({ halls } = await apiFetch('/api/halls', { auth: false }));
    } catch (error) {
        document.querySelector('.halls-container').innerHTML = `
            <div class="empty-state">
                <i class="fa-solid fa-triangle-exclamation"></i>
                <h2>خطأ في الاتصال بالخادم</h2>
                <p>${escapeHtml(error.message)}</p>
            </div>`;
        return;
    }

    // Group halls by corridor (the API already returns them sorted).
    const byCorridor = new Map();
    halls.forEach((hall) => {
        if (!byCorridor.has(hall.corridor)) byCorridor.set(hall.corridor, []);
        byCorridor.get(hall.corridor).push(hall);
    });

    byCorridor.forEach((corridorHalls, corridor) => {
        const list = document.getElementById(`halls-list-${corridor}`);
        if (!list) return;
        list.innerHTML = corridorHalls
            .map(
                (hall) => `
                <li class="hall-item">
                    <span class="hall-item__name">قاعة ${escapeHtml(hall.id)}</span>
                    <span class="hall-item__capacity" title="السعة الاستيعابية">
                        <i class="fa-solid fa-users"></i> ${escapeHtml(hall.capacity)}
                    </span>
                    <a href="room-details.html?id=${encodeURIComponent(hall.id)}" class="hall-item__btn">تفاصيل / حجز</a>
                </li>`
            )
            .join('');
    });
});
