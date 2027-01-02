from collections.abc import Iterator
from contextlib import closing
from typing import Any

import pyarrow as pa
from sqlalchemy.orm import Session

from src.datasets.parquet_dao import ParquetDAO
from src.datasets.service import get_dataset
from src.emotions.constants import (
    AGGREGATION_RULES,
    AGGREGATION_STATUS,
    AGGREGATION_VERSION,
    AUTHOR_RULES,
    EMOTIONS_MODEL,
    MODULE,
    SENTIMENT_MODEL,
    WEIGHTING_NAMES,
)
from src.emotions.dao import (
    AUTHOR_SCHEMA,
    POPULATION_PERIOD_SCHEMA,
    POPULATION_SCHEMA,
    EmotionScoresDAO,
    lock_run_start,
)
from src.emotions.exceptions import SameRunActiveError
from src.emotions.schemas import (
    AuthorScores,
    AuthorScoresPage,
    EmotionsRunParams,
    PeriodParams,
    PopulationPeriodScores,
    PopulationScores,
    PopulationScoresList,
    PopulationScoresOverTime,
    PostDays,
    Weighting,
)
from src.jobs import runner
from src.jobs.constants import ACTIVE_JOB_STATUSES, JOB_TITLE_SEPARATOR
from src.jobs.dao import JobDAO
from src.jobs.models import Job
from src.jobs.service import (
    RESEARCH_ESTIMATES_NOTE,
    describe_run,
    find_finished_run,
    interrupt_stale_jobs,
    recorded_provenance,
)
from src.jobs.types import FinishedRun
from src.projects.types import ProjectAccess
from src.shared.export import ExportFormat, build_xlsx, iter_csv, iter_file
from src.shared.result_store import list_part_files
from src.shared.schemas import MAX_PAGE_SIZE


def start_run(session: Session, access: ProjectAccess, params: EmotionsRunParams) -> Job:
    """Queue an emotions run over one of the project's datasets, unless the same one is active.

    Raises:
        DatasetNotFoundError: No such dataset in the project; nothing is queued.
        SameRunActiveError: A queued or running emotions run has the same params; nothing is
            queued.
        ActiveJobLimitError: The user already has the most active jobs allowed.
        QueueUnavailableError: Redis could not be reached.
    """
    dataset_name = get_dataset(session, access.project_id, params.dataset_id).name
    # A run whose worker died must not count as active; this commits, before the lock.
    interrupt_stale_jobs(session)
    # Held until enqueue commits the new job, so a second identical request waits here and
    # then sees it: the check and the insert are one step for each dataset.
    lock_run_start(session, params.dataset_id)
    same = _active_run_with_params(session, access.project_id, params)
    if same is not None:
        raise SameRunActiveError(same.id)
    title = f"Emotions{JOB_TITLE_SEPARATOR}{dataset_name}"
    return runner.enqueue(session, access, MODULE.name, params, title=title)


def describe_params(job: Job) -> list[tuple[str, str]]:
    """Return the models' short names, as its job type's ``describe_params``.

    The ones the run recorded; a run that has not started yet will use the current ones.
    """
    saved = recorded_provenance(job).get("models")
    current = (SENTIMENT_MODEL.repository, EMOTIONS_MODEL.repository)
    repositories = saved if isinstance(saved, dict) else current
    return [("Models", " · ".join(name.rpartition("/")[2] for name in repositories))]


def _active_run_with_params(
    session: Session, project_id: int, params: EmotionsRunParams
) -> Job | None:
    """The project's queued or running emotions run with these params, if any.

    A request without a sample seed leaves the seed out of the comparison: enqueue draws one,
    so any active run of the same sample would repeat it. A request with a seed asks for that
    exact sample, so the seed must match too.
    """
    compare_seed = params.sample_seed is not None

    def comparable(raw: dict[str, Any]) -> dict[str, Any]:
        if compare_seed:
            return raw
        return {name: value for name, value in raw.items() if name != "sample_seed"}

    wanted = comparable(params.model_dump(mode="json"))
    dao = JobDAO(session)
    page = 1
    while True:
        rows, total = dao.list_in_project(
            project_id, ACTIVE_JOB_STATUSES, page, MAX_PAGE_SIZE, job_type=MODULE.name
        )
        for job, _ in rows:
            if comparable(job.params) == wanted:
                return job
        if page * MAX_PAGE_SIZE >= total:
            return None
        page += 1


def read_author_scores(
    session: Session, project_id: int, job_id: int, page: int, page_size: int
) -> AuthorScoresPage:
    """Return one page of a finished emotions run's authors, with their mean scores.

    Raises:
        JobNotFoundError: no such job in the project, or it is not an emotions run.
        JobNotSucceededError: the job has not succeeded.
        DatasetNotFoundError: the run's dataset no longer exists in the project.
    """
    run = _find_emotions_run(session, project_id, job_id)
    # The aggregation can take seconds; the pooled connection is not held meanwhile.
    session.commit()
    dao = _scores_dao(run)
    table, total = dao.read_author_page((page - 1) * page_size, page_size)
    rows = table.to_pylist()
    return AuthorScoresPage(
        items=[
            AuthorScores(
                author_id=row.pop("author_id"),
                population=row.pop("population"),
                post_count=row.pop("post_count"),
                scores=row,
            )
            for row in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
        **_scores_source(run),
    )


def read_population_scores(
    session: Session, project_id: int, job_id: int, weighting: Weighting = Weighting.AUTHOR
) -> PopulationScoresList:
    """Return every population of a finished emotions run, with its mean scores by weighting.

    Raises:
        JobNotFoundError: no such job in the project, or it is not an emotions run.
        JobNotSucceededError: the job has not succeeded.
        DatasetNotFoundError: the run's dataset no longer exists in the project.
    """
    run = _find_emotions_run(session, project_id, job_id)
    session.commit()
    dao = _scores_dao(run)
    table, post_count = dao.read_population_scores(weighting)
    rows = table.to_pylist()
    return PopulationScoresList(
        post_count=post_count,
        items=[
            PopulationScores(
                population=row.pop("population"), author_count=row.pop("author_count"), scores=row
            )
            for row in rows
        ],
        weighting=weighting,
        **_scores_source(run),
    )


def read_post_days(session: Session, project_id: int, job_id: int) -> PostDays:
    """Return the UTC dates of a finished emotions run's first and last scored post.

    Raises:
        JobNotFoundError: no such job in the project, or it is not an emotions run.
        JobNotSucceededError: the job has not succeeded.
        DatasetNotFoundError: the run's dataset no longer exists in the project.
    """
    run = _find_emotions_run(session, project_id, job_id)
    session.commit()
    first_post_day, last_post_day = _scores_dao(run).read_post_days()
    return PostDays(first_post_day=first_post_day, last_post_day=last_post_day)


def read_population_scores_over_time(
    session: Session,
    project_id: int,
    job_id: int,
    period: PeriodParams,
    weighting: Weighting = Weighting.AUTHOR,
) -> PopulationScoresOverTime:
    """Return every population of a finished emotions run in every period it has a post in.

    Raises:
        JobNotFoundError: no such job in the project, or it is not an emotions run.
        JobNotSucceededError: the job has not succeeded.
        DatasetNotFoundError: the run's dataset no longer exists in the project.
    """
    run = _find_emotions_run(session, project_id, job_id)
    session.commit()
    rows = _read_periods(run, period, weighting).to_pylist()
    return PopulationScoresOverTime(
        items=[
            PopulationPeriodScores(
                period_start=row.pop("period_start"),
                population=row.pop("population"),
                post_count=row.pop("post_count"),
                author_count=row.pop("author_count"),
                scores=row,
            )
            for row in rows
        ],
        weighting=weighting,
        **_scores_source(run),
    )


def export_author_scores(
    session: Session, project_id: int, job_id: int, export_format: ExportFormat
) -> tuple[str, Iterator[bytes]]:
    """Return the file name and the content of every author's scores, as read_author_scores.

    Every expected error is raised here, before the first byte of the content.

    Raises:
        JobNotFoundError: no such job in the project, or it is not an emotions run.
        JobNotSucceededError: the job has not succeeded.
        DatasetNotFoundError: the run's dataset no longer exists in the project.
        NotExportableToExcelError: the authors do not fit in an Excel workbook.
    """
    run = _find_emotions_run(session, project_id, job_id)
    session.commit()
    dao = _scores_dao(run)
    filename = _filename(run, "authors", export_format)
    if export_format is ExportFormat.CSV:
        return filename, iter_csv(AUTHOR_SCHEMA, dao.iter_author_scores())
    with closing(dao.iter_author_scores()) as tables:
        workbook = build_xlsx(AUTHOR_SCHEMA, tables, dao.count_authors(), _about(run, None))
    return filename, iter_file(workbook)


def export_population_scores(
    session: Session,
    project_id: int,
    job_id: int,
    export_format: ExportFormat,
    weighting: Weighting = Weighting.AUTHOR,
) -> tuple[str, Iterator[bytes]]:
    """Return the file name and the content of every population's scores, as the API's.

    Raises:
        JobNotFoundError: no such job in the project, or it is not an emotions run.
        JobNotSucceededError: the job has not succeeded.
        DatasetNotFoundError: the run's dataset no longer exists in the project.
        NotExportableToExcelError: the populations do not fit in an Excel workbook.
    """
    run = _find_emotions_run(session, project_id, job_id)
    session.commit()
    table, _ = _scores_dao(run).read_population_scores(weighting)
    filename = _filename(run, f"populations-{weighting}-weighted", export_format)
    about = _about(run, weighting)
    return filename, _export_table(POPULATION_SCHEMA, table, export_format, about)


def export_population_scores_over_time(
    session: Session,
    project_id: int,
    job_id: int,
    period: PeriodParams,
    export_format: ExportFormat,
    weighting: Weighting = Weighting.AUTHOR,
) -> tuple[str, Iterator[bytes]]:
    """Return the file name and the content of the populations over time, as the API's.

    Raises:
        JobNotFoundError: no such job in the project, or it is not an emotions run.
        JobNotSucceededError: the job has not succeeded.
        DatasetNotFoundError: the run's dataset no longer exists in the project.
        NotExportableToExcelError: the rows do not fit in an Excel workbook.
    """
    run = _find_emotions_run(session, project_id, job_id)
    session.commit()
    table = _read_periods(run, period, weighting)
    filename = _filename(
        run, f"populations-by-{period.resolution}-{weighting}-weighted", export_format
    )
    about = [
        *_about(run, weighting),
        ("Resolution", period.resolution),
        ("From", period.from_.isoformat() if period.from_ else "The earliest post"),
        ("To", period.to.isoformat() if period.to else "The latest post"),
        ("Time zone", "UTC; a week starts on Monday, a year on 1 January"),
    ]
    return filename, _export_table(POPULATION_PERIOD_SCHEMA, table, export_format, about)


def _find_emotions_run(session: Session, project_id: int, job_id: int) -> FinishedRun:
    return find_finished_run(session, project_id, job_id, job_type=MODULE.name)


def _scores_dao(run: FinishedRun) -> EmotionScoresDAO:
    return EmotionScoresDAO(list_part_files(run.run_dir), ParquetDAO(run.dataset_dir))


def _read_periods(run: FinishedRun, period: PeriodParams, weighting: Weighting) -> pa.Table:
    return _scores_dao(run).read_population_scores_over_time(
        period.resolution, period.from_, period.to, weighting
    )


def _export_table(
    schema: pa.Schema,
    table: pa.Table,
    export_format: ExportFormat,
    about: list[tuple[str, str]],
) -> Iterator[bytes]:
    if export_format is ExportFormat.CSV:
        return iter_csv(schema, [table])
    return iter_file(build_xlsx(schema, [table], table.num_rows, about))


def _scores_source(run: FinishedRun) -> dict[str, Any]:
    return {
        "aggregation_version": AGGREGATION_VERSION,
        "provenance": run.metadata.config.get("provenance"),
        "note": RESEARCH_ESTIMATES_NOTE,
    }


def _about(run: FinishedRun, weighting: Weighting | None) -> list[tuple[str, str]]:
    """The About sheet's rows; weighting None for the authors, whom no weighting changes."""
    rules = [("Aggregation rules", AUTHOR_RULES)]
    if weighting is not None:
        rules = [
            ("Weighting", WEIGHTING_NAMES[weighting]),
            ("Aggregation rules", AGGREGATION_RULES[weighting]),
        ]
    return [
        *describe_run(run),
        ("Aggregation version", AGGREGATION_VERSION),
        *rules,
        ("Aggregation status", AGGREGATION_STATUS),
    ]


def _filename(run: FinishedRun, table: str, export_format: ExportFormat) -> str:
    return f"job-{run.job.id}-{run.job.type}-{table}.{export_format}"
