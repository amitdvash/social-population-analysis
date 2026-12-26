"""Job test helpers; the fixtures live in ``conftest.py``."""

from datetime import datetime

import fakeredis
from pydantic import BaseModel
from rq import Queue
from rq.job import Job as RQJob
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.jobs import runner
from src.jobs.constants import JobQueue, JobStatus
from src.jobs.models import Job
from src.jobs.tasks import run_job
from src.projects.types import ProjectAccess
from src.shared.analysis import AnalysisModule
from tests.jobs.analysis_example import ExampleRunParams


class RunParams(BaseModel):
    """Parameters of the test job types, standing in for an analysis module's."""

    dataset_id: int
    questions: list[str]


PARAMS = RunParams(dataset_id=7, questions=["Is this post political?"])
TITLE = "Political posts · tweets"
PARAMS_JSON = {"dataset_id": 7, "questions": ["Is this post political?"]}


def queued_jobs(server: fakeredis.FakeServer, queue: JobQueue) -> list[RQJob]:
    """Return the RQ jobs waiting on this queue of the fake Redis server."""
    return Queue(queue, connection=fakeredis.FakeRedis(server=server)).jobs


def enqueue(session: Session, access: ProjectAccess, job_type: str = "record") -> Job:
    """Start a job of a test type with PARAMS, as an analysis module's endpoint would."""
    return runner.enqueue(session, access, job_type, PARAMS, title=TITLE)


def run_module(
    session: Session, access: ProjectAccess, module: AnalysisModule, dataset_id: int
) -> Job:
    """Start a run of a module of analysis_example.py and run it to its end."""
    params = ExampleRunParams(dataset_id=dataset_id)
    job = runner.enqueue(session, access, module.name, params, title=TITLE)
    run_job(job.id, 1)
    session.refresh(job)
    return job


def db_now(session: Session) -> datetime:
    """The database's now(): the test's transaction start, so it is the same all test long."""
    return session.execute(select(func.now())).scalar_one()


def set_state(session: Session, job: Job, status: JobStatus, **values: object) -> Job:
    job.status = status
    for name, value in values.items():
        setattr(job, name, value)
    session.commit()
    return job


def running_job(session: Session, access: ProjectAccess) -> Job:
    return set_state(
        session, enqueue(session, access), JobStatus.RUNNING, heartbeat_at=db_now(session)
    )
