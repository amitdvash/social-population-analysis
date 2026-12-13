import os
from io import BytesIO
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from src.datasets import service
from src.datasets.dao import DatasetDAO
from src.datasets.exceptions import (
    DatasetNameTakenError,
    DatasetNotFoundError,
    FileTooLargeError,
    NoPostsKeptError,
    TooManyPopulationsError,
    UnreadableCsvError,
)
from src.datasets.types import ColumnMapping, IngestionReport
from src.projects import service as projects_service
from src.projects.types import ProjectAccess
from tests.datasets.helpers import AUTHORS_CSV, MAPPING_JSON, POSTS_CSV, dataset_count, saved_files

MAPPING = ColumnMapping.model_validate_json(MAPPING_JSON)


def upload(
    session: Session,
    access: ProjectAccess,
    authors: bytes = AUTHORS_CSV,
    posts: bytes = POSTS_CSV,
    name: str = "Pilot tweets",
) -> None:
    service.upload_dataset(session, access, name, BytesIO(authors), BytesIO(posts), MAPPING)


def test_a_file_that_is_not_csv_is_refused_without_revealing_server_paths(
    db_session: Session, access: ProjectAccess, data_dir: Path
) -> None:
    with pytest.raises(UnreadableCsvError) as raised:
        upload(db_session, access, posts=os.urandom(4000))

    assert str(data_dir) not in raised.value.message
    assert dataset_count(db_session) == 0
    assert saved_files(data_dir) == []


def test_an_upload_with_no_valid_post_is_refused_with_the_report(
    db_session: Session, access: ProjectAccess, data_dir: Path
) -> None:
    header_only = POSTS_CSV.splitlines(keepends=True)[0]

    with pytest.raises(NoPostsKeptError) as raised:
        upload(db_session, access, posts=header_only)

    assert raised.value.details == {
        "authors_read": 3,
        "authors_kept": 3,
        "posts_read": 0,
        "posts_kept": 0,
        "rejected_authors": {},
        "rejected_posts": {},
        "population_counts": None,
        "authors_without_population": None,
    }
    assert saved_files(data_dir) == []


def test_a_file_over_the_size_limit_is_refused(
    db_session: Session, access: ProjectAccess, data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "MAX_UPLOAD_FILE_BYTES", len(AUTHORS_CSV))

    with pytest.raises(FileTooLargeError) as raised:
        upload(db_session, access)

    assert raised.value.message == "The posts file is larger than 5 GB."
    assert dataset_count(db_session) == 0
    assert saved_files(data_dir) == []


def test_a_failure_partway_through_ingestion_leaves_no_files_and_no_row(
    db_session: Session, access: ProjectAccess, data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail_after_partial_output(
        authors_csv: Path, posts_csv: Path, mapping: ColumnMapping, output_dir: Path
    ) -> IngestionReport:
        (output_dir / "posts.parquet.tmp").write_bytes(b"partial")
        raise OSError("No space left on device")

    monkeypatch.setattr(service, "build_dataset", fail_after_partial_output)

    with pytest.raises(OSError, match="No space left"):
        upload(db_session, access)

    assert dataset_count(db_session) == 0
    assert saved_files(data_dir) == []


def test_a_name_taken_by_a_concurrent_upload_is_409_and_its_files_are_removed(
    db_session: Session, access: ProjectAccess, data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    upload(db_session, access)
    files_after_first = saved_files(data_dir)
    # As if the other upload committed between this one's name check and its insert.
    monkeypatch.setattr(DatasetDAO, "name_taken", lambda self, project_id, name: False)

    with pytest.raises(DatasetNameTakenError):
        upload(db_session, access)

    assert dataset_count(db_session) == 1
    assert saved_files(data_dir) == files_after_first


def test_a_population_column_with_more_than_four_values_is_refused_and_saves_nothing(
    db_session: Session, access: ProjectAccess, data_dir: Path
) -> None:
    authors = b"author_id,username,country,mbti\n" + b"".join(
        f"a{i},user{i},C{i},INTJ\n".encode() for i in range(1, 6)
    )
    mapping = MAPPING.model_copy(deep=True)
    mapping.authors.population = "country"

    with pytest.raises(TooManyPopulationsError):
        service.upload_dataset(
            db_session, access, "Pilot tweets", BytesIO(authors), BytesIO(POSTS_CSV), mapping
        )

    assert dataset_count(db_session) == 0
    assert saved_files(data_dir) == []


def test_resolve_dataset_returns_the_folder_the_upload_wrote(
    db_session: Session, access: ProjectAccess, data_dir: Path
) -> None:
    dataset, _ = service.upload_dataset(
        db_session, access, "Pilot tweets", BytesIO(AUTHORS_CSV), BytesIO(POSTS_CSV), MAPPING
    )

    folder = service.resolve_dataset(db_session, access.project_id, dataset.id)

    assert folder == data_dir / dataset.storage_dir
    assert (folder / "posts.parquet").is_file()


def test_resolve_dataset_refuses_a_dataset_that_does_not_exist(
    db_session: Session, access: ProjectAccess, data_dir: Path
) -> None:
    with pytest.raises(DatasetNotFoundError) as raised:
        service.resolve_dataset(db_session, access.project_id, 999_999)

    assert raised.value.code == "dataset_not_found"


def test_resolve_dataset_treats_a_dataset_of_another_project_as_missing(
    db_session: Session, access: ProjectAccess, data_dir: Path
) -> None:
    dataset, _ = service.upload_dataset(
        db_session, access, "Pilot tweets", BytesIO(AUTHORS_CSV), BytesIO(POSTS_CSV), MAPPING
    )
    other = projects_service.create_project(db_session, access.user, "Other")

    with pytest.raises(DatasetNotFoundError):
        service.resolve_dataset(db_session, other.id, dataset.id)
