document.addEventListener('DOMContentLoaded', async () => {
    
    async function fetchHallsData() {
        try {
            // الآن يجلب قائمة القاعات فقط (بدون جداول)
            const response = await fetch('http://localhost:5000/api/halls', { cache: 'no-cache' });
            if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);
            return await response.json();
        } catch (error) {
            console.error('فشل في جلب البيانات:', error);
            const container = document.querySelector('.halls-container');
            if (container) {
                container.innerHTML = `<h2>خطأ في الاتصال بالخادم</h2><p>لا يمكن عرض القاعات حالياً.</p><p>تفاصيل الخطأ: ${error.message}</p>`;
            }
            return null;
        }
    }

    const hallsData = await fetchHallsData();
    if (!hallsData) return;

    // تجميع القاعات حسب الممرات
    const corridors = {};
    for (const hallId in hallsData) {
        const hall = hallsData[hallId];
        const corridorId = hall.corridor;
        if (!corridors[corridorId]) corridors[corridorId] = [];
        // إضافة القاعة مع معرفها
        corridors[corridorId].push({ id: hallId, ...hall });
    }

    // تعبئة القوائم
    for (const corridorId in corridors) {
        const listElement = document.getElementById(`halls-list-${corridorId}`);
        if (listElement) {
            let corridorHTML = '';
            
            // فرز القاعات حسب الرقم
            corridors[corridorId].sort((a, b) => 
                String(a.id).localeCompare(String(b.id), undefined, { numeric: true })
            );
            
            corridors[corridorId].forEach(hall => {
                corridorHTML += `
                    <li class="hall-item">
                        <span class="hall-item__name">قاعة ${hall.id}</span>
                        <a href="room-details.html?id=${hall.id}" class="hall-item__btn">تفاصيل / حجز</a>
                    </li>
                `;
            });
            listElement.innerHTML = corridorHTML;
        }
    }

    // منطق التبويبات (يبقى كما هو)
    const tabButtons = document.querySelectorAll('.tab-button');
    const tabContents = document.querySelectorAll('.tab-content');
    tabButtons.forEach(button => {
        button.addEventListener('click', () => {
            tabButtons.forEach(btn => btn.classList.remove('active'));
            tabContents.forEach(content => content.classList.remove('active'));
            button.classList.add('active');
            const tabId = button.getAttribute('data-tab');
            const activeContent = document.getElementById(tabId);
            if (activeContent) activeContent.classList.add('active');
        });
    });
});