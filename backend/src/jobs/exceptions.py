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


class QueueUnavailableError(AppError):
    """Redis could not be reached, so the job was recorded as failed instead of queued."""

    status_code = 503
    code = "queue_unavailable"
    MESSAGE = "The job queue is unavailable. Try again in a few minutes."

    def __init__(self) -> None:
        super().__init__(self.MESSAGE)
