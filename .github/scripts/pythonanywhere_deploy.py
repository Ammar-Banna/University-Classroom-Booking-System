"""Deploy the current commit to PythonAnywhere and prove it works.

Run by .github/workflows/deploy-pythonanywhere.yml. Steps:

1. Use the account's open Bash console (the API cannot start a new one).
2. Run deploy/pythonanywhere/remote.sh on the server: fast-forward to this
   commit, copy the database, pip install only if requirements changed.
3. Reload the web app through the API.
4. Verify: /api/health must say ok, and the published demo account must be
   able to log in (no logout: that would revoke the shared account's tokens).
5. If verification fails, roll the code back to the previous commit, reload,
   verify again, and exit non-zero so the workflow alerts the owner.

Secrets come from the environment only; nothing secret is printed.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

USER = os.environ.get("PA_USERNAME", "AmmarMBanna")
API_HOST = os.environ.get("PA_API_HOST", "www.pythonanywhere.com")
DOMAIN = os.environ.get("PA_DOMAIN", f"{USER}.pythonanywhere.com")
SITE = os.environ.get("PA_SITE_URL", f"https://{DOMAIN.lower()}")  # overrides exist for local testing
API = os.environ.get("PA_API_URL", f"https://{API_HOST}/api/v0/user/{USER}")
TOKEN = "".join(os.environ.get("PA_TOKEN", "").split())
DEMO_EMAIL = os.environ.get("DEMO_EMAIL", "")
DEMO_PASSWORD = os.environ.get("DEMO_PASSWORD", "")
TARGET = os.environ["GITHUB_SHA"]
RUN = f"{os.environ.get('GITHUB_RUN_ID', 'local')}{os.environ.get('GITHUB_RUN_ATTEMPT', '1')}"
SUMMARY = os.environ.get("GITHUB_STEP_SUMMARY")
UA = {"User-Agent": "rooms-deploy (GitHub Actions)"}


class DeployError(Exception):
    pass


def summary(line: str) -> None:
    print(line)
    if SUMMARY:
        with open(SUMMARY, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # PythonAnywhere redirects to HTML on some errors
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def http(method: str, url: str, *, form=None, body=None, headers=None, timeout=60):
    data = None
    hdrs = {**UA, **(headers or {})}
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
    elif body is not None:
        data = json.dumps(body).encode()
        hdrs["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with _OPENER.open(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode(errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode(errors="replace")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return 0, str(exc)


def api(method: str, path: str, form=None):
    return http(method, API + path, form=form, headers={"Authorization": f"Token {TOKEN}"})


def as_json(text: str):
    try:
        return json.loads(text)
    except ValueError:
        return None


# --------------------------------------------------------------------------- console
def find_console() -> int:
    status, text = api("GET", "/consoles/")
    if status == 401 or status == 403:
        raise DeployError(f"PythonAnywhere rejected the API token (HTTP {status}). Check the PYTHONANYWHERE_API_TOKEN secret.")
    consoles = as_json(text)
    if status != 200 or not isinstance(consoles, list):
        raise DeployError(f"Could not list consoles (HTTP {status}).")
    bash = [c for c in consoles if "bash" in str(c.get("executable", ""))]
    if not bash:
        raise DeployError(
            "No Bash console is open on PythonAnywhere, and the API cannot start one. "
            f"Open one at https://{API_HOST}/consoles/ (Bash), leave it, then re-run this workflow."
        )
    return bash[0]["id"]


def run_remote(console: int, mode: str, sha: str, tag: str, timeout: int = 600) -> tuple[int, str, str]:
    """Run remote.sh in the console; return (exit code, sha before the step, output)."""
    run_id = f"{RUN}{tag}"
    # If the script cannot even start, report code 9 at once instead of timing
    # out. The quotes keep the typed command itself from matching the marker.
    command = (
        "( cd ~/University-Classroom-Booking-System && git fetch --quiet origin main && "
        f"git show {TARGET}:deploy/pythonanywhere/remote.sh > ~/.rooms-deploy.sh && "
        f"bash ~/.rooms-deploy.sh {mode} {run_id} {sha} ) || echo \"@@RB\" {run_id} 9 \"@@\"\n"
    )
    status, text = api("POST", f"/consoles/{console}/send_input/", form={"input": command})
    if status != 200:
        raise DeployError(
            f"The console did not accept the command (HTTP {status}). If it says the console is not started, "
            f"open https://{API_HOST}/user/{USER}/consoles/{console}/ in a browser once, then re-run."
        )
    marker = re.compile(rf"@@RB {re.escape(run_id)} (\d+) ([0-9a-f]*)@@")
    deadline = time.time() + timeout
    output = ""
    while time.time() < deadline:
        time.sleep(5)
        status, text = api("GET", f"/consoles/{console}/get_latest_output/")
        payload = as_json(text)
        if status != 200 or not isinstance(payload, dict):
            continue
        output = payload.get("output", "")
        flat = re.sub(r"\r?\n", "", output)  # terminal wrapping must not split the marker
        found = marker.search(flat)
        if found:
            return int(found.group(1)), found.group(2), output
    raise DeployError(f"Timed out after {timeout}s waiting for the server ({mode}). Last output:\n{output[-2000:]}")


def tail(output: str, run_tag: str) -> str:
    """The part of the console output produced by this step (for the log)."""
    clean = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", output)
    start = clean.rfind("== ")
    return clean[start:] if start != -1 else clean[-3000:]


# --------------------------------------------------------------------------- web app
def reload_webapp() -> None:
    status, _ = api("POST", f"/webapps/{DOMAIN}/reload/")
    if status != 200:
        raise DeployError(f"Reload failed (HTTP {status}).")


def verify(wait: int = 120) -> list[str]:
    """Return a list of problems (empty = healthy)."""
    problems: list[str] = []
    deadline = time.time() + wait
    health = None
    while time.time() < deadline:
        status, text = http("GET", f"{SITE}/api/health", timeout=30)
        health = as_json(text)
        if status == 200 and isinstance(health, dict) and health.get("status") == "ok" and health.get("database") == "ok":
            break
        time.sleep(5)
    else:
        problems.append(f"/api/health did not return ok (last: HTTP {status} {text[:120]!r})")
        return problems
    print(f"health: {health}")

    status, text = http("POST", f"{SITE}/api/auth/login", body={"email": DEMO_EMAIL, "password": DEMO_PASSWORD})
    login = as_json(text) or {}
    if status != 200 or not login.get("token"):
        problems.append(f"demo login {DEMO_EMAIL} failed (HTTP {status}: {login.get('error', '')})")
        return problems
    status, text = http("GET", f"{SITE}/api/auth/me", headers={"Authorization": f"Bearer {login['token']}"})
    me = as_json(text) or {}
    if status != 200 or (me.get("user") or {}).get("email", "").lower() != DEMO_EMAIL.lower():
        problems.append(f"/api/auth/me with the demo account failed (HTTP {status})")
    else:
        print(f"demo login ok: {DEMO_EMAIL}")
    return problems


# --------------------------------------------------------------------------- main
def main() -> int:
    if not TOKEN:
        raise DeployError("Secret PYTHONANYWHERE_API_TOKEN is missing.")
    if not DEMO_EMAIL or not DEMO_PASSWORD:
        raise DeployError("Secret DEMO_PASSWORD (and DEMO_EMAIL) is missing: the demo-account check cannot run.")

    summary(f"### Deploy `{TARGET[:7]}` → {SITE}")
    console = find_console()
    print(f"using console {console}")

    code, prev, output = run_remote(console, "deploy", TARGET, "d")
    print(tail(output, "d"))
    if code != 0:
        reasons = {
            9: "could not fetch the code or start the deploy script on the server",
            10: "project folder not found on the server",
            11: "files were edited by hand on the server (git status not clean)",
            12: "git fetch failed on the server",
            13: "the commit is not on main",
            14: "the server's git history differs from main (fast-forward impossible)",
            15: "pip install failed; the code was returned to the previous commit",
        }
        raise DeployError(
            f"Server-side deploy step failed (code {code}: {reasons.get(code, 'see log')}). "
            "The web app was NOT reloaded, so the live site still runs the previous version."
        )
    changed = prev and prev != TARGET
    summary(f"- server code: `{prev[:7]}` → `{TARGET[:7]}`" if changed else f"- server already at `{TARGET[:7]}`")

    reload_webapp()
    summary("- web app reloaded")
    problems = verify()
    if not problems:
        summary("- ✅ /api/health ok, demo account login ok")
        return 0

    summary("- ❌ verification failed: " + "; ".join(problems))
    if not changed:
        raise DeployError("The site is unhealthy but no code changed in this deploy, so there is nothing to roll back. " + "; ".join(problems))

    summary(f"- rolling back to `{prev[:7]}` …")
    code, _, output = run_remote(console, "rollback", prev, "r")
    print(tail(output, "r"))
    if code != 0:
        raise DeployError(f"ROLLBACK FAILED (code {code}). The live site may be broken. " + "; ".join(problems))
    reload_webapp()
    after = verify()
    if after:
        raise DeployError("Rolled back, but the site is STILL unhealthy: " + "; ".join(after))
    summary(f"- ↩️ rolled back to `{prev[:7]}`; the site is healthy again")
    raise DeployError(f"Deploy of {TARGET[:7]} failed verification and was rolled back to {prev[:7]}: " + "; ".join(problems))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except DeployError as exc:
        summary(f"- 🚨 {exc}")
        print(f"::error::{exc}")
        sys.exit(1)
