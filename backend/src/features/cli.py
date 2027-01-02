"""Operator commands, run on the server: ``uv run python -m src.features.cli --help``.

The installer (./setup.sh) offers the features that ``describe`` prints and runs ``enable``
with the ones the operator picked.
"""

import argparse
import sys

from src.clients.postgres import SessionLocal
from src.db_models import import_all_models
from src.exceptions import AppError
from src.features import service, status
from src.features.constants import FEATURES
from src.features.types import FeatureState
from src.logging_setup import configure_logging


def describe(state: FeatureState) -> str:
    """One line per feature: key, status and, when not ready, why."""
    line = f"{state.feature.key:<24}{state.status.value:<14}"
    job = state.setup_job
    if job is not None:
        line += f"{job.progress_done}/{job.progress_total or '?'} "
    return (line + (state.reason or "")).rstrip()


def list_features() -> int:
    with SessionLocal() as session:
        for state in service.list_states(session):
            print(describe(state))
    return 0


def describe_features() -> int:
    """Print each feature that starts off: key, name, description and missing settings.

    Tab-separated, for the installer: the missing settings are the .env names the feature
    cannot work without, so it can skip offering one the operator has not configured.
    """
    for feature in FEATURES.values():
        if feature.on_by_default:
            continue
        missing = ",".join(status.missing_settings(feature))
        print("\t".join([feature.key, feature.name, feature.description, missing]))
    return 0


def set_enabled(keys: list[str], enabled: bool) -> int:
    """Turn each feature on or off, and print its state.

    Returns:
        The process exit code: 0 on success, 1 if any key failed.
    """
    exit_code = 0
    with SessionLocal() as session:
        for key in keys:
            try:
                state = service.set_enabled(session, key, enabled, actor="the command line")
            except AppError as error:
                print(f"{key}: {error.message}", file=sys.stderr)
                exit_code = 1
                continue
            print(describe(state))
    return exit_code


def main(argv: list[str] | None = None) -> int:
    """Parse the command line and run the chosen command."""
    parser = argparse.ArgumentParser(prog="python -m src.features.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="list the features, whether each is on, and why not ready")
    commands.add_parser("describe", help="print each feature's name and description, tab-separated")
    for command, help_text in [
        ("enable", "turn features on; one that needs setup starts its setup job"),
        ("disable", "turn features off; their data stays"),
    ]:
        parser_ = commands.add_parser(command, help=help_text)
        parser_.add_argument("keys", nargs="+", metavar="feature", choices=sorted(FEATURES))

    args = parser.parse_args(argv)
    configure_logging()
    # Outside the API nothing imports every model, and a job's foreign keys name tables
    # (projects, users) that SQLAlchemy must know before it can insert one.
    import_all_models()
    if args.command == "list":
        return list_features()
    if args.command == "describe":
        return describe_features()
    return set_enabled(args.keys, enabled=args.command == "enable")


if __name__ == "__main__":
    sys.exit(main())
