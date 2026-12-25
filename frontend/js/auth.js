/**
 * auth.js — page guard for protected pages.
 *
 * Included in the <head> of pages that require a signed-in user so the
 * redirect happens before the page renders. It runs before api.js, so it
 * reads localStorage directly (same key as Session in api.js). i18n.js comes first.
 */
(function guardProtectedPage() {
    let session = null;
    try {
        session = JSON.parse(localStorage.getItem('classroomBooking.session'));
    } catch {
        session = null;
    }

    if (!session || !session.token) {
        sessionStorage.setItem('redirectUrl', window.location.href);
        sessionStorage.setItem('flashMessage', t('الرجاء تسجيل الدخول أولاً للوصول إلى هذه الصفحة.'));
        window.location.replace('login.html');
    }
})();
