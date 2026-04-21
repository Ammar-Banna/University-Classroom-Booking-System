// frontend/js/auth.js
(function() {
    const currentUser = localStorage.getItem('currentUser');
    
    // الصفحات التي لا تحتاج حماية
    const publicPages = ['/', '/index.html', '/login.html'];

    // التحقق من المسار الحالي
    const currentPath = window.location.pathname;
    
    // دالة بسيطة للتأكد ما إذا كانت الصفحة عامة (تتجاهل المسارات الفرعية البسيطة)
    const isPublic = publicPages.some(page => currentPath.endsWith(page)) || currentPath === '/';

    if (!currentUser && !isPublic) {
        // --- التعديل هنا: حفظ الرابط الحالي قبل الطرد ---
        sessionStorage.setItem('redirectUrl', window.location.href);
        
        sessionStorage.setItem('flashMessage','الرجاء تسجيل الدخول أولاً للوصول إلى هذه الصفحة.');
        window.location.href = 'login.html';
    }
})();