"""Command-line tools: ``flask --app app <command>`` (add ``--help`` for details)."""
from __future__ import annotations

from pathlib import Path

import click
from flask import Blueprint, current_app

from . import users
from .database import get_db, init_db
from .maintenance import backup_db, purge_old_data
from .time_utils import now

bp = Blueprint("cli", __name__, cli_group=None)  # None: commands sit directly under `flask`

_password_option = click.option(
    "--password", prompt=True, hide_input=True, confirmation_prompt=True, help="Asked for when left out."
)


# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------
@bp.cli.command("init-db")
@click.option("--no-demo", is_flag=True, help="Halls only: no demo accounts and no sample bookings.")
def init_db_command(no_demo: bool) -> None:
    """Drop all data and recreate the database from scratch."""
    path = current_app.config["DATABASE_PATH"]
    init_db(path, demo_users=not no_demo, demo_bookings=not no_demo)
    click.echo(f"Database initialised at {path}")


@bp.cli.command("backup-db")
@click.option("--dest", help="Folder for the backups.  [default: backups/ next to the database]")
@click.option("--keep", default=14, show_default=True, help="Number of backups to keep.")
def backup_command(dest: str | None, keep: int) -> None:
    """Take a consistent backup while the app keeps running."""
    path = current_app.config["DATABASE_PATH"]
    click.echo(f"Backup written to {backup_db(path, dest or str(Path(path).parent / 'backups'), keep)}")


@bp.cli.command("purge-old-data")
@click.option("--days", default=365, show_default=True, help="Keep this many days of history.")
def purge_command(days: int) -> None:
    """Delete bookings and logs older than --days (data retention)."""
    click.echo(f"Deleted: {purge_old_data(current_app.config['DATABASE_PATH'], days, now())}")


# ---------------------------------------------------------------------------
# Accounts
# ---------------------------------------------------------------------------
@bp.cli.command("list-users")
def list_users_command() -> None:
    """List every account."""
    for user in users.list_users(get_db()):
        click.echo(f"{user['email']}  |  {user['name']}  |  {user['university_id']}  |  {user['booked_hours']} h")


@bp.cli.command("create-user")
@click.option("--name", prompt=True)
@click.option("--email", prompt=True)
@click.option("--university-id", prompt="University / staff ID")
@_password_option
def create_user_command(name: str, email: str, university_id: str, password: str) -> None:
    """Add a teacher account."""
    _run(users.create_user, get_db(), name=name, email=email, university_id=university_id, password=password)
    click.echo(f"Account created: {email}")


@bp.cli.command("set-password")
@click.argument("email")
@_password_option
def set_password_command(email: str, password: str) -> None:
    """Change the password of EMAIL and sign it out everywhere."""
    _run(users.set_password, get_db(), email, password)
    click.echo(f"Password changed: {email}")


@bp.cli.command("delete-user")
@click.argument("email")
@click.confirmation_option(prompt="This also deletes all bookings of the account. Continue?")
def delete_user_command(email: str) -> None:
    """Delete the account EMAIL and its bookings."""
    _run(users.delete_user, get_db(), email)
    click.echo(f"Account deleted: {email}")


def _run(action, *args, **kwargs) -> None:
    """Show a UserError as a plain message instead of a traceback."""
    try:
        action(*args, **kwargs)
    except users.UserError as err:
        raise click.ClickException(str(err)) from None
