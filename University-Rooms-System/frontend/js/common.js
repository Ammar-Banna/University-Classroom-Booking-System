// --- 1. دالة عرض الإشعارات (Global) ---
function showNote(message) {
    const note = document.createElement('div');
    note.textContent = message;
    note.style.position = 'fixed';
    note.style.bottom = '20px';
    note.style.left = '50%';
    note.style.transform = 'translateX(-50%)';
    note.style.backgroundColor = '#333';
    note.style.color = '#fff';
    note.style.padding = '12px 24px';
    note.style.borderRadius = '50px';
    note.style.zIndex = '10000';
    note.style.fontFamily = "'Tajawal', sans-serif";
    note.style.fontSize = '1rem';
    note.style.boxShadow = '0 4px 10px rgba(0,0,0,0.3)';
    note.style.opacity = '0';
    note.style.transition = 'opacity 0.3s ease';

    document.body.appendChild(note);

    // تأثير ظهور ناعم
    requestAnimationFrame(() => {
        note.style.opacity = '1';
    });

    // الاختفاء التلقائي
    setTimeout(() => {
        note.style.opacity = '0';
        setTimeout(() => {
            if (note.parentNode) note.remove();
        }, 300);
    }, 3000);
}

document.addEventListener('DOMContentLoaded', () => {
    // --- 2. التحقق من وجود "رسالة مؤجلة" (Flash Message) ---
    // هذا الكود سيعمل تلقائياً عند تحميل أي صفحة جديدة
    const flashMessage = sessionStorage.getItem('flashMessage');
    if (flashMessage) {
        showNote(flashMessage); // اعرض الرسالة
        sessionStorage.removeItem('flashMessage'); // احذفها فوراً حتى لا تظهر مرة أخرى عند التحديث
    }

    // --- 3. كود الهيدر وتسجيل الخروج ---
    const headerAction = document.querySelector('.header-action');
    const currentUser = JSON.parse(localStorage.getItem('currentUser'));

    if (headerAction) {
        if (currentUser) {
            headerAction.innerHTML = `
                <div style="display: flex; align-items: center; gap: 15px;">
                    <span style="font-size: 0.9rem;">أهلاً، ${currentUser.name}</span>
                    <button id="logout-btn" class="header-icon" title="تسجيل الخروج">
                        <i class="fa-solid fa-right-from-bracket"></i>
                    </button>
                </div>
            `;
            const logoutBtn = document.getElementById('logout-btn');
            if (logoutBtn) {
                logoutBtn.addEventListener('click', () => {
                    localStorage.removeItem('currentUser');
                    // هنا نستخدم التقنية الجديدة: نحفظ الرسالة ونعيد التوجيه
                    sessionStorage.setItem('flashMessage', 'تم تسجيل الخروج بنجاح');
                    window.location.href = 'login.html';
                });
            }
        } else {
            headerAction.innerHTML = `
                <a href="login.html" class="header-icon" title="تسجيل الدخول">
                    <i class="fa-solid fa-right-to-bracket"></i>
                </a>
            `;
        }
    }
});