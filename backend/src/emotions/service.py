from sqlalchemy.orm import Session

from src.datasets.service import resolve_dataset
from src.emotions.constants import MODULE
from src.emotions.schemas import EmotionsRunParams
from src.jobs import runner
from src.jobs.models import Job
from src.projects.types import ProjectAccess


def start_run(session: Session, access: ProjectAccess, params: EmotionsRunParams) -> Job:
    """Queue an emotions run over one of the project's datasets.

    Raises:
        DatasetNotFoundError: No such dataset in the project; nothing is queued.
        ActiveJobLimitError: The user already has the most active jobs allowed.
        QueueUnavailableError: Redis could not be reached.
    """
    resolve_dataset(session, access.project_id, params.dataset_id)
    return runner.enqueue(session, access, MODULE.name, params)
