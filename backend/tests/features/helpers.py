"""Feature test helpers."""

from sqlalchemy.orm import Session

from src.features.models import FeatureToggle
from src.jobs.constants import JobStatus
from src.jobs.models import Job


def set_toggle(session: Session, key: str, enabled: bool, setup_version: str | None = None) -> None:
    session.merge(FeatureToggle(key=key, enabled=enabled, setup_version=setup_version))
    session.flush()


def add_setup_job(session: Session, job_type: str, status: JobStatus, **values: object) -> Job:
    job = Job(type=job_type, params={}, status=status, **values)
    session.add(job)
    session.flush()
    return job
