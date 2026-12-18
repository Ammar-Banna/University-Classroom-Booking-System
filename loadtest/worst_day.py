"""Worst-day contention simulation: everyone fights over the same resources at once.

    python loadtest/worst_day.py http://127.0.0.1:5000 [users=200]

Requires the users created by seed_users.py. Checks the invariants that must
never break, whatever the load:
  1. one hour of one hall is never booked twice,
  2. a multi-hour booking is all-or-nothing (no partial rows),
  3. no request ends in a 5xx / dropped connection,
  4. no user exceeds the booking quota, even with parallel requests.
"""
import json
import statistics
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import Counter

BASE = sys.argv[1].rstrip("/") + "/api"
USERS = int(sys.argv[2]) if len(sys.argv) > 2 else 200
SERVER_ERRORS = []  # every 5xx or dropped connection, from any scenario


def call(path, body=None, token=None, method=None):
    result = _call(path, body, token, method)
    if result[0] >= 500 or result[0] < 0:
        SERVER_ERRORS.append((path, result[0], result[1]))
    return result


def _call(path, body=None, token=None, method=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, json.load(resp), time.perf_counter() - start
    except urllib.error.HTTPError as err:
        try:
            payload = json.load(err)
        except Exception:
            payload = {}
        return err.code, payload, time.perf_counter() - start
    except Exception as err:  # connection reset, timeout…
        return -1, {"error": repr(err)}, time.perf_counter() - start


def burst(n, fn):
    results = [None] * n
    barrier = threading.Barrier(n)

    def worker(i):
        barrier.wait()
        results[i] = fn(i)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results


def summary(label, results):
    codes = Counter(code for code, _, _ in results)
    lat = sorted(r[2] for r in results)
    p95 = lat[max(0, int(len(lat) * 0.95) - 1)]
    print(f"{label:<48} {dict(codes)}  p50={statistics.median(lat)*1000:.0f}ms  p95={p95*1000:.0f}ms  max={lat[-1]*1000:.0f}ms")
    return codes


def main():
    failures = []
    print(f"Signing in {USERS} users …")
    tokens = [r[1].get("token") for r in burst(USERS, lambda i: call(
        "/auth/login", {"email": f"load{i + 1}@test.local", "password": "loadtest"}))]
    if not all(tokens):
        sys.exit("Some logins failed — did you run seed_users.py (and raise the login rate limit for the test)?")

    schedule = call("/halls/1530/schedule?week_offset=1", token=tokens[0])[1]
    tuesday = schedule["days"][2]["date"]
    wednesday = schedule["days"][3]["date"]

    # 1. Everyone wants the SAME hour.
    codes = summary(f"1) {USERS} users → same hall/hour", burst(USERS, lambda i: call(
        "/bookings", {"hall_id": "1530", "date": tuesday, "start_hour": 10, "duration": 1, "purpose": "x"}, tokens[i])))
    if codes.get(201) != 1:
        failures.append(f"same-slot race produced {codes.get(201)} winners (expected 1)")

    # 2. Overlapping multi-hour bookings: 08-11, 09-12, 10-13 … all at once.
    codes = summary(f"2) {USERS} overlapping 3-hour bookings", burst(USERS, lambda i: call(
        "/bookings", {"hall_id": "1531", "date": tuesday, "start_hour": 8 + i % 9, "duration": 3, "purpose": "x"},
        tokens[i])))

    # 3. Cancel + re-book the same slot concurrently.
    first = call("/bookings", {"hall_id": "1532", "date": wednesday, "start_hour": 14, "duration": 1, "purpose": "x"},
                 tokens[0])
    booking_id = first[1].get("booking_ids", [None])[0]
    codes = summary("3) cancel vs. 50 re-bookers on same slot", burst(51, lambda i: call(
        f"/bookings/{booking_id}", method="DELETE", token=tokens[0]) if i == 0 else call(
        "/bookings", {"hall_id": "1532", "date": wednesday, "start_hour": 14, "duration": 1, "purpose": "x"},
        tokens[i])))

    # 4. One user fires 12 parallel 3-hour requests at different halls (36h > quota).
    halls = [h["id"] for h in call("/halls")[1]["halls"]][:12]
    quota_user = tokens[-1]
    summary("4) 1 user, 12 parallel 3h bookings (quota)", burst(12, lambda i: call(
        "/bookings", {"hall_id": halls[i], "date": wednesday, "start_hour": 8, "duration": 3, "purpose": "x"},
        quota_user)))
    me = call("/auth/me", token=quota_user)[1]
    quota = me.get("booking_quota")
    if quota and quota["limit"] is not None and quota["used"] > quota["limit"]:
        failures.append(f"quota exceeded: {quota['used']} > {quota['limit']}")
    print(f"   quota after race: {quota}")

    # 5. Read storm: every user loads a schedule at the same instant.
    summary(f"5) {USERS} simultaneous schedule reads", burst(USERS, lambda i: call(
        f"/halls/{['1204', '1206', '1530'][i % 3]}/schedule?week_offset={i % 4}", token=tokens[i])))

    # Invariants checked against the API itself.
    admin = call("/auth/login", {"email": "admin@demo.local", "password": "admin123"})[1].get("token")
    for hall in ("1530", "1531", "1532"):
        data = call(f"/halls/{hall}/schedule?week_offset=1", token=admin)[1]
        groups = Counter(s["booking"]["group_id"] for d in data["days"] for s in d["slots"] if s.get("booking"))
        print(f"   hall {hall}: {sum(groups.values())} booked hours in {len(groups)} bookings")
        if hall == "1531" and any(size != 3 for size in groups.values()):
            failures.append(f"partial multi-hour booking in hall 1531: {dict(groups)}")
    if SERVER_ERRORS:
        failures.append(f"{len(SERVER_ERRORS)} server errors, e.g. {SERVER_ERRORS[:2]}")

    print("\nRESULT:", "PASS ✅" if not failures else "FAIL ❌ " + "; ".join(failures))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
