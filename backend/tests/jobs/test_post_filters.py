"""A filtered analysis is checked before it is queued, and lists what it read (#252)."""

import json
from datetime import date
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.datasets import service as datasets_service
from src.datasets.exceptions import DatasetNotFoundError, FilterColumnNotMappedError
from src.datasets.models import Dataset
from src.datasets.types import ColumnMapping
from src.jobs import runner
from src.jobs.constants import JobStatus
from src.jobs.models import Job
from src.jobs.service import run_directory
from src.jobs.tasks import run_job
from src.projects.models import Project
from src.projects.types import ProjectAccess
from src.shared.analysis import AnalysisModule, PopulationChoice
from src.shared.exceptions import PopulationWithoutAuthorsError, SelectionWithoutPostsError
from src.shared.post_selection import DateRange, Languages
from tests.auth_helpers import OWNER_EMAIL, log_in
from tests.datasets.helpers import (
    DATED_AUTHORS_CSV,
    DATED_MAPPING_JSON,
    DATED_POSTS_CSV,
    ENGLISH,
    IN_2021,
)
from tests.jobs.analysis_example import AUTHOR_MODULE, MODULE, ExampleRunParams
from tests.jobs.helpers import TITLE

pytestmark = pytest.mark.usefixtures("redis_server", "example_modules")


def upload_dated(session: Session, access: ProjectAccess, name: str, mapping_json: str) -> Dataset:
    mapping = ColumnMapping.model_validate_json(mapping_json)
    uploaded, _ = datasets_service.upload_dataset(
        session, access, name, BytesIO(DATED_AUTHORS_CSV), BytesIO(DATED_POSTS_CSV), mapping
    )
    return uploaded


@pytest.fixture
def dataset(db_session: Session, access: ProjectAccess) -> Dataset:
    return upload_dated(db_session, access, "Dated posts", DATED_MAPPING_JSON)


@pytest.fixture
def without_lang(db_session: Session, access: ProjectAccess) -> Dataset:
    mapping = json.loads(DATED_MAPPING_JSON)
    del mapping["posts"]["lang"]
    return upload_dated(db_session, access, "Dated posts without lang", json.dumps(mapping))


def job_count(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(Job)) or 0


@pytest.mark.parametrize(
    ("params", "error"),
    [
        pytest.param(
            {"post_filters": [DateRange(first_day=date(2021, 1, 1), last_day=date(2021, 1, 1))]},
            SelectionWithoutPostsError,
            id="no post",
        ),
        pytest.param(
            {"post_filters": [DateRange(last_day=date(2020, 12, 31)), Languages(languages=["he"])]},
            SelectionWithoutPostsError,
            id="no post of filters together",
        ),
        pytest.param(
            {
                "post_filters": [Languages(languages=["he"])],
                "populations": [
                    PopulationChoice(population="IL"),
                    PopulationChoice(population=None),
                ],
            },
            PopulationWithoutAuthorsError,
            id="a chosen population without a kept post",
        ),
        pytest.param(
            {"populations": [PopulationChoice(population="US"), PopulationChoice(population="FR")]},
            PopulationWithoutAuthorsError,
            id="a chosen population without authors, without filters",
        ),
        pytest.param(
            {
                "post_filters": [DateRange(first_day=date(2022, 1, 1))],
                "populations": [PopulationChoice(population="IL", authors=1)],
            },
            PopulationWithoutAuthorsError,
            id="a sample whose filters leave its population no author",
        ),
        pytest.param(
            {"populations": [PopulationChoice(population="FR", authors=1)]},
            PopulationWithoutAuthorsError,
            id="a sample of a population without authors",
        ),
    ],
)
def test_a_selection_that_reads_nothing_is_refused_before_it_is_queued(
    db_session: Session,
    access: ProjectAccess,
    dataset: Dataset,
    params: dict[str, object],
    error: type[Exception],
) -> None:
    with pytest.raises(error):
        runner.enqueue(
            db_session,
            access,
            MODULE.name,
            ExampleRunParams(dataset_id=dataset.id, **params),
            title=TITLE,
        )

    assert job_count(db_session) == 0


@pytest.mark.parametrize(
    "params",
    [
        pytest.param({"populations": [PopulationChoice(population="US", authors=1)]}, id="sample"),
        pytest.param(
            {
                "post_filters": [DateRange(first_day=date(2022, 1, 1))],
                "populations": [PopulationChoice(population="US", authors=1)],
            },
            id="a sample of what the filters keep",
        ),
    ],
)
def test_a_selection_with_posts_in_every_chosen_population_is_queued(
    db_session: Session, access: ProjectAccess, dataset: Dataset, params: dict[str, object]
) -> None:
    job = runner.enqueue(
        db_session,
        access,
        MODULE.name,
        ExampleRunParams(dataset_id=dataset.id, **params),
        title=TITLE,
    )

    assert job.status == JobStatus.QUEUED
    assert isinstance(job.params["sample_seed"], int)


def test_languages_are_refused_for_a_dataset_that_did_not_map_lang(
    db_session: Session, access: ProjectAccess, without_lang: Dataset
) -> None:
    params = ExampleRunParams(dataset_id=without_lang.id, post_filters=[ENGLISH])

    with pytest.raises(FilterColumnNotMappedError, match="lang"):
        runner.enqueue(db_session, access, MODULE.name, params, title=TITLE)

    assert job_count(db_session) == 0


def test_a_date_range_is_allowed_for_a_dataset_that_did_not_map_lang(
    db_session: Session, access: ProjectAccess, without_lang: Dataset
) -> None:
    params = ExampleRunParams(dataset_id=without_lang.id, post_filters=[IN_2021])

    job = runner.enqueue(db_session, access, MODULE.name, params, title=TITLE)

    assert job.status == JobStatus.QUEUED


def test_a_filtered_selection_of_another_project_s_dataset_is_not_found(
    db_session: Session, access: ProjectAccess
) -> None:
    params = ExampleRunParams(dataset_id=999_999, post_filters=[ENGLISH])

    with pytest.raises(DatasetNotFoundError):
        runner.enqueue(db_session, access, MODULE.name, params, title=TITLE)


@pytest.mark.parametrize(("module", "batches"), [(MODULE, 4), (AUTHOR_MODULE, 3)])
def test_a_filtered_run_reads_only_its_posts_and_the_list_shows_its_counts(
    client: TestClient,
    db_session: Session,
    access: ProjectAccess,
    project: Project,
    dataset: Dataset,
    module: AnalysisModule,
    batches: int,
) -> None:
    params = ExampleRunParams(dataset_id=dataset.id, post_filters=[ENGLISH])
    job = runner.enqueue(db_session, access, module.name, params, title=TITLE)
    unstarted = runner.enqueue(db_session, access, MODULE.name, params, title=TITLE)

    run_job(job.id, 1)

    db_session.refresh(job)
    assert job.status == JobStatus.SUCCEEDED
    assert (job.progress_done, job.progress_total) == (batches, batches)
    log_in(client, OWNER_EMAIL)
    items = client.get(f"/api/projects/{project.id}/jobs").json()["items"]
    by_id = {item["id"]: item for item in items}
    assert by_id[job.id]["selection"] == {
        "authors": 3,
        "posts": 4,
        "populations": [
            {"population": "IL", "authors": 2, "posts": 2},
            {"population": "US", "authors": 1, "posts": 2},
        ],
    }
    counted = datasets_service.count_selection(db_session, project.id, dataset.id, [ENGLISH], None)
    assert by_id[job.id]["selection"] == counted.model_dump()
    assert by_id[unstarted.id]["selection"] is None


def test_a_run_with_an_invalid_metadata_json_is_listed_without_its_selection(
    client: TestClient,
    db_session: Session,
    access: ProjectAccess,
    project: Project,
    dataset: Dataset,
) -> None:
    params = ExampleRunParams(dataset_id=dataset.id, post_filters=[ENGLISH])
    job = runner.enqueue(db_session, access, MODULE.name, params, title=TITLE)
    run_job(job.id, 1)
    (run_directory(job.id) / "metadata.json").write_text('{"dataset_id": ')
    log_in(client, OWNER_EMAIL)

    response = client.get(f"/api/projects/{project.id}/jobs")

    assert response.status_code == 200
    [item] = response.json()["items"]
    assert item["selection"] is None
