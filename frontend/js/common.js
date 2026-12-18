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

    document.getElementById('logout-btn').addEventListener('click', async (event) => {
        event.currentTarget.disabled = true;
        // Revoke the token on the server too (best effort: log out locally
        // even if the server cannot be reached).
        try {
            await apiFetch('/api/auth/logout', { method: 'POST', timeout: 5000 });
        } catch {
            /* ignore */
        }
        Session.clear();
        setFlash('تم تسجيل الخروج بنجاح');
        window.location.href = 'login.html';
    });
}

/**
 * Wire up every `.tab-button[data-tab]` to toggle its matching `.tab-content`
 * (WAI-ARIA tabs pattern: roving tabindex + arrow keys).
 */
function initTabs() {
    const buttons = [...document.querySelectorAll('.tab-button[data-tab]')];
    const contents = document.querySelectorAll('.tab-content');
    if (!buttons.length) return;

    function activate(button, { focus = false } = {}) {
        buttons.forEach((btn) => {
            const selected = btn === button;
            btn.classList.toggle('active', selected);
            btn.setAttribute('aria-selected', String(selected));
            btn.tabIndex = selected ? 0 : -1;
        });
        contents.forEach((content) => content.classList.toggle('active', content.id === button.dataset.tab));
        if (focus) button.focus();
        document.dispatchEvent(new CustomEvent('tabchange', { detail: button.dataset.tab }));
    }

    buttons.forEach((button) => {
        button.id ||= `tab-${button.dataset.tab}`;
        button.setAttribute('aria-controls', button.dataset.tab);
        const panel = document.getElementById(button.dataset.tab);
        if (panel) {
            panel.setAttribute('role', 'tabpanel');
            panel.setAttribute('aria-labelledby', button.id);
        }
        button.tabIndex = button.classList.contains('active') ? 0 : -1;
        button.addEventListener('click', () => activate(button));
        button.addEventListener('keydown', (event) => {
            const index = buttons.indexOf(button);
            // RTL: the "next" tab is to the left.
            const step = { ArrowLeft: 1, ArrowRight: -1 }[event.key];
            if (step) {
                event.preventDefault();
                activate(buttons[(index + step + buttons.length) % buttons.length], { focus: true });
            } else if (event.key === 'Home' || event.key === 'End') {
                event.preventDefault();
                activate(buttons[event.key === 'Home' ? 0 : buttons.length - 1], { focus: true });
            }
        });
    });
}

/**
 * Accessible confirmation dialog (replaces window.confirm).
 * Resolves to true when the user confirms, false otherwise (Esc, backdrop, cancel).
 */
function confirmDialog({ title, message, confirmText = 'تأكيد', cancelText = 'تراجع', destructive = false }) {
    return new Promise((resolve) => {
        const dialog = document.createElement('dialog');
        dialog.className = 'dialog';
        dialog.setAttribute('aria-labelledby', 'dialog-title');
        dialog.setAttribute('aria-describedby', 'dialog-message');
        dialog.innerHTML = `
            <h2 id="dialog-title" class="dialog__title">${escapeHtml(title)}</h2>
            <p id="dialog-message" class="dialog__message">${escapeHtml(message)}</p>
            <div class="dialog__actions">
                <button type="button" class="btn ${destructive ? 'btn-danger' : 'btn-primary'}" data-action="confirm">${escapeHtml(confirmText)}</button>
                <button type="button" class="btn btn-secondary" data-action="cancel">${escapeHtml(cancelText)}</button>
            </div>`;
        document.body.appendChild(dialog);

        let result = false;
        dialog.addEventListener('click', (event) => {
            const action = event.target.closest('[data-action]')?.dataset.action;
            if (action) {
                result = action === 'confirm';
                dialog.close();
            } else if (event.target === dialog) {
                dialog.close(); // click on the backdrop
            }
        });
        dialog.addEventListener('close', () => {
            dialog.remove();
            resolve(result);
        });

        dialog.showModal();
        // Safer default focus for destructive actions: the "back out" button.
        dialog.querySelector(destructive ? '[data-action="cancel"]' : '[data-action="confirm"]').focus();
    });
}

/** Banner shown while the browser reports no network connection. */
function initOfflineBanner() {
    const banner = document.createElement('div');
    banner.className = 'offline-banner';
    banner.setAttribute('role', 'status');
    banner.hidden = navigator.onLine;
    banner.textContent = 'أنت غير متصل بالإنترنت حاليًا — قد لا تكون البيانات المعروضة محدّثة.';
    document.body.prepend(banner);

    window.addEventListener('offline', () => {
        banner.hidden = false;
    });
    window.addEventListener('online', () => {
        banner.hidden = true;
        showNote('عاد الاتصال بالإنترنت', 'success');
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
    initOfflineBanner();
    initTabs();
    initDataLinks();
});
