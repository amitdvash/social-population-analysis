from src.exceptions import AppError


class JobNotFoundError(AppError):
    """No job with this id in this project; a job from another project is not found either."""

    status_code = 404
    code = "job_not_found"

    def __init__(self) -> None:
        super().__init__("Job not found.")


class QueueUnavailableError(AppError):
    """Redis could not be reached, so the job was recorded as failed instead of queued."""

    status_code = 503
    code = "queue_unavailable"
    MESSAGE = "The job queue is unavailable. Try again in a few minutes."

    def __init__(self) -> None:
        super().__init__(self.MESSAGE)
