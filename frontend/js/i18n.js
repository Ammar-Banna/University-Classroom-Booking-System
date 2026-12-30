/**
 * i18n.js — Arabic (default) and English.
 *
 * Loaded first in the <head> of every page, so the language and direction are
 * set before anything is drawn. Arabic is the source text: the HTML is written
 * in Arabic and EN maps each Arabic string to English. Static text is swapped
 * once when the page is parsed; scripts call t('نص عربي', { name: value }).
 *
 * Long documents (privacy.html) carry both versions in [data-lang] blocks.
 * backend/tests/test_i18n.py fails when a string has no English version.
 */
const EN = /* EN-BEGIN (strict JSON: the test suite parses it) */ {
    "نظام حجز القاعات": "Classroom Booking",
    "جامعة حفر الباطن": "University of Hafr Al Batin",
    "نظام إلكتروني لاستعراض وحجز القاعات الدراسية في جامعة حفر الباطن": "Browse and book classrooms at the University of Hafr Al Batin",
    "تخطَّ إلى المحتوى": "Skip to content",
    "التنقل الرئيسي": "Main navigation",
    "الرئيسية": "Home",
    "الخريطة": "Map",
    "القاعات": "Rooms",
    "روابط التذييل": "Footer links",
    "© 2025 Ammar Banna — مشروع مستقل، غير تابع رسميًا للجامعة.": "© 2025 Ammar Banna. An independent project, not officially affiliated with the university.",
    "سياسة الخصوصية": "Privacy policy",
    "تسجيل الدخول": "Sign in",
    "تسجيل الخروج": "Sign out",
    "تم تسجيل الخروج بنجاح": "Signed out",

    "نظام إدارة وحجز القاعات": "Find a room. Book it in seconds.",
    "انطلاقًا من سعينا لتسهيل الإجراءات الأكاديمية والإدارية، يقدّم هذا النظام خدمة إلكترونية متكاملة تتيح لمنسوبي الجامعة استعراض وجدولة وحجز القاعات الدراسية وقاعات الاجتماعات والمعامل بكفاءة عالية.": "University staff can see which classrooms, meeting rooms and labs are free, and book them online for the current week or the weeks ahead.",
    "خرائط تفاعلية للطوابق": "Interactive floor maps",
    "جدول أسبوعي لكل قاعة": "A weekly schedule for every room",
    "حجز فوري بدون تعارض": "Instant booking, no clashes",
    "معاينة لخريطة القاعات الدراسية": "Preview of the classroom map",
    "معاينة لجدول القاعات الدراسية": "Preview of the classroom list",
    "ابدأ الآن": "Get started",
    "خريطة القاعات": "Room map",
    "جدول القاعات": "Room list",

    "البريد الإلكتروني": "Email",
    "كلمة المرور": "Password",
    "نسيت كلمة المرور؟": "Forgot your password?",
    "لإعادة تعيين كلمة المرور، الرجاء التواصل مع إدارة النظام.": "To reset your password, contact the people who run this system.",
    "أهلاً بك، {name}!": "Welcome, {name}!",
    "الرجاء تسجيل الدخول أولاً للوصول إلى هذه الصفحة.": "Sign in first to open this page.",

    "خرائط القاعات": "Room maps",
    "الطوابق": "Floors",
    "الطابق الأول": "First floor",
    "الطابق الأرضي": "Ground floor",
    "مخطط الطابق الأول": "First-floor plan",
    "مخطط الطابق الأرضي": "Ground-floor plan",
    "الانتقال لجدول القاعات": "Go to the room list",
    "الانتقال لخريطة القاعات": "Go to the room map",

    "قائمة القاعات": "Rooms",
    "ابحث عن قاعة": "Search for a room",
    "ابحث برقم القاعة أو الممر…": "Search by room or corridor number…",
    "السعة الدنيا": "Minimum capacity",
    "كل السعات": "Any capacity",
    "50 طالبًا فأكثر": "50 students or more",
    "شوهدت مؤخرًا": "Recently viewed",
    "لا توجد قاعات مطابقة": "No matching rooms",
    "جرّب رقمًا آخر أو أزل عامل تصفية السعة.": "Try another number, or remove the capacity filter.",
    "مسح البحث": "Clear search",
    "قاعات ممر 300": "Corridor 300",
    "قاعات ممر 400": "Corridor 400",
    "قاعات ممر 500": "Corridor 500",
    "قاعات ممر 600": "Corridor 600",
    "قاعات ممر 1200": "Corridor 1200",
    "قاعات ممر 1300": "Corridor 1300",
    "قاعات ممر 1400": "Corridor 1400",
    "قاعات ممر 1500": "Corridor 1500",
    "خطأ في الاتصال بالخادم": "Could not reach the server",
    "إعادة المحاولة": "Try again",
    "قاعة {id}": "Room {id}",
    "السعة الاستيعابية": "Capacity",
    "طالب": "students",
    "تفاصيل وحجز القاعة {id}": "Details and booking for room {id}",
    "تفاصيل / حجز": "View / book",
    "{n} قاعة مطابقة": "Matching rooms: {n}",

    "تفاصيل القاعة": "Room details",
    "تفاصيل القاعة:": "Room",
    "السعة الاستيعابية:": "Capacity:",
    "الموقع:": "Location:",
    "العودة لخريطة القاعات": "Back to the room map",
    "العودة لجدول القاعات": "Back to the room list",
    "العودة لقائمة القاعات": "Back to the room list",
    "الأسبوع السابق": "Previous week",
    "الأسبوع الحالي": "This week",
    "الأسبوع القادم": "Next week",
    "بعد أسبوعين": "In 2 weeks",
    "بعد {n} أسابيع": "In {n} weeks",
    "دليل الألوان": "Colour key",
    "متاح": "Available",
    "حجزي (قابل للإلغاء)": "My booking (can be cancelled)",
    "محجوز": "Booked",
    "انتهى الوقت": "Passed",
    "الوقت": "Time",
    "الأحد": "Sunday",
    "الإثنين": "Monday",
    "الثلاثاء": "Tuesday",
    "الأربعاء": "Wednesday",
    "الخميس": "Thursday",
    "القاعة غير محددة": "No room selected",
    "الرجاء اختيار قاعة من القائمة أو الخريطة.": "Choose a room from the list or the map.",
    "القاعة {id}": "Room {id}",
    "{n} طالب": "{n} students",
    "{floor} — ممر {corridor}": "{floor}, corridor {corridor}",
    "{day} {date}، {time}": "{day} {date}, {time}",
    "إلغاء حجزك، {when}": "Cancel your booking, {when}",
    "إلغاء الحجز": "Cancel",
    "حجز {when}": "Book {when}",
    "حجز": "Book",
    "لا يمكن عرض الأسابيع السابقة": "Past weeks are not available",
    "يمكن الحجز حتى {n} أسابيع قادمة فقط": "Rooms can be booked up to {n} weeks ahead",
    "القاعة غير موجودة": "Room not found",
    "الرجاء التأكد من الرابط والمحاولة مرة أخرى.": "Check the link and try again.",
    "تعذّر تحميل بيانات القاعة": "Could not load this room",
    "إلغاء الحجز؟": "Cancel this booking?",
    "سيتم إلغاء حجزك ({when}). لا يمكن التراجع عن هذا الإجراء.": "Your booking ({when}) will be cancelled. This cannot be undone.",
    "نعم، ألغِ الحجز": "Yes, cancel it",
    "تم إلغاء الحجز بنجاح": "Booking cancelled",
    "هذا الحجز أُلغي مسبقًا": "This booking was already cancelled",

    "نموذج الحجز": "Book a room",
    "نموذج حجز القاعة": "Book room",
    "اسم الحاجز": "Booked by",
    "الرقم الجامعي / الوظيفي": "University / staff ID",
    "مدة الحجز": "Duration",
    "الغرض من الحجز": "Purpose",
    "مثال: محاضرة تعويضية لمادة...": "For example: make-up lecture for…",
    "تأكيد الحجز": "Book room",
    "إلغاء": "Cancel",
    "ساعة واحدة": "1 hour",
    "ساعتان": "2 hours",
    "{n} ساعات": "{n} hours",
    "رابط الحجز غير صالح، الرجاء اختيار الوقت من جدول القاعة.": "That booking link is not valid. Choose a time from the room's schedule.",
    "استنفدت الحد الأقصى ({limit} ساعة من الحجوزات القادمة). ألغِ حجزًا قائمًا لتتمكن من الحجز.": "You have reached the limit of {limit} upcoming hours. Cancel a booking to make a new one.",
    "رصيدك المتاح: {remaining} من {limit} ساعة للحجوزات القادمة.": "Upcoming hours you can still book: {remaining} of {limit}.",
    "الرجاء كتابة الغرض من الحجز.": "Enter the purpose of the booking.",
    "تم تأكيد حجزك لقاعة {id} بنجاح!": "Room {id} is booked for you.",

    "تعذّر تحميل نموذج الحجز": "Could not load the booking form",

    "حجوزاتي": "My bookings",
    "حجوزاتي القادمة": "My upcoming bookings",
    "حجزت {used} من {limit} ساعة متاحة لك.": "You have booked {used} of your {limit} hours.",
    "لا توجد حجوزات قادمة": "No upcoming bookings",
    "اختر قاعة ووقتًا، وسيظهر حجزك هنا.": "Choose a room and a time, and your booking will appear here.",
    "{room}، {day}، {time}": "{room}, {day}, {time}",
    "تصفّح القاعات": "Browse rooms",
    "تعذّر تحميل حجوزاتك": "Could not load your bookings",

    "يحتاج هذا الموقع إلى تفعيل JavaScript في المتصفح.": "This site needs JavaScript to be turned on in the browser.",
    "تأكيد": "Confirm",
    "تراجع": "Go back",
    "أنت غير متصل بالإنترنت حاليًا — قد لا تكون البيانات المعروضة محدّثة.": "You are offline. What you see may be out of date.",
    "عاد الاتصال بالإنترنت": "You are back online",
    "حاول مجددًا بعد {n} ثانية.": "Try again in {n} seconds.",
    "حاول مجددًا بعد {n} دقيقة.": "Try again in {n} min.",
    "استغرق الخادم وقتًا أطول من المعتاد. تحقق من الاتصال ثم أعد المحاولة.": "The server is taking too long. Check your connection, then try again.",
    "لا يوجد اتصال بالإنترنت. أعد المحاولة بعد عودة الاتصال.": "You are offline. Try again when you are connected.",
    "تعذّر الاتصال بالخادم. تأكد من تشغيل الخادم ثم أعد المحاولة.": "Could not reach the server. Try again in a moment.",
    "انتهت الجلسة، الرجاء تسجيل الدخول مجدداً.": "Your session has ended. Sign in again.",
    "طلبات كثيرة في وقت قصير.": "Too many requests in a short time.",
    "حجم البيانات المرسلة أكبر من المسموح.": "The data sent is larger than allowed.",
    "حدث خطأ في الخادم. حاول مرة أخرى بعد قليل.": "Something went wrong on the server. Try again shortly.",
    "خطأ غير متوقع ({status})": "Unexpected error ({status})",
    "ص": "AM",
    "م": "PM",
    "من {from} إلى {to}": "{from} to {to}"
} /* EN-END */;

const LANG_KEY = 'classroomBooking.lang';

const LANG = (() => {
    try {
        return localStorage.getItem(LANG_KEY) === 'en' ? 'en' : 'ar';
    } catch {
        return 'ar'; // storage disabled
    }
})();

document.documentElement.lang = LANG;
document.documentElement.dir = LANG === 'ar' ? 'rtl' : 'ltr';

/** Translate an Arabic source string and fill its {placeholders}. */
function t(text, params = {}) {
    const template = LANG === 'en' ? (EN[text] ?? text) : text;
    return template.replace(/\{(\w+)\}/g, (match, name) => (name in params ? String(params[name]) : match));
}

/** Switch language and redraw the page. Pages can save drafts on the event. */
function setLanguage(lang) {
    document.dispatchEvent(new CustomEvent('beforelanguagechange'));
    try {
        localStorage.setItem(LANG_KEY, lang);
    } catch {
        /* storage disabled: the choice cannot be kept */
    }
    window.location.reload();
}

/** Swap the static Arabic text and labels of the page for English. */
function translateDocument() {
    const lookup = (value) => EN[value.replace(/\s+/g, ' ').trim()];

    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
        const node = walker.currentNode;
        const english = lookup(node.data);
        if (english) node.data = node.data.replace(/\S[\s\S]*\S|\S/, () => english);
    }
    document.querySelectorAll('[title], [aria-label], [placeholder], [alt], meta[content]').forEach((element) => {
        ['title', 'aria-label', 'placeholder', 'alt', 'content'].forEach((name) => {
            const english = element.hasAttribute(name) && lookup(element.getAttribute(name));
            if (english) element.setAttribute(name, english);
        });
    });
    document.title = document.title.split(' | ').map((part) => t(part)).join(' | ');
}

if (LANG === 'en') {
    // Keep the page hidden until it is translated, so Arabic never flashes.
    document.documentElement.classList.add('is-translating');
    document.addEventListener('DOMContentLoaded', () => {
        try {
            translateDocument();
        } finally {
            document.documentElement.classList.remove('is-translating');
        }
    });
}
