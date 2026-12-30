"""Initial data loaded into a fresh database.

The halls mirror the rooms drawn on the floor maps in ``frontend/map.html``.
The two accounts are **demo accounts** with published passwords: turn them off
with ``SEED_DEMO_USERS=0`` (or ``init-db --no-demo``) for real use.
"""
from __future__ import annotations

# (corridor, floor, {hall_id: capacity})
_HALLS_BY_CORRIDOR: list[tuple[int, str, dict[str, int]]] = [
    # --- Ground floor -------------------------------------------------------
    (300, "G", {"304": 50, "306": 50, "307": 50, "308": 50, "309": 50,
                "310": 50, "311": 50, "313": 50}),
    (400, "G", {"405": 50, "406": 50, "407": 50, "408": 50, "410": 50}),
    (500, "G", {"507": 50, "508": 50, "510": 50, "511": 50, "512": 50}),
    (600, "G", {"601": 50, "602": 50}),
    # --- First floor --------------------------------------------------------
    (1200, "F1", {"1202": 30, "1204": 50, "1206": 30, "1208": 50, "1210": 50,
                  "1211": 30, "1212": 30, "1213": 30, "1214": 30, "1215": 30,
                  "1216": 30, "1220": 50}),
    (1300, "F1", {"1302": 30, "1304": 50, "1306": 30, "1308": 50, "1310": 50,
                  "1311": 30, "1312": 30, "1313": 30, "1314": 30, "1315": 30,
                  "1316": 30, "1320": 50}),
    (1400, "F1", {"1402": 30, "1404": 50, "1406": 30, "1408": 50, "1410": 50,
                  "1411": 30, "1412": 30, "1420": 30}),
    (1500, "F1", {"1508": 30, "1509": 30, "1528": 50, "1530": 50, "1531": 50,
                  "1532": 50, "1533": 50}),
]

HALLS: list[dict] = [
    {"id": hall_id, "capacity": capacity, "corridor": corridor, "floor": floor}
    for corridor, floor, halls in _HALLS_BY_CORRIDOR
    for hall_id, capacity in halls.items()
]

DEMO_USERS: list[dict] = [
    {
        "name": "د. أحمد العتيبي",
        "email": "teacher@demo.local",
        "password": "teacher123",
        "university_id": "1000000001",
    },
    {
        "name": "د. سارة الحربي",
        "email": "teacher2@demo.local",
        "password": "teacher123",
        "university_id": "1000000002",
    },
]

# (hall_id, user email, working-day index 0=Sunday…4=Thursday, start hour, duration, purpose)
DEMO_BOOKINGS: list[tuple[str, str, int, int, int, str]] = [
    ("1204", "teacher@demo.local", 1, 9, 2, "محاضرة تعويضية - برمجة الويب"),
    ("1204", "teacher2@demo.local", 2, 13, 1, "اجتماع لجنة الجداول"),
    ("1204", "teacher@demo.local", 3, 10, 3, "اختبار فصلي - قواعد البيانات"),
    ("1310", "teacher2@demo.local", 4, 8, 2, "ورشة عمل"),
    ("405", "teacher@demo.local", 2, 11, 2, "ساعات مكتبية"),
]
