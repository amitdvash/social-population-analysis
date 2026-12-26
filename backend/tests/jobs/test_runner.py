from io import BytesIO

import pytest
from fakeredis import FakeServer
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.datasets import service as datasets_service
from src.datasets.types import ColumnMapping
from src.jobs import runner
from src.jobs.constants import JobQueue, JobStatus
from src.jobs.exceptions import QueueUnavailableError
from src.jobs.models import Job
from src.projects.types import ProjectAccess
from src.shared.analysis import PopulationChoice
from tests.datasets.helpers import DATED_AUTHORS_CSV, DATED_MAPPING_JSON, DATED_POSTS_CSV
from tests.jobs.analysis_example import ExampleRunParams
from tests.jobs.helpers import PARAMS, PARAMS_JSON, TITLE, queued_jobs

pytestmark = pytest.mark.usefixtures("job_types")


def test_enqueue_records_a_queued_job_and_puts_run_job_on_its_queue(
    db_session: Session, access: ProjectAccess, redis_server: FakeServer
) -> None:
    job = runner.enqueue(db_session, access, "record", PARAMS, title=TITLE)

    db_session.refresh(job)
    assert (job.project_id, job.requested_by, job.type) == (
        access.project_id,
        access.user.id,
        "record",
    )
    assert job.params == PARAMS_JSON
    assert job.title == TITLE
    assert (job.status, job.attempt, job.progress_done, job.progress_total) == (
        JobStatus.QUEUED,
        1,
        0,
        None,
    )
    [queued] = queued_jobs(redis_server, JobQueue.LIGHT)
    assert queued.func_name == "src.jobs.tasks.run_job"
    assert queued.args == (job.id, 1)
    assert queued.timeout == 60


@pytest.mark.usefixtures("redis_server", "data_dir")
def test_enqueue_stores_a_sample_seed_with_an_analysis_that_samples_authors(
    db_session: Session, access: ProjectAccess
) -> None:
    # A real dataset with an IL population, since enqueue checks the chosen ones have authors.
    mapping = ColumnMapping.model_validate_json(DATED_MAPPING_JSON)
    dataset, _ = datasets_service.upload_dataset(
        db_session, access, "Dated", BytesIO(DATED_AUTHORS_CSV), BytesIO(DATED_POSTS_CSV), mapping
    )
    sampled = ExampleRunParams(
        dataset_id=dataset.id, populations=[PopulationChoice(population="IL", authors=1)]
    )
    in_full = ExampleRunParams(
        dataset_id=dataset.id, populations=[PopulationChoice(population="IL")]
    )

    sampled_job = runner.enqueue(db_session, access, "record", sampled, title=TITLE)
    in_full_job = runner.enqueue(db_session, access, "record", in_full, title=TITLE)

    assert isinstance(sampled_job.params["sample_seed"], int)
    assert "sample_seed" not in in_full_job.params


def test_enqueue_puts_a_job_on_its_type_s_queue(
    db_session: Session, access: ProjectAccess, redis_server: FakeServer
) -> None:
    job = runner.enqueue(db_session, access, "heavy_record", PARAMS, title=TITLE)

    assert queued_jobs(redis_server, JobQueue.LIGHT) == []
    [queued] = queued_jobs(redis_server, JobQueue.HEAVY)
    assert (queued.args, queued.timeout) == ((job.id, 1), 3600)


def test_enqueue_rejects_an_unknown_job_type_without_recording_it(
    db_session: Session, access: ProjectAccess
) -> None:
    with pytest.raises(ValueError, match="no_such_type"):
        runner.enqueue(db_session, access, "no_such_type", PARAMS, title=TITLE)

    assert db_session.scalar(select(func.count()).select_from(Job)) == 0


def test_enqueue_with_redis_unreachable_records_the_job_as_failed(
    db_session: Session, access: ProjectAccess, redis_server: FakeServer
) -> None:
    redis_server.connected = False

    with pytest.raises(QueueUnavailableError):
        runner.enqueue(db_session, access, "record", PARAMS, title=TITLE)

    job = db_session.scalars(select(Job)).one()
    db_session.refresh(job)
    assert job.status == JobStatus.FAILED
    assert (job.error_code, job.error_message) == (
        QueueUnavailableError.code,
        QueueUnavailableError.MESSAGE,
    )
    assert job.finished_at is not None
