from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum

JOB_TYPE_MAX_LENGTH = 50
ERROR_CODE_MAX_LENGTH = 50
JOB_TITLE_MAX_LENGTH = 300
# Between the parts of a title, which the module that starts a run builds.
JOB_TITLE_SEPARATOR = " · "


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    INTERRUPTED = "interrupted"
    CANCELLED = "cancelled"
    STOPPED = "stopped"


ACTIVE_JOB_STATUSES = (JobStatus.QUEUED, JobStatus.RUNNING)
ENDED_JOB_STATUSES = tuple(status for status in JobStatus if status not in ACTIVE_JOB_STATUSES)
# Not interrupted or stopped: those can still be resumed.
DELETABLE_JOB_STATUSES = (JobStatus.SUCCEEDED, JobStatus.FAILED, JobStatus.CANCELLED)

HEARTBEAT_INTERVAL = timedelta(seconds=30)
# A running job with no heartbeat for this long has lost its worker and is interrupted.
STALE_AFTER = timedelta(minutes=15)
# A worker that has not written a heartbeat for this long stops before its next batch, well
# before STALE_AFTER lets someone resume the job (ADR 0003: one writer per run directory).
STOP_WITHOUT_HEARTBEAT_AFTER = timedelta(minutes=5)
# A queued job this old was most likely never put on the queue, so it may be resumed.
RESUMABLE_QUEUED_AFTER = timedelta(hours=1)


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
    # The import path of a function that lists what a run of this type may resume with, for the
    # user who asks: (Session, User, Job, LLMChoice | None) -> list[ResumeOption], where the
    # choice is what the last attempt used, if it recorded one. None: nothing to choose.
    resume_options: str | None = None
    # The import path of a function that words the run's own parameters, as labels and values,
    # for the run page: (Job) -> list[tuple[str, str]]. It leaves out the AnalysisParams, which
    # the page words itself. None: the page shows the stored params.
    describe_params: str | None = None


JOB_TYPES: dict[str, JobTypeConfig] = {
    "questionnaire": JobTypeConfig(
        handler="src.questionnaires.tasks.run",
        queue=JobQueue.LIGHT,
        # One LLM call per author, on a server without a GPU.
        timeout_seconds=7 * 24 * 3600,
        resume_options="src.questionnaires.service.list_resume_options",
        describe_params="src.questionnaires.service.describe_params",
    ),
    # About a million full-length posts fit in 48 hours on CPU (docs/adr/emotions-module.md).
    "emotions": JobTypeConfig(
        handler="src.emotions.tasks.run",
        queue=JobQueue.HEAVY,
        timeout_seconds=48 * 3600,
        describe_params="src.emotions.service.describe_params",
    ),
    # On the heavy queue because only worker-heavy mounts the models folder, read-write.
    "emotions_setup": JobTypeConfig(
        handler="src.emotions.tasks.set_up", queue=JobQueue.HEAVY, timeout_seconds=2 * 3600
    ),
}
