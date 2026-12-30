/**
 * login.js — sign-in form (login.html).
 */
document.addEventListener('DOMContentLoaded', () => {
    if (Session.user) {
        window.location.replace('rooms.html'); // already signed in
        return;
    }

    const form = document.querySelector('.login-form');
    const submitButton = form.querySelector('button[type="submit"]');

    document.querySelector('.forgot-password').addEventListener('click', (event) => {
        event.preventDefault();
        showNote(t('لإعادة تعيين كلمة المرور، الرجاء التواصل مع إدارة النظام.'));
    });

    form.addEventListener('submit', async (event) => {
        event.preventDefault();
        submitButton.disabled = true;

        try {
            const { token, user } = await apiFetch('/api/auth/login', {
                method: 'POST',
                auth: false,
                body: {
                    email: document.getElementById('email').value.trim(),
                    password: document.getElementById('password').value,
                },
            });

            Session.save(token, user);
            setFlash(t('أهلاً بك، {name}!', { name: user.name }));

            // Go back to the page the user originally wanted, if any.
            const redirectUrl = sessionStorage.getItem('redirectUrl');
            sessionStorage.removeItem('redirectUrl');
            window.location.href = redirectUrl || 'rooms.html';
        } catch (error) {
            showNote(error.message, 'error');
            submitButton.disabled = false;
        }
    });
});
