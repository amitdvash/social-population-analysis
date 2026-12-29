from src.exceptions import AppError


class JobNotFoundError(AppError):
    """No job with this id in this project; a job from another project is not found either."""

    status_code = 404
    code = "job_not_found"

    def __init__(self) -> None:
        super().__init__("Job not found.")


class ActiveJobLimitError(AppError):
    """The user already has the most jobs queued or running that one user may have."""

    status_code = 409
    code = "active_job_limit_reached"

    def __init__(self, limit: int) -> None:
        super().__init__(
            f"You already have {limit} jobs queued or running. Start another when one of "
            "them finishes.",
            details={"limit": limit},
        )


class JobNotResumableError(AppError):
    """Only an interrupted, failed or stopped job, or one queued for over an hour, resumes."""

    status_code = 409
    code = "job_not_resumable"

    def __init__(self) -> None:
        super().__init__(
            "Only an interrupted, failed or stopped job, or one that has waited in the queue "
            "for over an hour, can be resumed."
        )


class JobNotCancellableError(AppError):
    """Only a queued or running job can be cancelled."""

    status_code = 409
    code = "job_not_cancellable"

    def __init__(self) -> None:
        super().__init__("Only a queued or running job can be cancelled.")


class JobNotStoppableError(AppError):
    """Only a queued or running job can be stopped."""

    status_code = 409
    code = "job_not_stoppable"

    def __init__(self) -> None:
        super().__init__("Only a queued or running job can be stopped.")


class JobStillStoppingError(AppError):
    """An ended job's worker is still finishing its batch, so nothing else may touch its files."""

    status_code = 409
    code = "job_still_stopping"

    def __init__(self, next_step: str) -> None:
        super().__init__(f"The run is finishing the batch it was on. {next_step}")


class JobNotDeletableError(AppError):
    """Only a succeeded, failed or cancelled job can be deleted."""

    status_code = 409
    code = "job_not_deletable"

    def __init__(self) -> None:
        super().__init__("Only a run that finished, failed or was cancelled can be deleted.")


class JobDeleteForbiddenError(AppError):
    """Neither an owner of the project, an admin, nor the user who started the job."""

    status_code = 403
    code = "job_delete_forbidden"

    def __init__(self) -> None:
        super().__init__("Only a project owner or the person who started this run can delete it.")


class JobNotSucceededError(AppError):
    """Only a job that succeeded has complete results to read."""

    status_code = 409
    code = "job_not_succeeded"

    def __init__(self) -> None:
        super().__init__("Results are available only for a job that has succeeded.")


class QueueUnavailableError(AppError):
    """Redis could not be reached, so the job was recorded as failed instead of queued."""

    status_code = 503
    code = "queue_unavailable"
    MESSAGE = "The job queue is unavailable. Try again in a few minutes."

    def __init__(self) -> None:
        super().__init__(self.MESSAGE)


class JobSupersededError(Exception):
    """This worker may no longer write the job's results; never shown to users.

    Raised before the handler's next batch when the job was cancelled, when the worker's
    heartbeat matched no row (a newer attempt owns the job, or it was cancelled), or when no
    heartbeat succeeded for STOP_WITHOUT_HEARTBEAT_AFTER.
    """
