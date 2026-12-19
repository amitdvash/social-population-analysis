"""The emotions setup job: download and verify the models, then mark the feature ready (#196)."""

import hashlib
import io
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
from src.jobs.models import Job

CHECKSUMS_URL_END = "/SHA256SUMS"


def content(url: str) -> bytes:
    return f"content of {url.rsplit('/', 1)[-1]}".encode()


class FakeHuggingFace:
    """Answers model_download's requests with fixed content, and records them."""

    def __init__(self, wrong: str = "", missing: str = "") -> None:
        self.requested: list[str] = []
        self.wrong = wrong
        self.missing = missing

    def checksums(self) -> bytes:
        lines = []
        for name in MODEL_FILES:
            if name == self.missing:
                continue
            digest = hashlib.sha256(content(name)).hexdigest()
            lines.append(f"{'0' * 64 if name == self.wrong else digest}  {name}")
        return ("\n".join(lines) + "\n").encode()

    def open(self, url: str) -> io.BytesIO:
        self.requested.append(url)
        return io.BytesIO(self.checksums() if url.endswith(CHECKSUMS_URL_END) else content(url))


@pytest.fixture
def hub(monkeypatch: pytest.MonkeyPatch) -> FakeHuggingFace:
    fake = FakeHuggingFace()
    monkeypatch.setattr(model_download, "_open", fake.open)
    return fake


def no_progress(done: int, total: int | None) -> None:
    pass


def test_it_downloads_every_file_of_the_pinned_revisions_and_reports_progress(
    tmp_path: Path, hub: FakeHuggingFace
) -> None:
    progress: list[tuple[int, int | None]] = []

    download_models(tmp_path, lambda done, total: progress.append((done, total)))

    # The pins are those the processor loads, so they cannot drift apart.
    expected = {
        f"https://huggingface.co/{model.repository}/resolve/{model.revision}/{name}"
        for model in MODELS
        for name in (*MODEL_FILES, "SHA256SUMS")
    }
    assert set(hub.requested) == expected
    for model in MODELS:
        folder = tmp_path / model.repository / model.revision
        assert (folder / "onnx" / "model.onnx").read_bytes() == content("model.onnx")
    files = len(MODELS) * len(MODEL_FILES)
    assert progress == [(done, files) for done in range(files + 1)]


def test_files_that_already_match_are_kept_without_a_download(
    tmp_path: Path, hub: FakeHuggingFace
) -> None:
    download_models(tmp_path, no_progress)
    hub.requested.clear()

    download_models(tmp_path, no_progress)

    assert hub.requested == []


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


def test_a_network_error_fails_with_the_url(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unreachable(url: str) -> io.BytesIO:
        raise OSError("Network is unreachable")

    monkeypatch.setattr(model_download, "_open", unreachable)

    with pytest.raises(ModelDownloadError, match="Network is unreachable"):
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
    assert (job.status, job.progress_done) == (JobStatus.SUCCEEDED, 6)
    [emotions] = [
        s for s in features_service.list_states(db_session) if s.feature.key == "emotions"
    ]
    assert emotions.status is FeatureStatus.READY
