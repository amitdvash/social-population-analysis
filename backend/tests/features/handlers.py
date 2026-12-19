"""The handler of the demo feature's setup job (conftest.py)."""

from src.clients.postgres import SessionLocal
from src.features import service
from src.jobs.types import SystemJobContext

received: list[SystemJobContext] = []


def set_up(context: SystemJobContext) -> None:
    received.append(context)
    context.report_progress(1, 1)
    with SessionLocal() as session:
        service.record_setup_done(session, "demo")
