import os
import shutil
from collections.abc import Iterator, Sequence
from datetime import date
from pathlib import Path
from typing import BinaryIO, Literal
from uuid import uuid4

import duckdb
from psycopg.errors import UniqueViolation
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.accounts.models import User
from src.config import settings
from src.datasets.constants import (
    MAX_MONTHS_ON_CHART,
    MAX_UPLOAD_FILE_BYTES,
    POSTS_PER_AUTHOR_BUCKETS,
)
from src.datasets.dao import DatasetDAO
from src.datasets.exceptions import (
    DatasetNameTakenError,
    DatasetNotFoundError,
    FileTooLargeError,
    FilterColumnNotMappedError,
    NoPostsKeptError,
    UnreadableCsvError,
)
from src.datasets.ingestion import build_dataset
from src.datasets.models import Dataset
from src.datasets.parquet_dao import ParquetDAO
from src.datasets.schemas import (
    DatasetStatsOut,
    LanguagePosts,
    PeriodPosts,
    PopulationPosts,
    PostCountBucket,
    PostScopeOut,
)
from src.datasets.types import ColumnMapping, IngestionReport
from src.projects.types import ProjectAccess
from src.shared.post_selection import PostFilterBase, PostSelection
from src.shared.types import SelectionCount

DATASETS_DIR_NAME = "datasets"
STAGING_DIR_NAME = ".staging"
COPY_CHUNK_BYTES = 1024 * 1024


def upload_dataset(
    session: Session,
    access: ProjectAccess,
    name: str,
    authors_file: BinaryIO,
    posts_file: BinaryIO,
    mapping: ColumnMapping,
) -> tuple[Dataset, User]:
    """Convert the uploaded CSVs to Parquet, register the dataset and commit.

    Builds in ``.staging/<uuid>/`` and moves the folder to ``datasets/<uuid>/`` in one
    rename, so a dataset folder is either complete or absent. On any failure both
    folders are deleted and nothing is committed.

    Returns:
        The new dataset and the user who uploaded it.

    Raises:
        DatasetNameTakenError: the project already has a dataset with this name.
        FileTooLargeError: a file is over ``MAX_UPLOAD_FILE_BYTES``.
        UnknownColumnError: a mapped column is not in its file.
        UnreadableCsvError: a file could not be parsed as CSV.
        TooManyPopulationsError: the population column has more than ``MAX_POPULATIONS`` values.
        NoPostsKeptError: validation rejected every post.
    """
    # Checked before ingesting, so a taken name fails without converting the files. The
    # unique constraint still decides when two uploads race (see register_dataset).
    if DatasetDAO(session).name_taken(access.project_id, name):
        raise DatasetNameTakenError()
    # Ends the read-only transaction the access check and the name check opened, so the
    # connection goes back to the pool during ingestion instead of idling in a transaction,
    # and created_at (now(), the transaction's start) is the registration time.
    session.commit()
    datasets_dir = settings.data_dir / DATASETS_DIR_NAME
    folder = uuid4().hex
    staging_dir = datasets_dir / STAGING_DIR_NAME / folder
    final_dir = datasets_dir / folder
    registered = False
    try:
        report = build_in_staging(staging_dir, authors_file, posts_file, mapping)
        os.replace(staging_dir, final_dir)
        dataset = register_dataset(session, access, name, final_dir, mapping, report)
        registered = True
    finally:
        if not registered:
            # build_dataset leaves *.tmp and *.building files behind when it fails, and
            # the requirements promise that a failed upload leaves nothing on disk.
            shutil.rmtree(staging_dir, ignore_errors=True)
            shutil.rmtree(final_dir, ignore_errors=True)
    return dataset, access.user


def list_datasets(
    session: Session, project_id: int, page: int, page_size: int
) -> tuple[list[tuple[Dataset, User]], int]:
    """Return one page of the project's datasets, newest first, with their uploaders."""
    return DatasetDAO(session).list_page_with_uploaders(project_id, page, page_size)


def get_dataset(session: Session, project_id: int, dataset_id: int) -> Dataset:
    """Return the project's dataset.

    Raises:
        DatasetNotFoundError: no such dataset, or it belongs to another project.
    """
    dataset = DatasetDAO(session).get(dataset_id)
    if dataset is None or dataset.project_id != project_id:
        raise DatasetNotFoundError()
    return dataset


def resolve_dataset(session: Session, project_id: int, dataset_id: int) -> Path:
    """Return the folder of the project's dataset, the input of an analysis run.

    Raises:
        DatasetNotFoundError: no such dataset, or it belongs to another project.
    """
    return settings.data_dir / get_dataset(session, project_id, dataset_id).storage_dir


def count_selection(
    session: Session,
    project_id: int,
    dataset_id: int,
    post_filters: Sequence[PostFilterBase],
    populations: Sequence[str | None] | None,
) -> SelectionCount:
    """Return the authors and posts a run without a sample would read, in all and per population.

    Args:
        populations: The chosen ones, in this order; None counts every author's.

    Raises:
        DatasetNotFoundError: no such dataset, or it belongs to another project.
        FilterColumnNotMappedError: a filter reads a column the dataset did not map.
    """
    dataset = get_dataset(session, project_id, dataset_id)
    for post_filter in post_filters:
        column = post_filter.mapped_column
        if column is not None and not _maps_post_column(dataset, column):
            raise FilterColumnNotMappedError(post_filter.kind, column)
    dao = ParquetDAO(settings.data_dir / dataset.storage_dir)
    count = dao.count_selection(PostSelection(post_filters=post_filters))
    return count if populations is None else count.of_populations(populations)


def post_scope(session: Session, project_id: int, dataset_id: int) -> PostScopeOut:
    """Return the first and last post day and the languages a run's post filters choose from.

    Read from posts.parquet, so a dataset uploaded before this endpoint has them too.

    Raises:
        DatasetNotFoundError: no such dataset, or it belongs to another project.
    """
    dataset = get_dataset(session, project_id, dataset_id)
    dao = ParquetDAO(settings.data_dir / dataset.storage_dir)
    first_day, last_day, languages = dao.read_post_scope()
    return PostScopeOut(
        first_post_day=first_day,
        last_post_day=last_day,
        languages=[LanguagePosts(language=language, posts=posts) for language, posts in languages]
        if _maps_post_column(dataset, "lang")
        else None,
    )


def _maps_post_column(dataset: Dataset, column: str) -> bool:
    # An optional column the upload did not map holds only nulls in posts.parquet.
    return dataset.column_mapping["posts"].get(column) is not None


def dataset_stats(session: Session, project_id: int, dataset_id: int) -> DatasetStatsOut:
    """Return the posts over time and the authors by number of posts, for the dataset page.

    Raises:
        DatasetNotFoundError: no such dataset, or it belongs to another project.
    """
    dao = ParquetDAO(resolve_dataset(session, project_id, dataset_id))
    period, posts = posts_over_time(dao.count_posts_by_month_and_population())
    return DatasetStatsOut(
        period=period,
        posts_over_time=posts,
        posts_per_author=bucket_authors(dao.count_authors_by_num_posts()),
    )


def posts_over_time(
    monthly: list[tuple[date, str | None, int]],
) -> tuple[Literal["month", "year"], list[PeriodPosts]]:
    """Group monthly post counts per month, or per year past MAX_MONTHS_ON_CHART months.

    Every period from the first post to the last is returned, so a quiet month shows
    as an empty bar instead of disappearing from the time axis.
    """
    if not monthly:
        return "month", []
    first, last = monthly[0][0], monthly[-1][0]
    months = (last.year - first.year) * 12 + last.month - first.month + 1
    period: Literal["month", "year"] = "year" if months > MAX_MONTHS_ON_CHART else "month"

    def start_of(month: date) -> date:
        return date(month.year, 1, 1) if period == "year" else month

    counts: dict[date, dict[str | None, int]] = {}
    for month, population, posts in monthly:
        by_population = counts.setdefault(start_of(month), {})
        by_population[population] = by_population.get(population, 0) + posts
    return period, [
        PeriodPosts(
            start=start,
            posts_by_population=[
                PopulationPosts(population=population, posts=posts)
                for population, posts in counts.get(start, {}).items()
            ],
        )
        for start in _period_starts(start_of(first), start_of(last), period)
    ]


def _period_starts(first: date, last: date, period: Literal["month", "year"]) -> Iterator[date]:
    start = first
    while start <= last:
        yield start
        if period == "year":
            start = date(start.year + 1, 1, 1)
        else:
            start = date(start.year + start.month // 12, start.month % 12 + 1, 1)


def bucket_authors(by_num_posts: list[tuple[int, int]]) -> list[PostCountBucket]:
    """Count the authors in POSTS_PER_AUTHOR_BUCKETS, plus a 0 bucket when any have no posts."""

    def authors_between(low: int, high: int | None) -> int:
        return sum(
            authors
            for num_posts, authors in by_num_posts
            if num_posts >= low and (high is None or num_posts <= high)
        )

    without_posts = authors_between(0, 0)
    no_posts_bucket = (
        [PostCountBucket(min_posts=0, max_posts=0, authors=without_posts)] if without_posts else []
    )
    return no_posts_bucket + [
        PostCountBucket(min_posts=low, max_posts=high, authors=authors_between(low, high))
        for low, high in POSTS_PER_AUTHOR_BUCKETS
    ]


def build_in_staging(
    staging_dir: Path, authors_file: BinaryIO, posts_file: BinaryIO, mapping: ColumnMapping
) -> IngestionReport:
    """Save both uploads to staging_dir, build the Parquet files there, and drop the CSVs."""
    staging_dir.mkdir(parents=True)
    authors_csv = staging_dir / "authors.csv"
    posts_csv = staging_dir / "posts.csv"
    save_upload(authors_file, authors_csv, "authors file")
    save_upload(posts_file, posts_csv, "posts file")
    try:
        report = build_dataset(authors_csv, posts_csv, mapping, staging_dir)
    except duckdb.InvalidInputException as exc:
        raise UnreadableCsvError() from exc
    if report.posts_kept == 0:
        raise NoPostsKeptError(report)
    # The originals are not kept: re-ingesting needs a new upload (ADR 0004).
    authors_csv.unlink()
    posts_csv.unlink()
    return report


def save_upload(source: BinaryIO, target: Path, file_label: str) -> None:
    """Copy an upload to target in chunks, never whole into memory, enforcing the size limit."""
    written = 0
    with target.open("wb") as out:
        while chunk := source.read(COPY_CHUNK_BYTES):
            written += len(chunk)
            if written > MAX_UPLOAD_FILE_BYTES:
                raise FileTooLargeError(file_label)
            out.write(chunk)


def register_dataset(
    session: Session,
    access: ProjectAccess,
    name: str,
    final_dir: Path,
    mapping: ColumnMapping,
    report: IngestionReport,
) -> Dataset:
    """Insert the registry row and commit."""
    report_json = report.model_dump(mode="json")
    dataset = Dataset(
        project_id=access.project_id,
        uploaded_by=access.user.id,
        name=name,
        storage_dir=final_dir.relative_to(settings.data_dir).as_posix(),
        authors_read=report.authors_read,
        authors_kept=report.authors_kept,
        posts_read=report.posts_read,
        posts_kept=report.posts_kept,
        rejected_authors=report_json["rejected_authors"],
        rejected_posts=report_json["rejected_posts"],
        population_counts=report.population_counts,
        authors_without_population=report.authors_without_population,
        column_mapping=mapping.model_dump(mode="json"),
    )
    try:
        DatasetDAO(session).create(dataset)
    except IntegrityError as exc:
        # Another upload with the same name committed after the check in upload_dataset.
        # (project_id, name) is the table's only unique constraint besides the key.
        session.rollback()
        if isinstance(exc.orig, UniqueViolation):
            raise DatasetNameTakenError() from exc
        raise
    session.commit()
    return dataset
