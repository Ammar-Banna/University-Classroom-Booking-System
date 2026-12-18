"""Create N throw-away teacher accounts for load testing.

    python loadtest/seed_users.py <database-path> [count]

Accounts: load1@test.local … loadN@test.local, password "loadtest".
Never run this against a production database.
"""
import sqlite3
import sys

from werkzeug.security import generate_password_hash

path = sys.argv[1]
count = int(sys.argv[2]) if len(sys.argv) > 2 else 300
password_hash = generate_password_hash("loadtest")
db = sqlite3.connect(path)
db.executemany(
    "INSERT OR IGNORE INTO users (name, email, password_hash, university_id, role) VALUES (?, ?, ?, ?, 'teacher')",
    [(f"مستخدم اختبار {i}", f"load{i}@test.local", password_hash, f"9{i:09d}") for i in range(1, count + 1)],
)
db.commit()
print(f"{count} load-test users ready in {path}")
