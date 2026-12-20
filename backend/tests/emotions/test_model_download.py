"""The emotions setup job: download and verify the models, then mark the feature ready (#196)."""

import hashlib
import http.client
import io
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from fakeredis import FakeServer
from sqlalchemy.orm import Session

from src.config import settings
from src.emotions import model_download
from src.emotions.constants import MODELS
from src.emotions.exceptions import ModelDownloadError
from src.emotions.model_download import MODEL_FILES, download_models
from src.features import service as features_service
from src.features.constants import FeatureStatus
from src.features.models import FeatureToggle
from src.jobs import tasks as jobs_tasks
from src.jobs.constants import JobStatus
from src.jobs.exceptions import JobSupersededError
from src.jobs.models import Job

CHECKSUMS_URL_END = "/SHA256SUMS"


def content(url: str) -> bytes:
    return f"content of {url.rsplit('/', 1)[-1]}".encode()


class FakeResponse(io.BytesIO):
    def __init__(self, body: bytes, headers: dict[str, str]) -> None:
        super().__init__(body)
        self.headers = headers


class FakeHuggingFace:
    """Answers model_download's requests with fixed content, and records the downloads."""

    def __init__(self) -> None:
        self.requested: list[str] = []
        self.wrong = ""
        self.missing = ""
        # Raised by the next downloads of model files, one per download, before any byte.
        self.failures: list[Exception] = []

    def checksums(self) -> bytes:
        lines = []
        for name in MODEL_FILES:
            if name == self.missing:
                continue
            digest = hashlib.sha256(content(name)).hexdigest()
            lines.append(f"{'0' * 64 if name == self.wrong else digest}  {name}")
        return ("\n".join(lines) + "\n").encode()

    def open(self, request: urllib.request.Request) -> FakeResponse:
        url = request.full_url
        body = self.checksums() if url.endswith(CHECKSUMS_URL_END) else content(url)
        if request.get_method() == "HEAD":
            return FakeResponse(b"", {"Content-Length": str(len(body))})
        self.requested.append(url)
        if self.failures and not url.endswith(CHECKSUMS_URL_END):
            raise self.failures.pop(0)
        return FakeResponse(body, {})


@pytest.fixture
def hub(monkeypatch: pytest.MonkeyPatch) -> FakeHuggingFace:
    fake = FakeHuggingFace()
    monkeypatch.setattr(model_download, "_open", fake.open)
    monkeypatch.setattr(model_download.time, "sleep", lambda seconds: None)
    return fake


def no_progress(done: int, total: int | None) -> None:
    pass


def model_files(models_dir: Path) -> list[Path]:
    return [
        models_dir / model.repository / model.revision / name
        for model in MODELS
        for name in MODEL_FILES
    ]


def test_it_downloads_every_file_of_the_pinned_revisions(
    tmp_path: Path, hub: FakeHuggingFace
) -> None:
    download_models(tmp_path, no_progress)

    # The pins are those the processor loads, so they cannot drift apart.
    expected = {
        f"https://huggingface.co/{model.repository}/resolve/{model.revision}/{name}"
        for model in MODELS
        for name in (*MODEL_FILES, "SHA256SUMS")
    }
    assert set(hub.requested) == expected
    for path in model_files(tmp_path):
        assert path.read_bytes() == content(path.name)
        assert path.stat().st_mode & 0o777 == 0o644
    assert not list(tmp_path.rglob("*.part"))


def test_progress_is_in_megabytes_of_the_whole_download(
    tmp_path: Path, hub: FakeHuggingFace, monkeypatch: pytest.MonkeyPatch
) -> None:
    # One "megabyte" per byte and no throttling, so the small fake files show every step.
    monkeypatch.setattr(model_download, "BYTES_PER_MB", 1)
    monkeypatch.setattr(model_download, "PROGRESS_INTERVAL_SECONDS", 0)
    progress: list[tuple[int, int | None]] = []

    download_models(tmp_path, lambda done, total: progress.append((done, total)))

    total = sum(len(content(path.name)) for path in model_files(tmp_path))
    measured = [step for step in progress if step[1] is not None]
    assert measured[0] == (0, total)
    assert measured[-1] == (total, total)
    assert [done for done, _ in measured] == sorted(done for done, _ in measured)


def test_progress_is_reported_at_most_every_few_seconds(
    tmp_path: Path, hub: FakeHuggingFace
) -> None:
    progress: list[tuple[int, int | None]] = []

    download_models(tmp_path, lambda done, total: progress.append((done, total)))

    # Only the first and the last report carry a total: the files take well under 5 s.
    assert len([step for step in progress if step[1] is not None]) == 2


def test_a_cancelled_job_stops_during_a_file_and_leaves_no_partial_file(
    tmp_path: Path, hub: FakeHuggingFace, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(model_download, "BYTES_PER_MB", 1)
    monkeypatch.setattr(model_download, "PROGRESS_INTERVAL_SECONDS", 0)
    monkeypatch.setattr(model_download, "CHUNK_BYTES", 4)

    def cancelled(done: int, total: int | None) -> None:
        if total is not None and done > 0:
            raise JobSupersededError("cancelled")

    with pytest.raises(JobSupersededError):
        download_models(tmp_path, cancelled)

    assert not list(tmp_path.rglob("*.part"))
    assert not any(path.exists() for path in model_files(tmp_path))


def test_files_that_already_match_are_kept_without_a_download(
    tmp_path: Path, hub: FakeHuggingFace
) -> None:
    download_models(tmp_path, no_progress)
    hub.requested.clear()

    download_models(tmp_path, no_progress)

    assert hub.requested == []


def test_an_existing_file_that_does_not_match_is_replaced(
    tmp_path: Path, hub: FakeHuggingFace
) -> None:
    download_models(tmp_path, no_progress)
    changed = model_files(tmp_path)[0]
    changed.write_bytes(b"something else")
    hub.requested.clear()

    download_models(tmp_path, no_progress)

    assert changed.read_bytes() == content(changed.name)
    assert len(hub.requested) == 1


def test_a_file_that_does_not_match_fails_and_leaves_no_partial_file(
    tmp_path: Path, hub: FakeHuggingFace
) -> None:
    hub.wrong = "config.json"

    with pytest.raises(ModelDownloadError, match="does not match its checksum"):
        download_models(tmp_path, no_progress)

    assert not list(tmp_path.rglob("*.part"))
    assert not list(tmp_path.rglob("config.json"))


def test_a_file_missing_from_the_checksums_fails_and_the_checksums_are_fetched_again(
    tmp_path: Path, hub: FakeHuggingFace
) -> None:
    hub.missing = "config.json"

    with pytest.raises(ModelDownloadError, match="not in SHA256SUMS"):
        download_models(tmp_path, no_progress)

    assert not list(tmp_path.rglob("SHA256SUMS"))


@pytest.mark.parametrize(
    "failure",
    [
        pytest.param(http.client.IncompleteRead(b"partial"), id="connection dropped mid-body"),
        pytest.param(urllib.error.URLError("Connection reset by peer"), id="network error"),
    ],
)
def test_a_failed_download_is_retried(
    tmp_path: Path, hub: FakeHuggingFace, failure: Exception
) -> None:
    hub.failures = [failure] * len(model_download.RETRY_DELAYS_SECONDS)

    download_models(tmp_path, no_progress)

    assert all(path.read_bytes() == content(path.name) for path in model_files(tmp_path))


def test_a_download_that_keeps_failing_fails_with_the_reason(
    tmp_path: Path, hub: FakeHuggingFace
) -> None:
    hub.failures = [http.client.IncompleteRead(b"partial")] * (
        len(model_download.RETRY_DELAYS_SECONDS) + 1
    )

    with pytest.raises(ModelDownloadError, match="IncompleteRead"):
        download_models(tmp_path, no_progress)

    assert not list(tmp_path.rglob("*.part"))


def test_a_models_folder_that_cannot_be_written_fails_with_the_os_reason(
    tmp_path: Path, hub: FakeHuggingFace
) -> None:
    # A file where the folder should be: the tests run as root, so a read-only folder
    # would still be writable here, while this fails for any user.
    blocked = tmp_path / "models"
    blocked.write_text("not a folder")

    with pytest.raises(ModelDownloadError, match="Not a directory"):
        download_models(blocked, no_progress)


def test_a_file_that_cannot_be_read_fails_with_the_os_reason(
    tmp_path: Path, hub: FakeHuggingFace, monkeypatch: pytest.MonkeyPatch
) -> None:
    download_models(tmp_path, no_progress)

    def denied(path: Path) -> str:
        raise PermissionError(13, "Permission denied", str(path))

    monkeypatch.setattr(model_download, "_sha256", denied)

    with pytest.raises(ModelDownloadError, match="Permission denied"):
        download_models(tmp_path, no_progress)


def test_turning_emotions_on_runs_the_setup_job_and_makes_the_feature_ready(
    db_session: Session,
    redis_server: FakeServer,
    job_sessions: None,
    hub: FakeHuggingFace,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "models_dir", tmp_path)
    db_session.delete(db_session.get_one(FeatureToggle, "emotions"))
    db_session.flush()

    state = features_service.set_enabled(db_session, "emotions", True, actor="user 7")
    assert state.setup_job is not None
    jobs_tasks.run_job(state.setup_job.id, 1)

    # The job wrote in sessions of its own.
    db_session.expire_all()
    job = db_session.get_one(Job, state.setup_job.id)
    # The fake files are far below a megabyte.
    assert (job.status, job.progress_done, job.progress_total) == (JobStatus.SUCCEEDED, 0, 0)
    [emotions] = [
        s for s in features_service.list_states(db_session) if s.feature.key == "emotions"
    ]
    assert emotions.status is FeatureStatus.READY
