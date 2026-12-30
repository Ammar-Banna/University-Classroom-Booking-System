"""Reading and validating request data, shared by the API modules."""
from __future__ import annotations

import json
import sqlite3
import unicodedata

from flask import Response, current_app, request

from .. import ratelimit
from ..database import get_db
from ..errors import ApiError
from ..i18n import translate as _


def json_body() -> dict:
    """The request's JSON object, or a 400 error."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not _is_valid_unicode(data):
        raise ApiError(_("صيغة الطلب غير صحيحة (JSON مطلوب)"), 400)
    return data


def _is_valid_unicode(data: dict) -> bool:
    """JSON can smuggle in half of a surrogate pair, which cannot be stored or hashed."""
    try:
        json.dumps(data, ensure_ascii=False).encode()
    except UnicodeEncodeError:
        return False
    return True


def as_int(value: object, field: str) -> int:
    """Accept ``3``, ``3.0`` or ``"3"``; refuse ``3.5``, ``true``, infinity and the rest."""
    try:
        if isinstance(value, bool) or (isinstance(value, float) and not value.is_integer()):
            raise ValueError
        return int(value)
    except (TypeError, ValueError, OverflowError):
        raise ApiError(_("قيمة غير صالحة للحقل {field}", field=field), 400) from None


def as_text(value: object, field: str) -> str:
    """Trimmed text without control characters; empty if nothing in it is visible."""
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ApiError(_("قيمة غير صالحة للحقل {field}", field=field), 400)
    text = "".join(char for char in value if char in "\n\t" or unicodedata.category(char) != "Cc").strip()
    # Categories C* (control, invisible) and Z* (spaces) show nothing on screen.
    return text if any(unicodedata.category(char)[0] not in "CZ" for char in text) else ""


def get_hall_or_404(hall_id: str) -> sqlite3.Row:
    hall = get_db().execute(
        "SELECT id, capacity, corridor, floor FROM halls WHERE id = ?", (hall_id,)
    ).fetchone()
    if hall is None:
        raise ApiError(_("القاعة غير موجودة"), 404)
    return hall


def no_store(response: Response) -> Response:
    """Forbid caching: the answer is personal or must always be live."""
    response.headers["Cache-Control"] = "no-store"
    return response


def check_write_rate(user_id: int) -> None:
    """Count one booking or cancellation; 429 when the user sends too many."""
    if not ratelimit.enabled():
        return
    window = ratelimit.hit("write", str(user_id), window=60)
    if window.count > current_app.config["WRITE_LIMIT_PER_USER_PER_MINUTE"]:
        raise ratelimit.too_many(window.retry_after, _("طلبات كثيرة خلال وقت قصير. الرجاء الانتظار قليلاً ثم المحاولة."))
