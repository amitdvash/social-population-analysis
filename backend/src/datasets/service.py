import os
import shutil
from pathlib import Path
from typing import BinaryIO
from uuid import uuid4

import duckdb
from psycopg.errors import UniqueViolation
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.accounts.models import User
from src.config import settings
from src.datasets.constants import MAX_UPLOAD_FILE_BYTES
from src.datasets.dao import DatasetDAO
from src.datasets.exceptions import (
    DatasetNameTakenError,
    DatasetNotFoundError,
    FileTooLargeError,
    NoPostsKeptError,
    UnreadableCsvError,
)
from src.datasets.ingestion import build_dataset
from src.datasets.models import Dataset
from src.datasets.types import ColumnMapping, IngestionReport
from src.projects.types import ProjectAccess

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


def resolve_dataset(session: Session, project_id: int, dataset_id: int) -> Path:
    """Return the folder of the project's dataset, the input of an analysis run.

    Raises:
        DatasetNotFoundError: no such dataset, or it belongs to another project.
    """
    dataset = DatasetDAO(session).get(dataset_id)
    if dataset is None or dataset.project_id != project_id:
        raise DatasetNotFoundError()
    return settings.data_dir / dataset.storage_dir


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
