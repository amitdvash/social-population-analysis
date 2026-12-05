from dataclasses import dataclass
from enum import StrEnum

JOB_TYPE_MAX_LENGTH = 50
ERROR_CODE_MAX_LENGTH = 50


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class JobQueue(StrEnum):
    """RQ queues, each served by its own workers.

    A worker runs one job from start to end, so long jobs on one queue never delay jobs on
    the other: ``light`` for I/O-bound work (the LLM provider does the work), ``heavy``
    for CPU-bound work (emotion model, BERTopic).
    """

    LIGHT = "light"
    HEAVY = "heavy"


@dataclass(frozen=True)
class JobTypeConfig:
    # An import path, not the function: light workers must never import the ML libraries
    # a heavy handler's module pulls in, and jobs must not import analysis modules.
    handler: str
    queue: JobQueue
    # RQ's default is 3 minutes; a run takes hours.
    timeout_seconds: int


# The first entry comes with the questionnaire run (#16).
JOB_TYPES: dict[str, JobTypeConfig] = {}
