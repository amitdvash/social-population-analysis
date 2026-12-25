"""Population scores weighted by author or by post, and the run's first and last post day (#234)."""

import csv
import io
import json
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.emotions import service
from src.emotions.constants import (
    AGGREGATION_RULES,
    EKMAN_MAPPING,
    EMOTION_COLUMNS,
    SCORE_COLUMNS,
    SENTIMENT_COLUMNS,
)
from src.emotions.dao import EmotionScoresDAO
from src.emotions.schemas import PeriodParams, Resolution, Weighting
from src.jobs import service as jobs_service
from src.jobs.models import Job
from src.projects.models import Project
from src.shared.analysis import PopulationChoice
from src.shared.export import ExportFormat
from tests.auth_helpers import OWNER_EMAIL, log_in
from tests.emotions import test_scores, test_scores_over_time
from tests.emotions.helpers import (
    CAMP_AUTHORS,
    CAMP_POSTS,
    CAMP_TIMES,
    MISSING_JOB_ID,
    PostTimes,
    RunScored,
    ScoredPosts,
)
from tests.emotions.test_scores import FLOAT32, csv_rows, xlsx_rows

# The weighting is a sum of products against a mean of means: the same value, up to rounding.
DIRECT = 1e-9

# Population and over-time responses of camp_run's posts at CAMP_TIMES, by the code of
# aggregation version 2, before weighting existed. Author weighting must give them bit for bit.
V2_SNAPSHOT = json.loads((Path(__file__).parent / "aggregation_v2_snapshot.json").read_text())

# Joy, one population: A posts 0.8, 0.6 and 0.7 (mean 0.7), B 0.1, C 0.2 and 0.4 (mean 0.3).
JOY_AUTHORS = b"author_id,camp\nA,P\nB,P\nC,P\n"
JOY_POSTS: ScoredPosts = {
    "a1": ("A", {"emotion_joy": 0.8}),
    "a2": ("A", {"emotion_joy": 0.6}),
    "a3": ("A", {"emotion_joy": 0.7}),
    "b1": ("B", {"emotion_joy": 0.1}),
    "c1": ("C", {"emotion_joy": 0.2}),
    "c2": ("C", {"emotion_joy": 0.4}),
}


def random_run_data() -> tuple[bytes, ScoredPosts, PostTimes]:
    """Seven authors in two populations and none, 60 posts with random scores over two years."""
    rng = np.random.default_rng(234)
    authors = {"r1": "east", "r2": "east", "r3": "east", "r4": "west", "r5": "west"}
    authors_csv = "author_id,camp\n" + "".join(f"{a},{p}\n" for a, p in authors.items())
    authors_csv += "r6,\nr7,\n"
    names = [*authors, "r6", "r7"]
    # Uneven post counts, so the two weightings differ.
    weights = np.array([12, 1, 3, 6, 1, 4, 2], dtype=float)
    posts: ScoredPosts = {}
    times: dict[str, str] = {}
    start = datetime(2025, 1, 1, tzinfo=UTC)
    for i in range(60):
        author = names[rng.choice(len(names), p=weights / weights.sum())]
        values = rng.random(len(SENTIMENT_COLUMNS) + len(EMOTION_COLUMNS))
        posts[f"q{i}"] = (
            author,
            dict(zip(SENTIMENT_COLUMNS + EMOTION_COLUMNS, values.tolist(), strict=True)),
        )
        moment = start + timedelta(minutes=int(rng.integers(0, 2 * 365 * 24 * 60)))
        times[f"q{i}"] = moment.isoformat().replace("+00:00", "Z")
    return authors_csv.encode(), posts, times


RANDOM_AUTHORS, RANDOM_POSTS, RANDOM_TIMES = random_run_data()


@pytest.fixture
def random_run(run_scored: RunScored) -> Job:
    return run_scored(RANDOM_AUTHORS, RANDOM_POSTS, RANDOM_TIMES)


def overall(session: Session, job: Job, weighting: Weighting) -> dict[str | None, Any]:
    listed = service.read_population_scores(session, job.project_id, job.id, weighting)
    return {row.population: row for row in listed.items}


def by_period(
    session: Session, job: Job, params: PeriodParams, weighting: Weighting
) -> dict[tuple[date, str | None], Any]:
    rows = service.read_population_scores_over_time(
        session, job.project_id, job.id, params, weighting
    ).items
    return {(row.period_start, row.population): row for row in rows}


def period(resolution: str, first_day: str | None = None) -> PeriodParams:
    return PeriodParams.model_validate({"resolution": resolution, "from": first_day})


def period_start(day: date, resolution: Resolution) -> date:
    if resolution is Resolution.WEEK:
        return day - timedelta(days=day.weekday())
    if resolution is Resolution.MONTH:
        return day.replace(day=1)
    if resolution is Resolution.YEAR:
        return date(day.year, 1, 1)
    return day


def stored_post_scores(job: Job) -> dict[str, tuple[str, dict[str, float]]]:
    """Each stored post's author and its scores, computed in Python from the part files."""
    table = pq.read_table(sorted(jobs_service.run_directory(job.id).glob("part-*.parquet")))
    posts = {}
    for row in table.to_pylist():
        scores = {name: float(row[name]) for name in SENTIMENT_COLUMNS + EMOTION_COLUMNS}
        for group, labels in EKMAN_MAPPING.items():
            scores[f"ekman_{group}"] = max(scores[f"emotion_{label}"] for label in labels)
        scores["polarity"] = scores["sentiment_positive"] - scores["sentiment_negative"]
        posts[row["post_id"]] = (row["author_id"], scores)
    return posts


def direct_means(
    job: Job, resolution: Resolution | None, weighting: Weighting
) -> dict[Any, dict[str, float]]:
    """Every population's (and period's) means, straight from the posts, in plain Python."""
    population_of = dict(
        (row["author_id"], row["camp"] or None)
        for row in csv.DictReader(io.StringIO(RANDOM_AUTHORS.decode()))
    )
    groups: dict[Any, dict[str, list[dict[str, float]]]] = defaultdict(lambda: defaultdict(list))
    for post_id, (author, scores) in stored_post_scores(job).items():
        day = datetime.fromisoformat(RANDOM_TIMES[post_id]).astimezone(UTC).date()
        population = population_of[author]
        key = population if resolution is None else (period_start(day, resolution), population)
        groups[key][author].append(scores)
    means = {}
    for key, authors in groups.items():
        if weighting is Weighting.POST:
            rows = [scores for posts in authors.values() for scores in posts]
        else:
            rows = [
                {name: sum(p[name] for p in posts) / len(posts) for name in SCORE_COLUMNS}
                for posts in authors.values()
            ]
        means[key] = {name: sum(r[name] for r in rows) / len(rows) for name in SCORE_COLUMNS}
    return means


def test_the_worked_example_of_joy_by_author_and_by_post(
    db_session: Session, run_scored: RunScored
) -> None:
    job = run_scored(JOY_AUTHORS, JOY_POSTS)

    by_author = overall(db_session, job, Weighting.AUTHOR)["P"]
    by_post = overall(db_session, job, Weighting.POST)["P"]

    assert by_author.scores["emotion_joy"] == pytest.approx((0.7 + 0.1 + 0.3) / 3, abs=FLOAT32)
    assert by_post.scores["emotion_joy"] == pytest.approx(2.8 / 6, abs=FLOAT32)
    assert round(by_author.scores["emotion_joy"], 4) == 0.3667
    assert round(by_post.scores["emotion_joy"], 4) == 0.4667


def test_the_adr_s_ekman_and_polarity_example_by_author_and_by_post(
    db_session: Session, run_scored: RunScored
) -> None:
    job = run_scored(test_scores.EXAMPLE_AUTHORS, test_scores.EXAMPLE_POSTS)

    by_author = overall(db_session, job, Weighting.AUTHOR)["P"].scores
    by_post = overall(db_session, job, Weighting.POST)["P"].scores

    # Anger is the highest of its labels in each post: 0.9, 0.9 and 0.3.
    assert by_author["ekman_anger"] == pytest.approx(0.6, abs=FLOAT32)
    assert by_post["ekman_anger"] == pytest.approx(0.7, abs=FLOAT32)
    # Polarity per post: -0.7, -0.3 and 0.1.
    assert by_author["polarity"] == pytest.approx(-0.2, abs=FLOAT32)
    assert by_post["polarity"] == pytest.approx(-0.3, abs=FLOAT32)


@pytest.mark.parametrize(
    ("first_day", "weighting", "expected"),
    [
        (None, Weighting.AUTHOR, [0.4, 0.1]),
        (None, Weighting.POST, [1.4 / 3, 0.1]),
        # From 9/12 the first week holds a2 and b1, one post each, so both weightings agree.
        ("2026-12-09", Weighting.AUTHOR, [0.3, 0.1]),
        ("2026-12-09", Weighting.POST, [0.3, 0.1]),
    ],
)
def test_the_adr_s_weekly_example_by_author_and_by_post(
    db_session: Session,
    run_scored: RunScored,
    first_day: str | None,
    weighting: Weighting,
    expected: list[float],
) -> None:
    job = run_scored(
        test_scores_over_time.EXAMPLE_AUTHORS,
        test_scores_over_time.EXAMPLE_POSTS,
        test_scores_over_time.EXAMPLE_TIMES,
    )

    rows = by_period(db_session, job, period("week", first_day), weighting)

    assert list(rows) == [(date(2026, 12, 7), "P"), (date(2026, 12, 14), "P")]
    joy = [row.scores["emotion_joy"] for row in rows.values()]
    assert joy == pytest.approx(expected, abs=FLOAT32)


@pytest.mark.parametrize("weighting", list(Weighting))
def test_every_population_matches_a_direct_mean_over_its_posts(
    db_session: Session, random_run: Job, weighting: Weighting
) -> None:
    expected = direct_means(random_run, None, weighting)

    rows = overall(db_session, random_run, weighting)

    assert list(rows) == ["east", "west", None]
    for population, row in rows.items():
        assert row.scores == pytest.approx(expected[population], abs=DIRECT)


@pytest.mark.parametrize("weighting", list(Weighting))
@pytest.mark.parametrize("resolution", list(Resolution))
def test_every_population_and_period_matches_a_direct_mean_over_its_posts(
    db_session: Session, random_run: Job, resolution: Resolution, weighting: Weighting
) -> None:
    expected = direct_means(random_run, resolution, weighting)

    rows = by_period(db_session, random_run, period(resolution), weighting)

    assert set(rows) == set(expected)
    for key, row in rows.items():
        assert row.scores == pytest.approx(expected[key], abs=DIRECT)


def test_the_weightings_differ_where_authors_post_unevenly(
    db_session: Session, random_run: Job
) -> None:
    by_author = overall(db_session, random_run, Weighting.AUTHOR)["east"].scores
    by_post = overall(db_session, random_run, Weighting.POST)["east"].scores

    assert max(abs(by_author[name] - by_post[name]) for name in SCORE_COLUMNS) > 0.01


def snapshot_items(response: Any) -> list[dict[str, Any]]:
    return [row.model_dump(mode="json") for row in response.items]


def test_author_weighting_gives_version_2_s_numbers_bit_for_bit(
    db_session: Session, dated_camp_run: Job
) -> None:
    job = dated_camp_run
    listed = service.read_population_scores(db_session, job.project_id, job.id, Weighting.AUTHOR)

    assert snapshot_items(listed) == V2_SNAPSHOT["populations"]
    for resolution in Resolution:
        response = service.read_population_scores_over_time(
            db_session, job.project_id, job.id, period(resolution), Weighting.AUTHOR
        )
        assert snapshot_items(response) == V2_SNAPSHOT["over_time"][resolution]


def test_the_counts_are_the_same_under_both_weightings(
    db_session: Session, random_run: Job
) -> None:
    def counts(weighting: Weighting) -> tuple[Any, ...]:
        listed = service.read_population_scores(
            db_session, random_run.project_id, random_run.id, weighting
        )
        populations = [(row.population, row.author_count) for row in listed.items]
        periods = [
            (key, row.post_count, row.author_count)
            for resolution in Resolution
            for key, row in by_period(db_session, random_run, period(resolution), weighting).items()
        ]
        return listed.post_count, populations, periods

    assert counts(Weighting.AUTHOR) == counts(Weighting.POST)


def test_responses_state_their_weighting(db_session: Session, random_run: Job) -> None:
    job = random_run
    for weighting in Weighting:
        listed = service.read_population_scores(db_session, job.project_id, job.id, weighting)
        response = service.read_population_scores_over_time(
            db_session, job.project_id, job.id, period("month"), weighting
        )

        assert (listed.weighting, response.weighting) == (weighting, weighting)
        assert (listed.aggregation_version, response.aggregation_version) == ("3", "3")


def api_rows(
    session: Session, job: Job, weighting: Weighting, params: PeriodParams | None
) -> list[tuple[Any, ...]]:
    if params is None:
        return [
            (row.population, row.author_count, *row.scores.values())
            for row in service.read_population_scores(
                session, job.project_id, job.id, weighting
            ).items
        ]
    return [
        (
            row.period_start.isoformat(),
            row.population,
            row.post_count,
            row.author_count,
            *row.scores.values(),
        )
        for row in by_period(session, job, params, weighting).values()
    ]


def export(
    session: Session,
    job: Job,
    weighting: Weighting,
    params: PeriodParams | None,
    export_format: ExportFormat,
) -> tuple[str, bytes]:
    if params is None:
        filename, content = service.export_population_scores(
            session, job.project_id, job.id, export_format, weighting
        )
    else:
        filename, content = service.export_population_scores_over_time(
            session, job.project_id, job.id, params, export_format, weighting
        )
    return filename, b"".join(content)


TABLES = [pytest.param(None, id="overall"), pytest.param(period("week"), id="week")]


@pytest.mark.parametrize("params", TABLES)
@pytest.mark.parametrize("weighting", list(Weighting))
def test_csv_and_excel_have_the_api_s_values_for_each_weighting(
    db_session: Session, random_run: Job, weighting: Weighting, params: PeriodParams | None
) -> None:
    expected = api_rows(db_session, random_run, weighting, params)

    _, content = export(db_session, random_run, weighting, params, ExportFormat.CSV)
    _, *body = csv_rows(content)
    if params is None:
        typed = [(row[0] or None, int(row[1]), *map(float, row[2:])) for row in body]
    else:
        typed = [
            (row[0], row[1] or None, int(row[2]), int(row[3]), *map(float, row[4:])) for row in body
        ]
    # The file and the API are separate queries, and DuckDB sums in parallel in no fixed
    # order, so a mean can differ in its last bit.
    assert typed == [pytest.approx(row, rel=1e-15) for row in expected]

    _, content = export(db_session, random_run, weighting, params, ExportFormat.XLSX)
    _, *sheet = xlsx_rows(content)
    assert sheet == [pytest.approx(row, rel=1e-15) for row in expected]


@pytest.mark.parametrize("params", TABLES)
@pytest.mark.parametrize("weighting", list(Weighting))
def test_file_names_and_the_about_sheet_state_the_weighting(
    db_session: Session, random_run: Job, weighting: Weighting, params: PeriodParams | None
) -> None:
    filename, content = export(db_session, random_run, weighting, params, ExportFormat.XLSX)

    table = "populations" if params is None else "populations-by-week"
    assert filename == f"job-{random_run.id}-emotions-{table}-{weighting}-weighted.xlsx"
    about = dict(xlsx_rows(content, "About"))
    assert about["Aggregation version"] == "3"
    assert (
        about["Weighting"]
        == {
            Weighting.AUTHOR: "Each author counts once",
            Weighting.POST: "Each post counts once",
        }[weighting]
    )
    assert about["Aggregation rules"] == AGGREGATION_RULES[weighting]


def test_the_run_s_first_and_last_post_day_are_utc_dates(
    db_session: Session, dated_camp_run: Job
) -> None:
    job = dated_camp_run

    days = service.read_post_days(db_session, job.project_id, job.id)

    # p6 at 23:59:59 UTC on 29/11, and p5 at noon UTC on 2/12.
    assert (days.first_post_day, days.last_post_day) == (date(2026, 11, 29), date(2026, 12, 2))


def test_the_post_days_turn_at_utc_midnight(db_session: Session, run_scored: RunScored) -> None:
    times = {
        **CAMP_TIMES,
        # 31/12/2025 at 23:00 in UTC, though 1/1/2026 in Israel.
        "p1": "2026-01-01T01:00:00+02:00",
        # 1/1/2027 at 00:30 in UTC, though 31/12/2026 an hour west of it.
        "p5": "2026-12-31T23:30:00-01:00",
    }
    job = run_scored(CAMP_AUTHORS, CAMP_POSTS, times)

    days = service.read_post_days(db_session, job.project_id, job.id)

    assert (days.first_post_day, days.last_post_day) == (date(2025, 12, 31), date(2027, 1, 1))


def test_the_post_days_are_of_the_run_s_posts_only(
    db_session: Session, run_scored: RunScored
) -> None:
    # beta's posts p2 to p5; alpha's p1 and the others on 29/11 and 2/12 are not scored.
    times = {**CAMP_TIMES, "p8": "2027-03-01T10:00:00Z"}
    job = run_scored(
        CAMP_AUTHORS, CAMP_POSTS, times, populations=[PopulationChoice(population="beta")]
    )

    days = service.read_post_days(db_session, job.project_id, job.id)

    assert (days.first_post_day, days.last_post_day) == (date(2026, 11, 30), date(2026, 12, 2))


def test_a_run_without_scored_posts_has_no_post_days(
    db_session: Session, dated_camp_run: Job
) -> None:
    test_scores.remove_parts(dated_camp_run)

    days = service.read_post_days(db_session, dated_camp_run.project_id, dated_camp_run.id)

    assert (days.first_post_day, days.last_post_day) == (None, None)


def run_url(project_id: int, job_id: int, path: str) -> str:
    return f"/api/projects/{project_id}/emotions/runs/{job_id}/{path}"


WEIGHTED_PATHS = [
    "populations",
    "populations/download?format=csv",
    "populations/over-time?resolution=week",
    "populations/over-time/download?resolution=week&format=csv",
]


@pytest.mark.parametrize("path", WEIGHTED_PATHS)
def test_without_a_weighting_every_response_is_by_author(
    client: TestClient, project: Project, dated_camp_run: Job, path: str
) -> None:
    log_in(client, OWNER_EMAIL)
    join = "&" if "?" in path else "?"

    plain = client.get(run_url(project.id, dated_camp_run.id, path))
    by_author = client.get(run_url(project.id, dated_camp_run.id, f"{path}{join}weighting=author"))
    by_post = client.get(run_url(project.id, dated_camp_run.id, f"{path}{join}weighting=post"))

    assert plain.status_code == by_author.status_code == by_post.status_code == 200
    assert plain.content == by_author.content
    assert plain.content != by_post.content
    assert plain.headers.get("content-disposition") == by_author.headers.get("content-disposition")


def test_the_populations_response_has_the_weighting_but_not_the_post_days(
    client: TestClient, project: Project, dated_camp_run: Job
) -> None:
    log_in(client, OWNER_EMAIL)

    body = client.get(run_url(project.id, dated_camp_run.id, "populations?weighting=post")).json()

    assert body["weighting"] == "post"
    # Read once per run from post-days, not again on every weighting switch.
    assert "first_post_day" not in body
    # beta: a1's three posts at 0.9 and a2's one at 0.1.
    assert body["items"][1]["scores"]["emotion_joy"] == pytest.approx(0.7, abs=1e-6)


def test_post_days_gives_the_run_s_first_and_last_post_day(
    client: TestClient, project: Project, dated_camp_run: Job
) -> None:
    log_in(client, OWNER_EMAIL)

    response = client.get(run_url(project.id, dated_camp_run.id, "post-days"))

    assert response.status_code == 200
    assert response.json() == {"first_post_day": "2026-11-29", "last_post_day": "2026-12-02"}


def test_the_populations_read_does_not_read_the_post_days(
    db_session: Session, dated_camp_run: Job, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_args: object) -> None:
        raise AssertionError("populations read the post days")

    monkeypatch.setattr(EmotionScoresDAO, "read_post_days", refuse)

    for weighting in Weighting:
        service.read_population_scores(
            db_session, dated_camp_run.project_id, dated_camp_run.id, weighting
        )


@pytest.mark.parametrize("path", WEIGHTED_PATHS)
@pytest.mark.parametrize("value", ["posts", "AUTHOR", ""])
def test_an_invalid_weighting_is_rejected(
    client: TestClient, project: Project, path: str, value: str
) -> None:
    log_in(client, OWNER_EMAIL)
    join = "&" if "?" in path else "?"

    response = client.get(run_url(project.id, MISSING_JOB_ID, f"{path}{join}weighting={value}"))

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


def test_the_authors_ignore_the_weighting(
    client: TestClient, project: Project, camp_run: Job
) -> None:
    log_in(client, OWNER_EMAIL)
    url = run_url(project.id, camp_run.id, "authors")

    assert client.get(f"{url}?weighting=post").json() == client.get(url).json()
