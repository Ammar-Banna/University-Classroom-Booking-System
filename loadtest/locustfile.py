"""Realistic mixed traffic for the booking system.

    locust -f loadtest/locustfile.py --headless -u 200 -r 20 -t 60s --host http://127.0.0.1:5000

Each simulated user signs in with its own account (see seed_users.py),
browses halls and schedules (most traffic), and sometimes books or cancels.
"""
import itertools
import random

from locust import HttpUser, between, task

_ids = itertools.count(1)
HALLS = ["1204", "1206", "1208", "1310", "405", "304", "1530", "601"]


class Teacher(HttpUser):
    wait_time = between(1, 3)

    def on_start(self):
        n = next(_ids)
        r = self.client.post("/api/auth/login", json={"email": f"load{n}@test.local", "password": "loadtest"},
                             name="POST /api/auth/login")
        self.headers = {"Authorization": f"Bearer {r.json().get('token', '')}"} if r.ok else {}
        self.my_bookings = []

    @task(2)
    def list_halls(self):
        self.client.get("/api/halls", name="GET /api/halls")

    @task(6)
    def view_schedule(self):
        hall = random.choice(HALLS)
        week = random.randint(0, 3)
        self.client.get(f"/api/halls/{hall}/schedule?week_offset={week}", headers=self.headers,
                        name="GET /api/halls/[id]/schedule")

    @task(1)
    def book_and_maybe_cancel(self):
        hall = random.choice(HALLS)
        r = self.client.get(f"/api/halls/{hall}/schedule?week_offset=1", headers=self.headers,
                            name="GET /api/halls/[id]/schedule")
        if not r.ok:
            return
        free = [(d["date"], s["hour"]) for d in r.json()["days"] for s in d["slots"] if s["status"] == "available"]
        if not free:
            return
        date, hour = random.choice(free)
        with self.client.post("/api/bookings", headers=self.headers, name="POST /api/bookings", catch_response=True,
                              json={"hall_id": hall, "date": date, "start_hour": hour, "duration": 1,
                                    "purpose": "اختبار حمل"}) as resp:
            if resp.status_code in (201, 409, 429) or (resp.status_code == 400 and "حصة" in resp.text):
                resp.success()  # losing a race / hitting a limit is correct behaviour, not an error
            if resp.status_code == 201:
                self.my_bookings.extend(resp.json()["booking_ids"])
        if self.my_bookings and random.random() < 0.5:
            self.client.delete(f"/api/bookings/{self.my_bookings.pop()}", headers=self.headers,
                               name="DELETE /api/bookings/[id]")
