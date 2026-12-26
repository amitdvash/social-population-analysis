"""Population emotion and sentiment scores over time, read from a run (#174)."""

import json
from collections.abc import Callable
from datetime import date
from functools import partial
from typing import Any

import pytest
from sqlalchemy.orm import Session

from src.emotions import service
from src.emotions.constants import AGGREGATION_RULES, AGGREGATION_STATUS, SCORE_COLUMNS
from src.emotions.schemas import PeriodParams, PopulationPeriodScores, Resolution, Weighting
from src.jobs.constants import JobStatus
from src.jobs.exceptions import JobNotFoundError, JobNotSucceededError
from src.jobs.models import Job
from src.projects import service as projects_service
from src.projects.types import ProjectAccess
from src.shared.export import ExportFormat
from tests.emotions.helpers import (
    CAMP_AUTHORS,
    CAMP_POSTS,
    MISSING_JOB_ID,
    PostTimes,
    RunScored,
    ScoredPosts,
)
from tests.emotions.test_run import EXPECTED_PROVENANCE
from tests.emotions.test_scores import FLOAT32, csv_rows, xlsx_rows

HEADER = ["period_start", "population", "post_count", "author_count", *SCORE_COLUMNS]

# docs/adr/emotions-module.md, "Addendum: scores over time", "Example". Monday 7/12/2026
# starts a week; a2 is posted on Monday 14/12 in Israel, but on Sunday 13/12 in UTC.
EXAMPLE_AUTHORS = b"author_id,camp\nA,P\nB,P\n"
EXAMPLE_POSTS: ScoredPosts = {
    "a1": ("A", {"emotion_joy": 0.8}),
    "a2": ("A", {"emotion_joy": 0.4}),
    "b1": ("B", {"emotion_joy": 0.2}),
    "a3": ("A", {"emotion_joy": 0.1}),
}
EXAMPLE_TIMES = {
    "a1": "2026-12-07T10:00:00Z",
    "a2": "2026-12-13T23:30:00Z",
    "b1": "2026-12-09T12:00:00Z",
    "a3": "2026-12-14T08:00:00Z",
}


# CAMP_POSTS over 2023, 2024 and 2026, with no post in 2025. p6 and p7 straddle the UTC new
# year, and p2 is posted on 1/1/2024 in Israel but on 31/12/2023 in UTC.
YEAR_TIMES: PostTimes = {
    "p1": "2023-06-01T12:00:00Z",
    "p2": "2024-01-01T01:30:00+02:00",
    "p3": "2024-03-01T10:00:00Z",
    "p4": "2024-11-01T10:00:00Z",
    "p5": "2024-07-01T10:00:00Z",
    "p6": "2023-12-31T23:59:59Z",
    "p7": "2024-01-01T00:00:00Z",
    "p8": "2026-05-01T10:00:00Z",
}


@pytest.fixture
def example_run(run_scored: RunScored) -> Job:
    return run_scored(EXAMPLE_AUTHORS, EXAMPLE_POSTS, EXAMPLE_TIMES)


@pytest.fixture
def yearly_camp_run(run_scored: RunScored) -> Job:
    return run_scored(CAMP_AUTHORS, CAMP_POSTS, YEAR_TIMES)


def period(
    resolution: str, first_day: str | None = None, last_day: str | None = None
) -> PeriodParams:
    return PeriodParams.model_validate(
        {"resolution": resolution, "from": first_day, "to": last_day}
    )


def over_time(session: Session, job: Job, params: PeriodParams) -> list[PopulationPeriodScores]:
    return service.read_population_scores_over_time(session, job.project_id, job.id, params).items


def joy_rows(
    session: Session, job: Job, params: PeriodParams
) -> list[tuple[date, str | None, int, int, float]]:
    return [
        (
            row.period_start,
            row.population,
            row.post_count,
            row.author_count,
            row.scores["emotion_joy"],
        )
        for row in over_time(session, job, params)
    ]


def approx_rows(rows: list[tuple[str, str | None, int, int, float]]) -> list[tuple[Any, ...]]:
    return [
        (date.fromisoformat(day), population, posts, authors, pytest.approx(joy, abs=FLOAT32))
        for day, population, posts, authors, joy in rows
    ]


def download(
    session: Session, job: Job, params: PeriodParams, export_format: ExportFormat
) -> bytes:
    _, content = service.export_population_scores_over_time(
        session, job.project_id, job.id, params, export_format
    )
    return b"".join(content)


def api_rows(session: Session, job: Job, params: PeriodParams) -> list[tuple[Any, ...]]:
    """The API's rows, as the files' columns give them, the date as its ISO text."""
    return [
        (
            row.period_start.isoformat(),
            row.population,
            row.post_count,
            row.author_count,
            *row.scores.values(),
        )
        for row in over_time(session, job, params)
    ]


def test_the_adr_s_worked_example(db_session: Session, example_run: Job) -> None:
    # A's two posts of the first week count once, as their mean 0.6; by posts, P would score
    # 0.467. B has no post in the second week, so only A counts there.
    assert joy_rows(db_session, example_run, period("week")) == approx_rows(
        [("2026-12-07", "P", 3, 2, 0.4), ("2026-12-14", "P", 1, 1, 0.1)]
    )
    # The range cuts the first week: only a2 and b1 are in it.
    assert joy_rows(db_session, example_run, period("week", "2026-12-09")) == approx_rows(
        [("2026-12-07", "P", 2, 2, 0.3), ("2026-12-14", "P", 1, 1, 0.1)]
    )


@pytest.mark.parametrize(
    ("resolution", "expected"),
    [
        pytest.param(
            "day",
            [
                ("2026-11-29", "alpha", 1, 1, 0.2),
                ("2026-11-29", None, 1, 1, 0.4),
                ("2026-11-30", "beta", 2, 1, 0.9),
                ("2026-11-30", None, 1, 1, 0.8),
                ("2026-12-01", "beta", 1, 1, 0.9),
                ("2026-12-02", "beta", 1, 1, 0.1),
                ("2026-12-02", None, 1, 1, 0.0),
            ],
            id="day",
        ),
        pytest.param(
            "week",
            [
                ("2026-11-23", "alpha", 1, 1, 0.2),
                ("2026-11-23", None, 1, 1, 0.4),
                ("2026-11-30", "beta", 4, 2, 0.5),
                ("2026-11-30", None, 2, 2, 0.4),
            ],
            id="week",
        ),
        pytest.param(
            "month",
            [
                ("2026-11-01", "alpha", 1, 1, 0.2),
                ("2026-11-01", "beta", 2, 1, 0.9),
                ("2026-11-01", None, 2, 1, 0.6),
                ("2026-12-01", "beta", 2, 2, 0.5),
                ("2026-12-01", None, 1, 1, 0.0),
            ],
            id="month",
        ),
    ],
)
def test_each_resolution_groups_the_posts_by_their_utc_period(
    db_session: Session,
    dated_camp_run: Job,
    resolution: str,
    expected: list[tuple[str, str | None, int, int, float]],
) -> None:
    assert joy_rows(db_session, dated_camp_run, period(resolution)) == approx_rows(expected)


def test_an_author_counts_once_in_a_period_whatever_their_posts(
    db_session: Session, dated_camp_run: Job
) -> None:
    beta = over_time(db_session, dated_camp_run, period("week"))[2]

    # a1 has three posts at 0.9 in the week and a2 one at 0.1: by posts, the mean would be 0.7.
    assert (beta.period_start, beta.population) == (date(2026, 11, 30), "beta")
    assert (beta.post_count, beta.author_count) == (4, 2)
    assert beta.scores["emotion_joy"] == pytest.approx(0.5, abs=FLOAT32)


def test_every_score_column_of_the_populations_in_order(
    db_session: Session, dated_camp_run: Job
) -> None:
    rows = over_time(db_session, dated_camp_run, period("week"))
    nobody = rows[3]

    assert {tuple(row.scores) for row in rows} == {SCORE_COLUMNS}
    # n1's 0.8 and n2's 0; n2's Ekman joy is its amusement.
    assert nobody.population is None
    assert nobody.scores["emotion_amusement"] == pytest.approx(0.25, abs=FLOAT32)
    assert nobody.scores["ekman_joy"] == pytest.approx(0.65, abs=FLOAT32)


@pytest.mark.parametrize(
    ("first_day", "last_day", "expected"),
    [
        pytest.param(
            "2026-11-30",
            "2026-12-01",
            [
                ("2026-11-30", "beta", 2, 1, 0.9),
                ("2026-11-30", None, 1, 1, 0.8),
                ("2026-12-01", "beta", 1, 1, 0.9),
            ],
            id="both ends inclusive",
        ),
        pytest.param(
            "2026-12-02", None, [("2026-12-02", "beta", 1, 1, 0.1), ("2026-12-02", None, 1, 1, 0.0)]
        ),
        pytest.param(
            None,
            "2026-11-29",
            [("2026-11-29", "alpha", 1, 1, 0.2), ("2026-11-29", None, 1, 1, 0.4)],
        ),
        pytest.param("2026-12-01", "2026-12-01", [("2026-12-01", "beta", 1, 1, 0.9)], id="one day"),
        pytest.param("2027-01-01", None, [], id="no post in the range"),
    ],
)
def test_from_and_to_limit_the_posts_by_their_utc_date(
    db_session: Session,
    dated_camp_run: Job,
    first_day: str | None,
    last_day: str | None,
    expected: list[tuple[str, str | None, int, int, float]],
) -> None:
    params = period("day", first_day, last_day)

    assert joy_rows(db_session, dated_camp_run, params) == approx_rows(expected)


def test_a_range_that_cuts_a_period_holds_only_its_posts_inside(
    db_session: Session, dated_camp_run: Job
) -> None:
    # The week of 30/11 from 1/12: a1's p3 and a2's p5 in beta, n2's p8 without a population.
    rows = joy_rows(db_session, dated_camp_run, period("week", "2026-12-01"))

    assert rows == approx_rows([("2026-11-30", "beta", 2, 2, 0.5), ("2026-11-30", None, 1, 1, 0.0)])


def test_each_utc_year_with_posts_has_a_row_per_population(
    db_session: Session, yearly_camp_run: Job
) -> None:
    rows = joy_rows(db_session, yearly_camp_run, period("year"))

    # In 2024, a1 has two posts at 0.9 and a2 one at 0.1: by posts, beta would score 0.633.
    # 2025 has no post, so no row.
    assert rows == approx_rows(
        [
            ("2023-01-01", "alpha", 1, 1, 0.2),
            ("2023-01-01", "beta", 1, 1, 0.9),
            ("2023-01-01", None, 1, 1, 0.4),
            ("2024-01-01", "beta", 3, 2, 0.5),
            ("2024-01-01", None, 1, 1, 0.8),
            ("2026-01-01", None, 1, 1, 0.0),
        ]
    )


def test_a_range_inside_a_year_keeps_only_its_posts(
    db_session: Session, yearly_camp_run: Job
) -> None:
    # Only a1's p3 (0.9) and n1's p7 (0.8) of 2024; a2's p5 (July) and a1's p4 (November) are out.
    rows = joy_rows(db_session, yearly_camp_run, period("year", "2024-01-01", "2024-06-30"))

    assert rows == approx_rows([("2024-01-01", "beta", 1, 1, 0.9), ("2024-01-01", None, 1, 1, 0.8)])


def test_a_year_without_posts_is_an_empty_list(db_session: Session, yearly_camp_run: Job) -> None:
    assert over_time(db_session, yearly_camp_run, period("year", "2025-01-01", "2025-12-31")) == []


def test_a_range_without_posts_is_empty_in_every_file(
    db_session: Session, dated_camp_run: Job
) -> None:
    params = period("month", "2020-01-01", "2020-12-31")

    assert over_time(db_session, dated_camp_run, params) == []
    assert csv_rows(download(db_session, dated_camp_run, params, ExportFormat.CSV)) == [HEADER]
    assert xlsx_rows(download(db_session, dated_camp_run, params, ExportFormat.XLSX)) == [
        tuple(HEADER)
    ]


def test_to_before_from_is_refused() -> None:
    with pytest.raises(ValueError, match="to must not be before from"):
        period("day", "2026-12-02", "2026-12-01")


def test_the_response_states_the_aggregation_version_the_models_and_the_note(
    db_session: Session, example_run: Job
) -> None:
    response = service.read_population_scores_over_time(
        db_session, example_run.project_id, example_run.id, period("day")
    )

    assert response.aggregation_version == "3"
    assert response.provenance == EXPECTED_PROVENANCE
    assert response.note.startswith("The scores are research estimates")


# The run fixture and the query of each file-against-API check: every resolution on the
# dated run, and years on the run that spans several.
DOWNLOAD_CASES = [
    *(
        pytest.param("dated_camp_run", period(resolution, "2026-11-30"), id=resolution)
        for resolution in Resolution
    ),
    pytest.param("yearly_camp_run", period("year"), id="several years"),
]


@pytest.mark.parametrize(("run", "params"), DOWNLOAD_CASES)
def test_a_csv_download_has_the_api_s_rows_columns_and_values(
    db_session: Session, request: pytest.FixtureRequest, run: str, params: PeriodParams
) -> None:
    job = request.getfixturevalue(run)

    header, *body = csv_rows(download(db_session, job, params, ExportFormat.CSV))

    typed = [
        (row[0], row[1] or None, int(row[2]), int(row[3]), *(float(cell) for cell in row[4:]))
        for row in body
    ]
    assert header == HEADER
    assert typed == api_rows(db_session, job, params)


@pytest.mark.parametrize(("run", "params"), DOWNLOAD_CASES)
def test_an_excel_download_has_the_api_s_rows_columns_and_values(
    db_session: Session, request: pytest.FixtureRequest, run: str, params: PeriodParams
) -> None:
    job = request.getfixturevalue(run)

    header, *body = xlsx_rows(download(db_session, job, params, ExportFormat.XLSX))

    assert list(header) == HEADER
    assert body == [pytest.approx(row, rel=1e-15) for row in api_rows(db_session, job, params)]


@pytest.mark.parametrize(
    ("first_day", "last_day", "stated_from", "stated_to"),
    [
        ("2026-12-01", "2026-12-31", "2026-12-01", "2026-12-31"),
        (None, None, "The earliest post", "The latest post"),
    ],
)
def test_the_about_sheet_states_the_run_the_rules_and_the_periods(
    db_session: Session,
    example_run: Job,
    first_day: str | None,
    last_day: str | None,
    stated_from: str,
    stated_to: str,
) -> None:
    params = period("week", first_day, last_day)

    content = download(db_session, example_run, params, ExportFormat.XLSX)

    about = dict(xlsx_rows(content, "About"))
    assert about["Analysis"] == "emotions"
    assert about["Job id"] == str(example_run.id)
    assert json.loads(about["Provenance"]) == EXPECTED_PROVENANCE
    assert about["Note"].startswith("The scores are research estimates")
    assert about["Aggregation version"] == "3"
    assert about["Weighting"] == "Each author counts once"
    assert about["Aggregation rules"] == AGGREGATION_RULES[Weighting.AUTHOR]
    assert about["Aggregation status"] == AGGREGATION_STATUS
    assert (about["Resolution"], about["From"], about["To"]) == ("week", stated_from, stated_to)
    assert about["Time zone"] == "UTC; a week starts on Monday, a year on 1 January"


@pytest.mark.parametrize("export_format", list(ExportFormat))
def test_the_file_name_states_the_resolution_and_the_weighting(
    db_session: Session, example_run: Job, export_format: ExportFormat
) -> None:
    filename, _ = service.export_population_scores_over_time(
        db_session, example_run.project_id, example_run.id, period("month"), export_format
    )

    assert filename == (
        f"job-{example_run.id}-emotions-populations-by-month-author-weighted.{export_format}"
    )


@pytest.mark.parametrize("export_format", list(ExportFormat))
def test_the_transaction_ends_before_the_content_is_sent(
    db_session: Session, example_run: Job, export_format: ExportFormat
) -> None:
    service.export_population_scores_over_time(
        db_session, example_run.project_id, example_run.id, period("day"), export_format
    )

    assert not db_session.in_transaction()


READS: list[Callable[[Session, int, int], object]] = [
    partial(service.read_population_scores_over_time, period=period("week")),
    *(
        partial(
            service.export_population_scores_over_time,
            period=period("week"),
            export_format=export_format,
        )
        for export_format in ExportFormat
    ),
]


@pytest.mark.parametrize("status", [JobStatus.SUCCEEDED, JobStatus.RUNNING])
@pytest.mark.parametrize("read", READS)
def test_a_job_of_another_type_is_not_found_whatever_its_status(
    db_session: Session,
    example_run: Job,
    read: Callable[[Session, int, int], object],
    status: JobStatus,
) -> None:
    example_run.type = "questionnaire"
    example_run.status = status
    db_session.flush()

    with pytest.raises(JobNotFoundError):
        read(db_session, example_run.project_id, example_run.id)


@pytest.mark.parametrize("read", READS)
def test_a_job_of_another_project_or_a_missing_one_is_not_found(
    db_session: Session,
    access: ProjectAccess,
    example_run: Job,
    read: Callable[[Session, int, int], object],
) -> None:
    other = projects_service.create_project(db_session, access.user, "Other")

    with pytest.raises(JobNotFoundError):
        read(db_session, other.id, example_run.id)
    with pytest.raises(JobNotFoundError):
        read(db_session, example_run.project_id, MISSING_JOB_ID)


@pytest.mark.parametrize("read", READS)
def test_a_run_that_has_not_succeeded_is_refused(
    db_session: Session, example_run: Job, read: Callable[[Session, int, int], object]
) -> None:
    example_run.status = JobStatus.FAILED
    db_session.flush()

    with pytest.raises(JobNotSucceededError):
        read(db_session, example_run.project_id, example_run.id)
