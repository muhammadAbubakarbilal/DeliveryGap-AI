"""Reset the existing production workspace admin password from a private terminal."""

import getpass
import os
import shutil
import subprocess
import sys
from pathlib import Path

from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

PROJECT_ID = "holy-darkness-26600071"
BRANCH_ID = "br-crimson-feather-b5dn5jlo"
DATABASE_NAME = "neondb"
ADMIN_EMAIL = "abgakhar787@gmail.com"


def production_database_url() -> str:
    arguments = [
        "connection-string",
        BRANCH_ID,
        "--project-id",
        PROJECT_ID,
        "--database-name",
        DATABASE_NAME,
        "--role-name",
        "neondb_owner",
        "--ssl",
        "require",
    ]
    try:
        if os.name == "nt":
            cli = shutil.which("neon.cmd")
            if cli is None:
                raise FileNotFoundError
            command = [
                os.environ.get("COMSPEC", "cmd.exe"),
                "/d",
                "/c",
                subprocess.list2cmdline([cli, *arguments]),
            ]
        else:
            cli = shutil.which("neon")
            if cli is None:
                raise FileNotFoundError
            command = [cli, *arguments]
        result = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:
        raise SystemExit(
            "Neon CLI was not found. Install/sign in to Neon CLI, then retry."
        ) from None

    urls = [
        line.strip()
        for line in result.stdout.splitlines()
        if line.strip().startswith(("postgres://", "postgresql://"))
    ]
    if result.returncode != 0 or len(urls) != 1:
        raise SystemExit(
            "Could not obtain the production connection. Check Neon CLI sign-in and retry."
        )

    try:
        url = make_url(urls[0])
    except (ArgumentError, ValueError):
        raise SystemExit("Neon CLI returned an invalid PostgreSQL URL.") from None

    host = (url.host or "").casefold()
    if (
        url.database != DATABASE_NAME
        or url.username != "neondb_owner"
        or not host.endswith(".neon.tech")
        or "-pooler." in host
    ):
        raise SystemExit("Resolved connection did not match the expected direct production target.")

    return url.set(drivername="postgresql+psycopg").render_as_string(hide_password=False)


def main() -> int:
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise SystemExit("Run this script directly in a terminal; password input must be private.")
    if (
        input(
            "This resets the production workspace admin password and revokes its sessions. "
            "Type PRODUCTION to continue: "
        )
        != "PRODUCTION"
    ):
        raise SystemExit("Cancelled; no changes made.")

    database_url = production_database_url()
    os.environ["APP_ENV"] = "production"
    os.environ["DATABASE_URL"] = database_url
    os.environ["DATABASE_URL_UNPOOLED"] = database_url
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))

    from app.account_service import reset_password
    from app.db.session import SessionLocal, engine
    from app.models import User
    from app.security import verify_password
    from sqlalchemy import select

    try:
        with SessionLocal() as db:
            users = list(db.scalars(select(User).where(User.email == ADMIN_EMAIL)))
            if len(users) != 1 or not users[0].is_admin or not users[0].is_active:
                raise SystemExit(
                    "Expected one active workspace admin was not found; no changes made."
                )
            admin = users[0]
            if admin.neon_subject is not None:
                print(
                    "This account has a linked Neon identity. The application's reset "
                    "flow clears that link and changes the account to local-password auth."
                )
                if input("Type UNLINK to confirm this identity change: ") != "UNLINK":
                    raise SystemExit("Cancelled; no changes made.")
            print(f"Verified target: {ADMIN_EMAIL} on Neon production ({DATABASE_NAME}).")
            password = getpass.getpass("Enter a new unique password (input hidden): ")
            confirmation = getpass.getpass("Re-enter the new password (input hidden): ")
            if password != confirmation:
                raise SystemExit("Passwords did not match; no changes made.")
            if not 12 <= len(password) <= 256:
                raise SystemExit("Password must be 12-256 characters; no changes made.")

            reset_password(db, admin, admin.id, password)
            db.refresh(admin)
            if not verify_password(admin.password_hash, password):
                raise RuntimeError("Password verification failed after reset.")

        print("Password reset verified. Existing sessions for this account were revoked.")
        return 0
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
