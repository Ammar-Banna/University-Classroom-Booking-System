"""Messages in Arabic (the default) and English.

The Arabic text is the key: ``_("القاعة غير موجودة")`` returns it unchanged, or
its English version when the request asks for English (``Accept-Language: en``,
which the frontend always sets to the language of the page).
"""
from __future__ import annotations

from flask import has_request_context, request

ENGLISH: dict[str, str] = {
    # Requests
    "صيغة الطلب غير صحيحة (JSON مطلوب)": "Invalid request format (JSON required)",
    "قيمة غير صالحة للحقل {field}": "Invalid value for the field {field}",
    "حجم الطلب أكبر من المسموح": "The request is larger than allowed",
    "العنوان المطلوب غير موجود": "That address does not exist",
    "هذا العنوان لا يدعم العملية المطلوبة": "That address does not support this operation",
    "تعذّر تنفيذ الطلب": "The request could not be completed",
    "حدث خطأ غير متوقع في الخادم": "Something went wrong on the server",
    "طلبات كثيرة خلال وقت قصير. الرجاء الانتظار قليلاً ثم المحاولة.":
        "Too many requests in a short time. Wait a moment, then try again.",
    "محاولات كثيرة جداً. الرجاء المحاولة بعد {minutes} دقيقة.":
        "Too many attempts. Try again in {minutes} min.",
    # Accounts
    "الرجاء إدخال البريد الإلكتروني وكلمة المرور": "Enter your email and password",
    "البريد الإلكتروني أو كلمة المرور غير صحيحة": "Incorrect email or password",
    "تم إيقاف تسجيل الدخول لهذا الحساب مؤقتاً بسبب محاولات خاطئة متكررة. حاول بعد {minutes} دقيقة.":
        "Sign-in to this account is paused after repeated failed attempts. Try again in {minutes} min.",
    "انتهت الجلسة أو لم يتم تسجيل الدخول. الرجاء تسجيل الدخول مجدداً.":
        "Your session has ended or you are not signed in. Sign in again.",
    "تم تسجيل الخروج": "Signed out",
    # Rooms & schedule
    "القاعة غير موجودة": "Room not found",
    "الأسبوع المطلوب خارج نطاق الحجز المسموح": "That week is outside the booking period",
    "الأحد": "Sunday",
    "الإثنين": "Monday",
    "الثلاثاء": "Tuesday",
    "الأربعاء": "Wednesday",
    "الخميس": "Thursday",
    # Bookings
    "تاريخ الحجز غير صالح": "Invalid booking date",
    "الرجاء كتابة الغرض من الحجز": "Enter the purpose of the booking",
    "الغرض من الحجز يجب ألا يتجاوز {limit} حرفاً": "The purpose must be {limit} characters or fewer",
    "مدة الحجز يجب أن تكون بين 1 و {limit} ساعات": "A booking must last between 1 and {limit} hours",
    "وقت بداية الحجز خارج ساعات الدوام": "The start time is outside working hours",
    "مدة الحجز تتجاوز نهاية ساعات الدوام": "The booking runs past the end of working hours",
    "لا يمكن الحجز في أيام الإجازة الأسبوعية": "Rooms cannot be booked at the weekend",
    "لا يمكن الحجز في وقت مضى": "That time has already passed",
    "تاريخ الحجز أبعد من الفترة المسموح بها": "That date is beyond the booking period",
    "تجاوزت الحد الأقصى للحجوزات القادمة ({limit} ساعة). لديك {used} ساعة محجوزة؛ ألغِ بعضها أو انتظر حتى تنتهي.":
        "This would exceed your limit of {limit} upcoming hours (already booked: {used}). "
        "Cancel a booking or wait until one ends.",
    "بعض الساعات المطلوبة محجوزة بالفعل، الرجاء اختيار وقت آخر":
        "Some of those hours are already booked. Choose another time.",
    "تم الحجز بنجاح": "Room booked",
    "الحجز غير موجود": "Booking not found",
    "لا تملك صلاحية إلغاء هذا الحجز": "You can only cancel your own bookings",
    "لا يمكن إلغاء حجز انتهى وقته": "A booking that has passed cannot be cancelled",
    "تم إلغاء الحجز بنجاح": "Booking cancelled",
}


def wants_english() -> bool:
    return has_request_context() and request.accept_languages.best_match(["ar", "en"], "ar") == "en"


def translate(message: str, **params: object) -> str:
    text = ENGLISH[message] if wants_english() else message
    return text.format(**params) if params else text
