"""Operator commands, run on the server: ``uv run python -m src.accounts.cli --help``."""

import argparse
import sys
from getpass import getpass

from src.accounts import service
from src.clients.postgres import SessionLocal
from src.exceptions import AppError
from src.logging_setup import configure_logging


def create_admin(email: str, full_name: str) -> int:
    """Create the first admin; the password is prompted for, never passed as an argument.

    Returns:
        The process exit code: 0 on success, 1 if nothing was created.
    """
    # getpass does not echo, and a prompt keeps the password out of shell history.
    password = getpass("Password: ")
    if getpass("Repeat password: ") != password:
        print("Passwords do not match; nothing was created.", file=sys.stderr)
        return 1

    with SessionLocal() as session:
        try:
            user = service.create_first_admin(session, email, full_name, password)
        except AppError as error:
            print(f"{error.message} Nothing was created.", file=sys.stderr)
            return 1
    print(f"Admin {user.email} created.")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Parse the command line and run the chosen command."""
    parser = argparse.ArgumentParser(prog="python -m src.accounts.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create-admin", help="create the first admin account")
    create.add_argument("--email", required=True)
    create.add_argument("--full-name", required=True)

    args = parser.parse_args(argv)
    configure_logging()
    return create_admin(args.email, args.full_name)


if __name__ == "__main__":
    sys.exit(main())
