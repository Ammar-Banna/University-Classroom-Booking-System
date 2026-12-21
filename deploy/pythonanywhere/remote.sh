#!/usr/bin/env bash
# Runs ON PythonAnywhere, started by .github/scripts/pythonanywhere_deploy.py
# through the API console. Never touches the WSGI file, SECRET_KEY or the
# database contents (it only takes a read-only copy of the database).
#
#   remote.sh deploy   <run-id> <target-sha>   fast-forward to target-sha
#   remote.sh rollback <run-id> <previous-sha> return to previous-sha
#
# The last line it prints is a marker the workflow waits for:
#   @@RB <run-id> <exit-code> <sha-before-this-step>@@
set -uo pipefail

MODE=${1:?mode} RUN=${2:?run id} TARGET=${3:?commit}
APP="$HOME/University-Classroom-Booking-System"
VENV="$HOME/.virtualenvs/rooms-venv"
STATE="$HOME/.rooms-deploy"
mkdir -p "$STATE"
LOG="$STATE/$RUN.log"
PREV=""

finish() {
    echo "@@RB $RUN $1 ${PREV:0:40}@@"
    exit 0
}

{
    echo "== $MODE $TARGET ($(date -u +%FT%TZ))"
    cd "$APP" || { echo "Project folder $APP not found"; finish 10; }
    PREV=$(git rev-parse HEAD)
    echo "server was at $PREV"

    if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
        echo "Refusing: tracked files were edited on the server:"
        git status --short --untracked-files=no
        finish 11
    fi

    case "$MODE" in
    deploy)
        git fetch --quiet origin main || { echo "git fetch failed"; finish 12; }
        if ! git merge-base --is-ancestor "$TARGET" origin/main; then
            echo "Refusing: $TARGET is not on origin/main"
            finish 13
        fi
        if [ "$PREV" = "$TARGET" ]; then
            echo "Already at $TARGET"
        elif ! git merge --ff-only --quiet "$TARGET"; then
            echo "Fast-forward failed (server history differs from main)"
            finish 14
        fi

        # Safety copy of the database (read-only for the live file; keeps the last 5).
        DB="$APP/backend/instance/database.db"
        if [ -f "$DB" ]; then
            "$VENV/bin/python" - "$DB" "$STATE/db-before-$RUN.db" <<'PY' && echo "database copied to $STATE/db-before-$RUN.db"
import sqlite3, sys
src = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
dst = sqlite3.connect(sys.argv[2])
src.backup(dst)
dst.close(); src.close()
PY
            ls -1t "$STATE"/db-before-*.db 2>/dev/null | tail -n +6 | xargs -r rm -f
        else
            echo "No database at the default path; copy skipped (the live database is untouched)"
        fi

        if git diff --quiet "$PREV" "$TARGET" -- backend/requirements.txt; then
            echo "requirements.txt unchanged: skipping pip"
        else
            echo "requirements.txt changed: installing"
            if ! "$VENV/bin/python" -m pip install --quiet -r backend/requirements.txt; then
                echo "pip failed: returning code to $PREV"
                git reset --quiet --hard "$PREV"
                finish 15
            fi
        fi
        echo "now at $(git rev-parse HEAD)"
        finish 0
        ;;
    rollback)
        git reset --quiet --hard "$TARGET" || { echo "rollback failed"; finish 20; }
        echo "rolled back to $(git rev-parse HEAD)"
        finish 0
        ;;
    *)
        echo "unknown mode $MODE"
        finish 2
        ;;
    esac
} 2>&1 | tee -a "$LOG"
