"""Deploy the current commit to PythonAnywhere and prove it works, with no console.

Run by .github/workflows/deploy-pythonanywhere.yml. PythonAnywhere's API can
create a console but cannot run commands in it until someone opens it in a
browser, so this deploy never uses one. It works through the files API:

1. Find what the server runs: ~/.rooms-deploy/deployed_sha, or, the first
   time, the commit of the server's git checkout.
2. Diff that commit against this one (git, on the runner). Before writing
   anything, read every file about to change from the server and refuse if
   one was edited by hand there. Keep what was read, for rollback.
3. Copy the database files to ~/.rooms-deploy/ (the newest 5 are kept).
4. Upload the changed files, delete the removed ones, record the new commit.
5. Reload the web app, then verify: /api/health must say ok, and the
   published demo account must log in (no logout: that would revoke the
   shared account's tokens).
6. If any step after the first write fails, put back exactly the bytes the
   server had, reload, verify again, and exit non-zero so the workflow alerts.

It never touches the WSGI file, SECRET_KEY (backend/instance/) or the
database contents. If backend/requirements.txt changed it stops before any
write, because pip needs a console: install by hand, then re-run with
"requirements installed" ticked.

DEPLOY_MODE=probe only checks that the API behaves as this script expects
(it writes and deletes a scratch folder under ~/.rooms-deploy/).

Secrets come from the environment only; nothing secret is printed.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

USER = os.environ.get("PA_USERNAME", "AmmarMBanna")
API_HOST = os.environ.get("PA_API_HOST", "www.pythonanywhere.com")
DOMAIN = os.environ.get("PA_DOMAIN", f"{USER}.pythonanywhere.com")
SITE = os.environ.get("PA_SITE_URL", f"https://{DOMAIN.lower()}")  # overrides exist for local testing
API = os.environ.get("PA_API_URL", f"https://{API_HOST}/api/v0/user/{USER}")
TOKEN = "".join(os.environ.get("PA_TOKEN", "").split())
DEMO_EMAIL = os.environ.get("DEMO_EMAIL", "")
DEMO_PASSWORD = os.environ.get("DEMO_PASSWORD", "")
TARGET = os.environ["GITHUB_SHA"]
RUN = f"{os.environ.get('GITHUB_RUN_ID', 'local')}-{os.environ.get('GITHUB_RUN_ATTEMPT', '1')}"
SUMMARY = os.environ.get("GITHUB_STEP_SUMMARY")
MODE = os.environ.get("DEPLOY_MODE") or "deploy"  # deploy | probe
DEPS_INSTALLED = os.environ.get("DEPS_INSTALLED", "false").lower() == "true"
UA = {"User-Agent": "rooms-deploy (GitHub Actions)"}

HOME = f"/home/{USER}"
PROJECT = f"{HOME}/University-Classroom-Booking-System"
STATE_DIR = f"{HOME}/.rooms-deploy"
STATE_FILE = f"{STATE_DIR}/deployed_sha"
DATABASE = f"{PROJECT}/backend/instance/database.db"
KEEP_BACKUPS = 5
REQUIREMENTS = "backend/requirements.txt"
# Never written by a deploy, whatever the diff says.
FORBIDDEN = re.compile(r"(^|/)(instance|\.git)(/|$)|\.(db|sqlite3?)(-wal|-shm)?$|(^|/)secret_key$")
ABSENT = None  # "the file did not exist", in reads and in the rollback record


class DeployError(Exception):
    pass


def summary(line: str) -> None:
    print(line)
    if SUMMARY:
        with open(SUMMARY, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")


# --------------------------------------------------------------------------- HTTP
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # PythonAnywhere redirects to HTML on some errors
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def http(method: str, url: str, *, data: bytes | None = None, headers=None, timeout=60, retries=4) -> tuple[int, bytes]:
    """One request, retried on network errors, 429 and 5xx. Returns (status, body); status 0 = no answer."""
    hdrs = {**UA, **(headers or {})}
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
        try:
            with _OPENER.open(req, timeout=timeout) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as exc:
            status, body, wait = exc.code, exc.read(), exc.headers.get("Retry-After")
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            status, body, wait = 0, str(exc).encode(), None
        retryable = status == 0 or status == 429 or status >= 500
        if not retryable or attempt == retries:
            return status, body
        delay = int(wait) if wait and wait.isdigit() else (30 if status == 429 else 3 * (attempt + 1))
        print(f"  … HTTP {status or 'no answer'} on {method}, retrying in {min(delay, 90)}s")
        time.sleep(min(delay, 90))
    raise AssertionError("unreachable")


def site(method: str, path: str, body=None, headers=None, timeout=30) -> tuple[int, str]:
    data, hdrs = None, dict(headers or {})
    if body is not None:
        data, hdrs["Content-Type"] = json.dumps(body).encode(), "application/json"
    status, raw = http(method, SITE + path, data=data, headers=hdrs, timeout=timeout, retries=1)
    return status, raw.decode(errors="replace")


def api(method: str, path: str, *, data=None, headers=None) -> tuple[int, bytes]:
    status, body = http(method, API + path, data=data, headers={"Authorization": f"Token {TOKEN}", **(headers or {})})
    if status in (401, 403):
        raise DeployError(f"PythonAnywhere rejected the API token (HTTP {status}). Check the PYTHONANYWHERE_API_TOKEN secret.")
    return status, body


def as_json(raw):
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        return None


# --------------------------------------------------------------------------- files API
def _files_url(path: str) -> str:
    return "/files/path" + urllib.parse.quote(path, safe="/")


def read_file(path: str) -> bytes | None:
    """The file's bytes, or ABSENT if it does not exist."""
    status, body = api("GET", _files_url(path))
    if status == 404:
        return ABSENT
    if status != 200:
        raise DeployError(f"Could not read {path} on the server (HTTP {status}).")
    return body


def list_dir(path: str) -> dict:
    status, body = api("GET", _files_url(path.rstrip("/") + "/"))
    if status == 404:
        return {}
    listing = as_json(body)
    if status != 200 or not isinstance(listing, dict):
        raise DeployError(f"Could not list {path} on the server (HTTP {status}).")
    return listing


def write_file(path: str, content: bytes) -> None:
    boundary = uuid.uuid4().hex
    body = (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"content\"; filename=\"content\"\r\n"
        "Content-Type: application/octet-stream\r\n\r\n"
    ).encode() + content + f"\r\n--{boundary}--\r\n".encode()
    status, text = api("POST", _files_url(path), data=body, headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    if status not in (200, 201):
        raise DeployError(f"Could not write {path} on the server (HTTP {status}: {text[:160]!r}).")


def delete_file(path: str) -> None:
    status, _ = api("DELETE", _files_url(path))
    if status not in (200, 204, 404):
        raise DeployError(f"Could not delete {path} on the server (HTTP {status}).")


# --------------------------------------------------------------------------- git (runner side)
def git(*args: str, text: bool = True):
    res = subprocess.run(["git", *args], capture_output=True, text=text)
    if res.returncode != 0:
        err = res.stderr if text else res.stderr.decode(errors="replace")
        raise DeployError(f"git {' '.join(args)} failed: {err.strip()}")
    return res.stdout


def git_blob(commit: str, path: str) -> bytes:
    return git("show", f"{commit}:{path}", text=False)


def is_commit(sha: str) -> bool:
    return subprocess.run(["git", "cat-file", "-e", f"{sha}^{{commit}}"], capture_output=True).returncode == 0


def changes(base: str, target: str) -> list[tuple[str, str]]:
    """[(status, path)] with status A (added), M (changed) or D (deleted)."""
    raw = git("diff", "--name-status", "--no-renames", "-z", base, target).split("\0")
    out = []
    for status, path in zip(raw[0::2], raw[1::2]):
        status = "M" if status[:1] == "T" else status[:1]
        if status not in ("A", "M", "D"):
            raise DeployError(f"Unexpected change {status} for {path}.")
        if status != "D":
            mode = git("ls-tree", target, "--", path).split(" ", 1)[0]
            if mode not in ("100644", "100755"):
                raise DeployError(f"{path} is not a regular file in git (mode {mode}); the files API cannot deploy it.")
        if FORBIDDEN.search(path):
            raise DeployError(f"Refusing to deploy {path}: deploys never write data, secrets or git internals.")
        out.append((status, path))
    return out


# --------------------------------------------------------------------------- server state
def server_commit() -> tuple[str, str]:
    """(sha, where it came from) for the code the server runs now."""
    state = read_file(STATE_FILE)
    if state:
        return state.decode().strip(), "~/.rooms-deploy/deployed_sha"
    head = read_file(f"{PROJECT}/.git/HEAD")
    if head is ABSENT:
        raise DeployError(f"{PROJECT} has no .git/HEAD and no deploy record: cannot tell what the server runs.")
    head = head.decode().strip()
    if not head.startswith("ref: "):
        return head, "the server's git checkout (detached)"
    ref = head[5:]
    sha = read_file(f"{PROJECT}/.git/{ref}")
    if sha:
        return sha.decode().strip(), f"the server's git checkout ({ref})"
    for line in (read_file(f"{PROJECT}/.git/packed-refs") or b"").decode().splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1] == ref:
            return parts[0], f"the server's git checkout ({ref}, packed)"
    raise DeployError(f"Could not read {ref} from the server's git checkout.")


def backup_database() -> str:
    """Copy the database (and its WAL) into STATE_DIR; keep the newest KEEP_BACKUPS. Best effort while the site runs."""
    db = read_file(DATABASE)
    if db is ABSENT:
        return "no database at backend/instance/database.db: nothing to copy"
    name = f"db-before-{time.strftime('%Y%m%d-%H%M%S', time.gmtime())}-{RUN}.db"
    write_file(f"{STATE_DIR}/{name}", db)
    wal = read_file(DATABASE + "-wal")
    if wal:
        write_file(f"{STATE_DIR}/{name}-wal", wal)
    ours = sorted(n for n in list_dir(STATE_DIR) if re.fullmatch(r"db-before-\d{8}-\d{6}-.+\.db", n))
    for old in ours[:-KEEP_BACKUPS]:
        delete_file(f"{STATE_DIR}/{old}")
        delete_file(f"{STATE_DIR}/{old}-wal")
    return f"database copied to ~/.rooms-deploy/{name} ({len(db) // 1024} KB{' + WAL' if wal else ''})"


# --------------------------------------------------------------------------- apply / undo
def plan(base: str) -> tuple[list[tuple[str, str]], dict[str, bytes | None]]:
    """Check every file against the server before anything is written. Returns (work, originals)."""
    todo, originals = [], {}
    for status, path in changes(base, TARGET):
        current = read_file(f"{PROJECT}/{path}")
        before = ABSENT if status == "A" else git_blob(base, path)
        after = ABSENT if status == "D" else git_blob(TARGET, path)
        if current == after:
            continue  # already in place (e.g. a re-run after a partial deploy)
        if current != before:
            raise DeployError(
                f"{path} on the server differs from git ({base[:7]}): it was edited by hand there. "
                "Nothing was changed. Undo the edit on the server (or commit it to main), then re-run."
            )
        originals[path] = current
        todo.append((status, path))
    return todo, originals


def apply(todo, done: list[str]) -> None:
    for status, path in todo:
        if status == "D":
            delete_file(f"{PROJECT}/{path}")
        else:
            write_file(f"{PROJECT}/{path}", git_blob(TARGET, path))
        done.append(path)


def restore(originals: dict[str, bytes | None], done: list[str], prev: str) -> None:
    for path in reversed(done):
        if originals[path] is ABSENT:
            delete_file(f"{PROJECT}/{path}")
        else:
            write_file(f"{PROJECT}/{path}", originals[path])
    write_file(STATE_FILE, (prev + "\n").encode())


# --------------------------------------------------------------------------- web app
def reload_webapp() -> None:
    status, _ = api("POST", f"/webapps/{DOMAIN}/reload/")
    if status != 200:
        raise DeployError(f"Reload failed (HTTP {status}).")


def verify(wait: int = 120) -> list[str]:
    """Return a list of problems (empty = healthy)."""
    deadline = time.time() + wait
    while True:
        status, text = site("GET", "/api/health")
        health = as_json(text)
        if status == 200 and isinstance(health, dict) and health.get("status") == "ok" and health.get("database") == "ok":
            break
        if time.time() > deadline:
            return [f"/api/health did not return ok (last: HTTP {status} {text[:120]!r})"]
        time.sleep(5)
    print(f"health: {health}")

    status, text = site("POST", "/api/auth/login", body={"email": DEMO_EMAIL, "password": DEMO_PASSWORD})
    login = as_json(text) or {}
    if status != 200 or not login.get("token"):
        return [f"demo login {DEMO_EMAIL} failed (HTTP {status}: {login.get('error', '')})"]
    status, text = site("GET", "/api/auth/me", headers={"Authorization": f"Bearer {login['token']}"})
    me = as_json(text) or {}
    if status != 200 or (me.get("user") or {}).get("email", "").lower() != DEMO_EMAIL.lower():
        return [f"/api/auth/me with the demo account failed (HTTP {status})"]
    print(f"demo login ok: {DEMO_EMAIL}")
    return []


# --------------------------------------------------------------------------- probe
def probe() -> int:
    """Check every API behaviour the deploy relies on, without touching the site's files."""
    summary("### Probe of the PythonAnywhere files API (no deploy)")
    sha, source = server_commit()
    summary(f"- server runs `{sha[:7]}` (from {source})")
    known = is_commit(sha)
    readme = read_file(f"{PROJECT}/README.md")
    same = known and readme == git_blob(sha, "README.md")
    summary(f"- commit known to this repository: {known}; README.md read ({len(readme or b'')} bytes), identical to git: {same}")
    db = read_file(DATABASE)
    summary(f"- database: {'found, ' + str(len(db) // 1024) + ' KB' if db else 'NOT FOUND at backend/instance/database.db'}")
    scratch = f"{STATE_DIR}/probe-{RUN}"
    payload = "تجربة ✓\n".encode() + bytes(range(256))
    write_file(f"{scratch}/nested/dir/file.bin", payload)
    back = read_file(f"{scratch}/nested/dir/file.bin")
    summary(f"- write into new nested folders + read back (binary, UTF-8): {'ok' if back == payload else 'MISMATCH'}")
    listed = "file.bin" in list_dir(f"{scratch}/nested/dir")
    summary(f"- list a folder: {'ok' if listed else 'file not listed'}")
    delete_file(f"{scratch}/nested/dir/file.bin")
    delete_file(scratch)
    gone = read_file(f"{scratch}/nested/dir/file.bin") is ABSENT
    summary(f"- delete + missing file reads as absent: {'ok' if gone else 'STILL THERE'}")
    problems = verify(wait=30)
    summary("- live site: " + ("healthy, demo login ok" if not problems else "❌ " + "; ".join(problems)))
    ok = known and same and back == payload and listed and gone and db is not ABSENT and not problems
    summary("✅ everything the console-free deploy needs works" if ok else "❌ see the lines above")
    return 0 if ok else 1


# --------------------------------------------------------------------------- main
def main() -> int:
    if not TOKEN:
        raise DeployError("Secret PYTHONANYWHERE_API_TOKEN is missing.")
    if not DEMO_EMAIL or not DEMO_PASSWORD:
        raise DeployError("Secret DEMO_PASSWORD (and DEMO_EMAIL) is missing: the demo-account check cannot run.")
    if MODE == "probe":
        return probe()

    summary(f"### Deploy `{TARGET[:7]}` → {SITE}")
    prev, source = server_commit()
    summary(f"- server runs `{prev[:7]}` (from {source})")
    if not is_commit(prev):
        raise DeployError(f"The server's commit {prev[:7]} is not in this repository's history. Nothing was changed.")
    if subprocess.run(["git", "merge-base", "--is-ancestor", prev, TARGET]).returncode != 0:
        raise DeployError(f"{TARGET[:7]} does not contain the server's commit {prev[:7]} (not a step forward). Nothing was changed.")

    todo, originals = plan(prev)
    if any(path == REQUIREMENTS for _, path in todo) and not DEPS_INSTALLED:
        raise DeployError(
            f"{REQUIREMENTS} changed, and installing packages needs a console. Nothing was changed. "
            "In a PythonAnywhere Bash console run: cd ~/University-Classroom-Booking-System && git fetch origin main && "
            f"git show {TARGET[:7]}:{REQUIREMENTS} > /tmp/req.txt && ~/.virtualenvs/rooms-venv/bin/pip install -r /tmp/req.txt "
            "— then re-run this workflow by hand with “requirements installed” ticked."
        )
    if todo:
        summary(f"- {len(todo)} file(s) to update: " + ", ".join(f"{s} {p}" for s, p in todo[:12]) + (" …" if len(todo) > 12 else ""))
        summary("- " + backup_database())
    else:
        summary("- no file differs from the server")

    done: list[str] = []
    try:
        apply(todo, done)
        write_file(STATE_FILE, (TARGET + "\n").encode())
        summary(f"- server code: `{prev[:7]}` → `{TARGET[:7]}`")
        reload_webapp()
        summary("- web app reloaded")
        problems = verify()
    except DeployError as exc:
        problems = [str(exc)]
    if not problems:
        summary("- ✅ /api/health ok, demo account login ok")
        return 0

    summary("- ❌ " + "; ".join(problems))
    if not done:
        raise DeployError("The site is unhealthy but this deploy changed no file, so there is nothing to roll back. " + "; ".join(problems))

    summary(f"- rolling back {len(done)} file(s) to `{prev[:7]}` …")
    try:
        restore(originals, done, prev)
        reload_webapp()
    except DeployError as exc:
        raise DeployError(f"ROLLBACK FAILED ({exc}). The live site may be broken. " + "; ".join(problems)) from exc
    after = verify()
    if after:
        raise DeployError("Rolled back, but the site is STILL unhealthy: " + "; ".join(after))
    summary(f"- ↩️ rolled back to `{prev[:7]}`; the site is healthy again")
    raise DeployError(f"Deploy of {TARGET[:7]} failed and was rolled back to {prev[:7]}: " + "; ".join(problems))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except DeployError as exc:
        summary(f"- 🚨 {exc}")
        print(f"::error::{exc}")
        sys.exit(1)
