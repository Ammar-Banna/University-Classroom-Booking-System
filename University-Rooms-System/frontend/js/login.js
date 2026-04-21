// frontend/js/login.js
document.addEventListener('DOMContentLoaded', () => {
    const loginForm = document.querySelector('.login-form');

    if (loginForm) {
        loginForm.addEventListener('submit', async (event) => {
            event.preventDefault();

            const email = document.getElementById('email').value;
            const password = document.getElementById('password').value;

            try {
                const response = await fetch('http://localhost:5000/api/login', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ email, password })
                });

                const data = await response.json();

                if (!response.ok) {
                    throw new Error(data.error || 'فشل في تسجيل الدخول');
                }

                // حفظ بيانات المستخدم
                localStorage.setItem('currentUser', JSON.stringify(data));
                
                // حفظ رسالة الترحيب (لتظهر في الصفحة التالية)
                sessionStorage.setItem('flashMessage', `أهلاً بك، ${data.name}!`);

                // --- التعديل هنا: التوجيه الذكي ---
                // 1. تحقق هل هناك رابط محفوظ كان المستخدم يريد الذهاب إليه؟
                const redirectUrl = sessionStorage.getItem('redirectUrl');

                if (redirectUrl) {
                    // 2. نعم، أعده إلى تلك الصفحة
                    window.location.href = redirectUrl;
                    sessionStorage.removeItem('redirectUrl'); // تنظيف الذاكرة
                } else {
                    // 3. لا، هذا دخول عادي، وجهه إلى الصفحة الرئيسية للنظام
                    window.location.href = 'rooms.html';
                }

            } catch (error) {
                console.error('Login failed:', error);
                alert(`خطأ: ${error.message}`);
            }
        });
    }
});