/**
 * common.js — UI shared by every page: toast notifications, header
 * (login / logout), tabs and flash messages. Requires api.js.
 */

/** Show a short toast notification at the bottom of the screen. */
function showNote(message, type = 'info') {
    const note = document.createElement('div');
    note.className = `toast toast--${type}`;
    note.setAttribute('role', 'status');
    note.textContent = message;
    document.body.appendChild(note);

    requestAnimationFrame(() => note.classList.add('toast--visible'));
    setTimeout(() => {
        note.classList.remove('toast--visible');
        setTimeout(() => note.remove(), 300);
    }, 3500);
}

/** Render the login button or the "hello, user + logout" block in the header. */
function renderHeaderAction() {
    const headerAction = document.querySelector('.header-action');
    if (!headerAction) return;

    const user = Session.user;
    if (!user) {
        headerAction.innerHTML = `
            <a href="login.html" class="header-icon" title="تسجيل الدخول" aria-label="تسجيل الدخول">
                <i class="fa-solid fa-right-to-bracket"></i>
            </a>`;
        return;
    }

    headerAction.innerHTML = `
        <div class="user-menu">
            <span class="user-menu__name">أهلاً، ${escapeHtml(user.name)}</span>
            <button id="logout-btn" class="header-icon" type="button" title="تسجيل الخروج" aria-label="تسجيل الخروج">
                <i class="fa-solid fa-right-from-bracket"></i>
            </button>
        </div>`;

    document.getElementById('logout-btn').addEventListener('click', () => {
        Session.clear();
        setFlash('تم تسجيل الخروج بنجاح');
        window.location.href = 'login.html';
    });
}

/** Wire up every `.tab-button[data-tab]` to toggle its matching `.tab-content`. */
function initTabs() {
    const buttons = document.querySelectorAll('.tab-button[data-tab]');
    const contents = document.querySelectorAll('.tab-content');

    buttons.forEach((button) => {
        button.addEventListener('click', () => {
            buttons.forEach((btn) => {
                btn.classList.remove('active');
                btn.setAttribute('aria-selected', 'false');
            });
            contents.forEach((content) => content.classList.remove('active'));

            button.classList.add('active');
            button.setAttribute('aria-selected', 'true');
            const target = document.getElementById(button.dataset.tab);
            if (target) target.classList.add('active');
        });
    });
}

/** Elements with `data-href` behave like links (used by map/navigation buttons). */
function initDataLinks() {
    document.addEventListener('click', (event) => {
        const target = event.target.closest('[data-href]');
        if (target) window.location.href = target.dataset.href;
    });
}

document.addEventListener('DOMContentLoaded', () => {
    const flash = sessionStorage.getItem('flashMessage');
    if (flash) {
        sessionStorage.removeItem('flashMessage');
        showNote(flash);
    }

    renderHeaderAction();
    initTabs();
    initDataLinks();
});
