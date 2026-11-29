from typing import Any

from sqlalchemy import func, select, update

from src.accounts.models import User
from src.jobs.constants import JobStatus
from src.jobs.models import Job
from src.shared.dao import BaseDAO


class JobDAO(BaseDAO[Job]):
    model = Job

    def get_in_project(self, project_id: int, job_id: int) -> tuple[Job, User] | None:
        """Return the job and the user who requested it, if the job is in this project."""
        row = self.session.execute(
            select(Job, User)
            .join(User, User.id == Job.requested_by)
            .where(Job.id == job_id, Job.project_id == project_id)
        ).one_or_none()
        return None if row is None else (row[0], row[1])

    def count_active_for_user(self, user_id: int) -> int:
        """Count the user's jobs that are queued or running, in every project."""
        return (
            self.session.scalar(
                select(func.count())
                .select_from(Job)
                .where(
                    Job.requested_by == user_id,
                    Job.status.in_([JobStatus.QUEUED, JobStatus.RUNNING]),
                )
            )
            or 0
        )

    def update_if(
        self, job_id: int, attempt: int, status: JobStatus, values: dict[str, Any]
    ) -> Job | None:
        """Set ``values`` only if the job is still at this status and attempt.

        Returns the updated job, or None if no row matched: another worker, or a newer
        attempt, got there first, and the caller must stop.
        """
        return self.session.scalar(
            update(Job)
            .where(Job.id == job_id, Job.status == status, Job.attempt == attempt)
            .values(values)
            .returning(Job)
        )
