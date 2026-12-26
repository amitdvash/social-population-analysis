"""Emotion and sentiment scores per author and per population, read from a run (#125)."""

import csv
import gc
import io
import json
from collections.abc import Callable, Generator
from contextlib import contextmanager
from functools import partial
from typing import Any

import duckdb
import pyarrow.parquet as pq
import pytest
from openpyxl import load_workbook
from sqlalchemy.orm import Session

from src.clients import duckdb as duckdb_client
from src.emotions import dao, service
from src.emotions.constants import (
    AGGREGATION_RULES,
    AGGREGATION_STATUS,
    AUTHOR_RULES,
    EMOTION_COLUMNS,
    RESULT_SCHEMA,
    SCORE_COLUMNS,
)
from src.emotions.schemas import AuthorScores, PopulationScores, Weighting
from src.jobs import service as jobs_service
from src.jobs.constants import JobStatus
from src.jobs.exceptions import JobNotFoundError, JobNotSucceededError
from src.jobs.models import Job
from src.projects import service as projects_service
from src.projects.types import ProjectAccess
from src.shared.analysis import PopulationChoice
from src.shared.export import ExportFormat
from tests.emotions.helpers import (
    CAMP_AUTHORS,
    CAMP_POSTS,
    MISSING_JOB_ID,
    RunScored,
    ScoredPosts,
)
from tests.emotions.test_run import EXPECTED_PROVENANCE

# Stored scores are float32, so a mean of them is exact to about 1e-7.
FLOAT32 = 1e-6

# docs/adr/emotions-module.md, decision 10, "Example": author A has two posts, author B one.
EXAMPLE_AUTHORS = b"author_id,camp\nA,P\nB,P\n"
EXAMPLE_POSTS: ScoredPosts = {
    "a1": (
        "A",
        {
            "emotion_anger": 0.9,
            "emotion_annoyance": 0.1,
            "sentiment_negative": 0.8,
            "sentiment_neutral": 0.1,
            "sentiment_positive": 0.1,
        },
    ),
    "a2": (
        "A",
        {
            "emotion_anger": 0.1,
            "emotion_annoyance": 0.9,
            "sentiment_negative": 0.5,
            "sentiment_neutral": 0.3,
            "sentiment_positive": 0.2,
        },
    ),
    "b1": (
        "B",
        {
            "emotion_anger": 0.3,
            "emotion_annoyance": 0.1,
            "emotion_disapproval": 0.2,
            "sentiment_negative": 0.2,
            "sentiment_neutral": 0.5,
            "sentiment_positive": 0.3,
        },
    ),
}
EXAMPLE_COLUMNS = [
    "emotion_anger",
    "emotion_annoyance",
    "emotion_disapproval",
    "ekman_anger",
    "sentiment_negative",
    "sentiment_positive",
    "polarity",
]

CAMP_AUTHOR_ORDER = [("z1", "alpha"), ("a1", "beta"), ("a2", "beta"), ("n1", None), ("n2", None)]

EXPORTS = {
    "authors": service.export_author_scores,
    "populations": service.export_population_scores,
}
HEADERS = {
    "authors": ["author_id", "population", "post_count", *SCORE_COLUMNS],
    "populations": ["population", "author_count", *SCORE_COLUMNS],
}


@pytest.fixture
def example_run(run_scored: RunScored) -> Job:
    return run_scored(EXAMPLE_AUTHORS, EXAMPLE_POSTS)


def all_authors(session: Session, job: Job) -> list[AuthorScores]:
    return service.read_author_scores(session, job.project_id, job.id, 1, 100).items


def populations(session: Session, job: Job) -> list[PopulationScores]:
    return service.read_population_scores(session, job.project_id, job.id).items


def api_rows(session: Session, job: Job, table: str) -> list[tuple[Any, ...]]:
    """The rows of the API's table, as the files' columns give them."""
    if table == "authors":
        return [
            (row.author_id, row.population, row.post_count, *row.scores.values())
            for row in all_authors(session, job)
        ]
    return [
        (row.population, row.author_count, *row.scores.values())
        for row in populations(session, job)
    ]


def picked(scores: dict[str, float], columns: list[str]) -> list[float]:
    return [scores[column] for column in columns]


def download(session: Session, job: Job, table: str, export_format: ExportFormat) -> bytes:
    export = EXPORTS[table]
    _, content = export(session, job.project_id, job.id, export_format)
    return b"".join(content)


def csv_rows(content: bytes) -> list[list[str]]:
    return list(csv.reader(io.StringIO(content.decode("utf-8"), newline="")))


def xlsx_rows(content: bytes, sheet: str = "Results") -> list[tuple[Any, ...]]:
    return list(load_workbook(io.BytesIO(content))[sheet].iter_rows(values_only=True))


def test_the_adr_s_worked_example(db_session: Session, example_run: Job) -> None:
    author_a, author_b = all_authors(db_session, example_run)
    [population] = populations(db_session, example_run)

    assert (author_a.author_id, author_a.population, author_a.post_count) == ("A", "P", 2)
    assert picked(author_a.scores, EXAMPLE_COLUMNS) == pytest.approx(
        [0.5, 0.5, 0.0, 0.9, 0.65, 0.15, -0.5], abs=FLOAT32
    )
    assert (author_b.author_id, author_b.population, author_b.post_count) == ("B", "P", 1)
    assert picked(author_b.scores, EXAMPLE_COLUMNS) == pytest.approx(
        [0.3, 0.1, 0.2, 0.3, 0.2, 0.3, 0.1], abs=FLOAT32
    )
    assert (population.population, population.author_count) == ("P", 2)
    assert picked(population.scores, EXAMPLE_COLUMNS) == pytest.approx(
        [0.4, 0.3, 0.1, 0.6, 0.425, 0.225, -0.2], abs=FLOAT32
    )


def test_an_author_with_many_posts_weighs_the_same_as_an_author_with_one(
    db_session: Session, camp_run: Job
) -> None:
    beta = populations(db_session, camp_run)[1]

    # a1 has three posts at 0.9 and a2 one at 0.1: by posts, the mean would be 0.7.
    assert beta.population == "beta"
    assert beta.author_count == 2
    assert beta.scores["emotion_joy"] == pytest.approx(0.5, abs=FLOAT32)


def test_two_populations_and_the_authors_without_one(db_session: Session, camp_run: Job) -> None:
    columns = ["emotion_joy", "emotion_amusement", "ekman_joy", "polarity"]

    rows = [
        (row.population, row.author_count, picked(row.scores, columns))
        for row in populations(db_session, camp_run)
    ]

    assert rows == [
        ("alpha", 1, pytest.approx([0.2, 0.0, 0.2, 0.6], abs=FLOAT32)),
        ("beta", 2, pytest.approx([0.5, 0.0, 0.5, 0.0], abs=FLOAT32)),
        # n1 averages 0.6 over two posts and n2 has 0; n2's Ekman joy is its amusement.
        (None, 2, pytest.approx([0.3, 0.25, 0.55, 0.0], abs=FLOAT32)),
    ]


def test_the_post_count_is_every_post_the_run_scored(db_session: Session, camp_run: Job) -> None:
    listed = service.read_population_scores(db_session, camp_run.project_id, camp_run.id)

    assert listed.post_count == len(CAMP_POSTS)


def test_a_run_of_some_populations_counts_only_their_posts(
    db_session: Session, run_scored: RunScored
) -> None:
    # beta's a1 has three posts and a2 one; alpha's z1 and the others are not scored.
    job = run_scored(CAMP_AUTHORS, CAMP_POSTS, populations=[PopulationChoice(population="beta")])

    listed = service.read_population_scores(db_session, job.project_id, job.id)

    assert [(row.population, row.author_count) for row in listed.items] == [("beta", 2)]
    assert listed.post_count == 4


def test_a_sampled_run_scores_only_its_sample_and_records_the_posts_it_scored(
    db_session: Session, run_scored: RunScored
) -> None:
    job = run_scored(
        CAMP_AUTHORS, CAMP_POSTS, populations=[PopulationChoice(population="beta", authors=1)]
    )

    listed = service.read_population_scores(db_session, job.project_id, job.id)
    selection = jobs_service.recorded_selection(job)

    assert [(row.population, row.author_count) for row in listed.items] == [("beta", 1)]
    # "Posts analyzed" on the results page and "Posts" on the runs list.
    assert selection is not None
    assert (selection.authors, selection.posts) == (1, listed.post_count)


def test_authors_come_by_population_with_the_ones_without_last_then_by_id(
    db_session: Session, camp_run: Job
) -> None:
    rows = all_authors(db_session, camp_run)

    assert [(row.author_id, row.population) for row in rows] == CAMP_AUTHOR_ORDER
    assert [row.post_count for row in rows] == [1, 3, 1, 2, 1]


def test_pages_split_the_same_order_and_a_page_past_the_end_is_empty(
    db_session: Session, camp_run: Job
) -> None:
    pages = [
        service.read_author_scores(db_session, camp_run.project_id, camp_run.id, page, 2)
        for page in (1, 2, 3, 4)
    ]

    assert [page.total for page in pages] == [5, 5, 5, 5]
    assert [[(row.author_id, row.population) for row in page.items] for page in pages] == [
        CAMP_AUTHOR_ORDER[0:2],
        CAMP_AUTHOR_ORDER[2:4],
        CAMP_AUTHOR_ORDER[4:5],
        [],
    ]


def test_every_score_has_its_column_name_in_order(db_session: Session, example_run: Job) -> None:
    [author] = all_authors(db_session, example_run)[:1]
    [population] = populations(db_session, example_run)

    assert list(author.scores) == list(SCORE_COLUMNS)
    assert list(population.scores) == list(SCORE_COLUMNS)
    # The 27 labels of the model's order without neutral, then neutral next to the groups.
    assert SCORE_COLUMNS[:27] == EMOTION_COLUMNS[:-1]
    assert EMOTION_COLUMNS[-1] == "emotion_neutral"
    assert SCORE_COLUMNS[27:] == (
        "ekman_anger",
        "ekman_disgust",
        "ekman_fear",
        "ekman_joy",
        "ekman_sadness",
        "ekman_surprise",
        "emotion_neutral",
        "sentiment_negative",
        "sentiment_neutral",
        "sentiment_positive",
        "polarity",
    )


def test_a_dataset_without_a_population_column_has_one_group_of_every_author(
    db_session: Session, camp_run: Job
) -> None:
    # Datasets uploaded before #115 have no population column in authors.parquet.
    run = jobs_service.find_finished_run(db_session, camp_run.project_id, camp_run.id)
    authors_path = run.dataset_dir / "authors.parquet"
    pq.write_table(pq.read_table(authors_path).drop_columns("population"), authors_path)

    authors = all_authors(db_session, camp_run)
    [group] = populations(db_session, camp_run)

    assert [(row.author_id, row.population) for row in authors] == [
        ("a1", None),
        ("a2", None),
        ("n1", None),
        ("n2", None),
        ("z1", None),
    ]
    assert (group.population, group.author_count) == (None, 5)
    assert group.scores["emotion_joy"] == pytest.approx(
        (0.2 + 0.9 + 0.1 + 0.6 + 0.0) / 5, abs=FLOAT32
    )


def remove_parts(job: Job) -> None:
    for path in jobs_service.run_directory(job.id).glob("part-*.parquet"):
        path.unlink()


def replace_parts_with_an_empty_one(job: Job) -> None:
    remove_parts(job)
    pq.write_table(
        RESULT_SCHEMA.empty_table(), jobs_service.run_directory(job.id) / "part-00000.parquet"
    )


@pytest.mark.parametrize(
    "empty_results",
    [
        pytest.param(remove_parts, id="no part file"),
        pytest.param(replace_parts_with_an_empty_one, id="a part without rows"),
    ],
)
def test_a_run_without_scored_posts_gives_empty_tables(
    db_session: Session, camp_run: Job, empty_results: Callable[[Job], None]
) -> None:
    # Ingestion refuses a dataset without posts, so a run always has a row; these are the
    # shapes an empty run would take.
    empty_results(camp_run)

    page = service.read_author_scores(db_session, camp_run.project_id, camp_run.id, 1, 20)

    assert (page.items, page.total) == ([], 0)
    listed = service.read_population_scores(db_session, camp_run.project_id, camp_run.id)
    assert (listed.items, listed.post_count) == ([], 0)
    for table, header in HEADERS.items():
        assert csv_rows(download(db_session, camp_run, table, ExportFormat.CSV)) == [header]
        assert xlsx_rows(download(db_session, camp_run, table, ExportFormat.XLSX)) == [
            tuple(header)
        ]


def test_responses_state_the_aggregation_version_the_models_and_the_note(
    db_session: Session, example_run: Job
) -> None:
    page = service.read_author_scores(db_session, example_run.project_id, example_run.id, 1, 20)
    listed = service.read_population_scores(db_session, example_run.project_id, example_run.id)

    for response in (page, listed):
        assert response.aggregation_version == "3"
        assert response.provenance == EXPECTED_PROVENANCE
        assert response.note == (
            "The scores are research estimates of traits in text, not a diagnosis of any person."
        )


@pytest.mark.parametrize("table", ["authors", "populations"])
def test_a_csv_download_has_the_api_s_rows_columns_and_values(
    db_session: Session, camp_run: Job, table: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The five authors stream in three chunks.
    monkeypatch.setattr(dao, "_STREAM_ROWS", 2)

    header, *body = csv_rows(download(db_session, camp_run, table, ExportFormat.CSV))

    texts = 2 if table == "authors" else 1
    typed = [
        (
            *(cell or None for cell in row[:texts]),
            int(row[texts]),
            *(float(cell) for cell in row[texts + 1 :]),
        )
        for row in body
    ]
    assert header == HEADERS[table]
    assert typed == api_rows(db_session, camp_run, table)


@pytest.mark.parametrize("table", ["authors", "populations"])
def test_an_excel_download_has_the_api_s_rows_columns_and_values(
    db_session: Session, camp_run: Job, table: str
) -> None:
    header, *body = xlsx_rows(download(db_session, camp_run, table, ExportFormat.XLSX))

    assert list(header) == HEADERS[table]
    assert body == [pytest.approx(row, rel=1e-15) for row in api_rows(db_session, camp_run, table)]


@pytest.mark.parametrize("table", ["authors", "populations"])
def test_the_about_sheet_states_the_run_and_the_provisional_rules(
    db_session: Session, example_run: Job, table: str
) -> None:
    about = dict(xlsx_rows(download(db_session, example_run, table, ExportFormat.XLSX), "About"))

    assert about["Analysis"] == "emotions"
    assert about["Job id"] == str(example_run.id)
    assert json.loads(about["Provenance"]) == EXPECTED_PROVENANCE
    assert about["Note"].startswith("The scores are research estimates")
    assert about["Aggregation version"] == "3"
    if table == "authors":
        assert "Weighting" not in about
        assert about["Aggregation rules"] == AUTHOR_RULES
    else:
        assert about["Weighting"] == "Each author counts once"
        assert about["Aggregation rules"] == AGGREGATION_RULES[Weighting.AUTHOR]
    assert about["Aggregation status"] == AGGREGATION_STATUS
    assert "Provisional" in AGGREGATION_STATUS


@pytest.mark.parametrize("table", ["authors", "populations"])
def test_a_csv_download_is_tabular_only(db_session: Session, example_run: Job, table: str) -> None:
    rows = csv_rows(download(db_session, example_run, table, ExportFormat.CSV))

    assert {len(row) for row in rows} == {len(rows[0])}
    assert len(rows) == (3 if table == "authors" else 2)


@pytest.fixture
def connections(monkeypatch: pytest.MonkeyPatch) -> dict[str, int]:
    """Count the DuckDB connections opened and closed."""
    counts = {"opened": 0, "closed": 0}
    connection = duckdb_client.connection

    @contextmanager
    def counting() -> Generator[duckdb.DuckDBPyConnection]:
        with connection() as conn:
            counts["opened"] += 1
            try:
                yield conn
            finally:
                counts["closed"] += 1

    monkeypatch.setattr(duckdb_client, "connection", counting)
    return counts


def test_a_csv_download_holds_its_connection_only_while_it_streams(
    db_session: Session, camp_run: Job, connections: dict[str, int]
) -> None:
    _, content = service.export_author_scores(
        db_session, camp_run.project_id, camp_run.id, ExportFormat.CSV
    )

    assert next(content).startswith(b'"author_id"')
    assert connections == {"opened": 0, "closed": 0}
    assert next(content).startswith(b'"z1","alpha",1')
    assert connections == {"opened": 1, "closed": 0}
    assert list(content) == []
    assert connections == {"opened": 1, "closed": 1}


def test_a_download_dropped_by_the_client_closes_its_connection(
    db_session: Session, camp_run: Job, connections: dict[str, int]
) -> None:
    _, content = service.export_author_scores(
        db_session, camp_run.project_id, camp_run.id, ExportFormat.CSV
    )
    next(content)
    next(content)

    # What the server does with the response of a client that disconnected.
    del content
    gc.collect()

    assert connections == {"opened": 1, "closed": 1}


def test_an_excel_download_closes_its_connection_before_it_is_sent(
    db_session: Session, camp_run: Job, connections: dict[str, int]
) -> None:
    _, content = service.export_author_scores(
        db_session, camp_run.project_id, camp_run.id, ExportFormat.XLSX
    )

    assert connections["opened"] == connections["closed"] > 0
    assert b"".join(content)


@pytest.mark.parametrize("table", ["authors", "populations"])
@pytest.mark.parametrize("export_format", list(ExportFormat))
def test_the_transaction_ends_before_the_content_is_sent(
    db_session: Session, example_run: Job, table: str, export_format: ExportFormat
) -> None:
    export = EXPORTS[table]
    export(db_session, example_run.project_id, example_run.id, export_format)

    assert not db_session.in_transaction()


def read_authors(session: Session, project_id: int, job_id: int) -> object:
    return service.read_author_scores(session, project_id, job_id, 1, 20)


READS: list[Callable[[Session, int, int], object]] = [
    read_authors,
    service.read_population_scores,
    *(
        partial(export, export_format=export_format)
        for export in EXPORTS.values()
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


@pytest.mark.parametrize("status", [s for s in JobStatus if s is not JobStatus.SUCCEEDED])
def test_a_run_that_has_not_succeeded_is_refused(
    db_session: Session, example_run: Job, status: JobStatus
) -> None:
    example_run.status = status
    db_session.flush()

    with pytest.raises(JobNotSucceededError):
        read_authors(db_session, example_run.project_id, example_run.id)


@pytest.mark.parametrize("read", READS)
def test_every_read_refuses_a_run_that_has_not_succeeded(
    db_session: Session, example_run: Job, read: Callable[[Session, int, int], object]
) -> None:
    example_run.status = JobStatus.FAILED
    db_session.flush()

    with pytest.raises(JobNotSucceededError):
        read(db_session, example_run.project_id, example_run.id)
