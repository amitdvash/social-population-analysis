"""Job test helpers; the fixtures live in ``conftest.py``."""

import fakeredis
from pydantic import BaseModel
from rq import Queue
from rq.job import Job as RQJob

from src.jobs.constants import JobQueue


class RunParams(BaseModel):
    """Parameters of the test job types, standing in for an analysis module's."""

    dataset_id: int
    questions: list[str]


PARAMS = RunParams(dataset_id=7, questions=["Is this post political?"])
PARAMS_JSON = {"dataset_id": 7, "questions": ["Is this post political?"]}


def queued_jobs(server: fakeredis.FakeServer, queue: JobQueue) -> list[RQJob]:
    """Return the RQ jobs waiting on this queue of the fake Redis server."""
    return Queue(queue, connection=fakeredis.FakeRedis(server=server)).jobs
