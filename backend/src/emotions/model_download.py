"""Downloads the emotion models into the models folder and checks them, for the setup job.

Each file is checked against the SHA256SUMS published in its model repository at the
pinned revision. Files that already match are kept without a download, so the job can also
verify files copied in from another machine.
"""

import hashlib
import http.client
import logging
import os
import tempfile
import time
import urllib.request
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

from src.emotions.constants import MODELS, ONNX_FILE, ModelSpec
from src.emotions.exceptions import ModelDownloadError

logger = logging.getLogger(__name__)

HUGGING_FACE_URL = "https://huggingface.co"
CHECKSUMS_FILE = "SHA256SUMS"
MODEL_FILES = ("config.json", "tokenizer.json", ONNX_FILE)
CHUNK_BYTES = 1024 * 1024
# The old script's curl --retry 3: a dropped connection during a 1.1 GB file costs a retry,
# not the whole setup.
RETRY_DELAYS_SECONDS = (2, 4, 8)
# Each report writes the job's row and is where a cancelled job stops.
PROGRESS_INTERVAL_SECONDS = 5
BYTES_PER_MB = 1_000_000
# Errors of the connection or of the file system, shown to the admin with their reason.
TRANSFER_ERRORS = (OSError, http.client.HTTPException)
TEMPORARY_PATTERN = ".*.part"

ReportProgress = Callable[[int, int | None], None]


@dataclass(frozen=True)
class _Download:
    url: str
    target: Path
    expected: str


class _Progress:
    """Reports the megabytes downloaded out of the total, at most every few seconds."""

    def __init__(self, report_progress: ReportProgress, total_bytes: int | None) -> None:
        self._report = report_progress
        self._total = total_bytes
        self._done = 0
        self._last_report = time.monotonic()

    def add(self, size: int) -> None:
        self._done += size
        if time.monotonic() - self._last_report >= PROGRESS_INTERVAL_SECONDS:
            self.report()

    def report(self) -> None:
        self._last_report = time.monotonic()
        total = None if self._total is None else self._total // BYTES_PER_MB
        self._report(self._done // BYTES_PER_MB, total)


def download_models(
    models_dir: Path, report_progress: ReportProgress, leftover_after: timedelta
) -> None:
    """Fill models_dir with every pinned model file that is missing or does not match.

    Progress is in megabytes downloaded, with no total if the sizes cannot be learnt.

    Args:
        leftover_after: Age after which a temporary download file belongs to no running
            setup (a killed worker leaves it behind), so it is deleted.

    Raises:
        ModelDownloadError: a download failed after its retries, a file does not match its
            checksum, the checksums do not list it, or the models folder cannot be written.
            No partial file is left behind.
    """
    pending: list[_Download] = []
    for model in MODELS:
        folder = models_dir / model.repository / model.revision
        _delete_leftovers(folder, leftover_after)
        for name in MODEL_FILES:
            expected = _expected_checksum(model, folder, name)
            target = folder / name
            if _matches(target, expected):
                logger.info("Kept %s", target)
            else:
                pending.append(_Download(_url(model, name), target, expected))
            # Between files: lets a cancelled job stop while it checks existing files.
            report_progress(0, None)
    sizes = [_content_length(download.url) for download in pending]
    progress = _Progress(report_progress, None if None in sizes else sum(s or 0 for s in sizes))
    progress.report()
    for download in pending:
        _download_with_retries(download, progress)
        logger.info("Downloaded %s", download.target)
    progress.report()


@contextmanager
def _file_errors(action: str) -> Iterator[None]:
    """Turn a file system error into one the admin can act on, e.g. permission denied."""
    try:
        yield
    except OSError as error:
        raise ModelDownloadError(f"Could not {action}: {error}") from error


def _url(model: ModelSpec, name: str) -> str:
    return f"{HUGGING_FACE_URL}/{model.repository}/resolve/{model.revision}/{name}"


def _open(request: urllib.request.Request) -> http.client.HTTPResponse:
    response: http.client.HTTPResponse = urllib.request.urlopen(request, timeout=60)
    return response


def _delete_leftovers(folder: Path, older_than: timedelta) -> None:
    with _file_errors(f"clean up {folder}"):
        if not folder.is_dir():
            return
        cutoff = time.time() - older_than.total_seconds()
        for leftover in folder.rglob(TEMPORARY_PATTERN):
            if leftover.stat().st_mtime < cutoff:
                leftover.unlink(missing_ok=True)
                logger.info("Deleted the leftover download %s", leftover)


def _content_length(url: str) -> int | None:
    """The file's size, only for the progress total: a failure here never fails the setup."""
    try:
        with _open(urllib.request.Request(url, method="HEAD")) as response:
            return int(response.headers["Content-Length"])
    except (*TRANSFER_ERRORS, KeyError, ValueError) as error:
        logger.warning("No size for %s, so progress has no total: %r", url, error)
        return None


def _matches(path: Path, expected: str) -> bool:
    with _file_errors(f"check {path}"):
        return path.is_file() and _sha256(path) == expected


def _expected_checksum(model: ModelSpec, folder: Path, name: str) -> str:
    sums_path = folder / CHECKSUMS_FILE
    with _file_errors(f"read {sums_path}"):
        if not sums_path.is_file():
            _download_with_retries(
                _Download(_url(model, CHECKSUMS_FILE), sums_path, expected=""), progress=None
            )
        lines = sums_path.read_text(encoding="utf-8").splitlines()
    for line in lines:
        digest, _, path = line.partition(" ")
        # sha256sum writes "<digest>  <path>", or "<digest> *<path>" in binary mode.
        if path.strip().removeprefix("*") == name:
            return digest
    # A checksums file from a broken download would otherwise fail every later run.
    with _file_errors(f"delete {sums_path}"):
        sums_path.unlink()
    raise ModelDownloadError(f"{model.repository}: {name} is not in {CHECKSUMS_FILE}.")


class _TransferFailed(Exception):
    """The connection failed during a download; worth another try."""


def _download_with_retries(download: _Download, progress: _Progress | None) -> None:
    for delay in (*RETRY_DELAYS_SECONDS, None):
        try:
            _download_once(download, progress)
            return
        except _TransferFailed as failure:
            if delay is None:
                raise ModelDownloadError(
                    f"Could not download {download.url}: {failure.__cause__}"
                ) from failure.__cause__
            logger.warning("Download of %s failed, retrying in %s s", download.url, delay)
            time.sleep(delay)


def _download_once(download: _Download, progress: _Progress | None) -> None:
    """Download to a temporary file of its own beside the target, then rename once it checks out.

    An empty ``expected`` is a file with no checksum to compare (SHA256SUMS itself).
    """
    with _file_errors(f"write to {download.target.parent}"):
        download.target.parent.mkdir(parents=True, exist_ok=True)
        # Unique, so two setups at once never write into each other's partial file.
        handle, temporary_name = tempfile.mkstemp(
            # Matches TEMPORARY_PATTERN.
            dir=download.target.parent,
            prefix=f".{download.target.name}.",
            suffix=".part",
        )
    temporary = Path(temporary_name)
    digest = hashlib.sha256()
    written = 0
    try:
        with os.fdopen(handle, "wb") as file:
            try:
                with _open(urllib.request.Request(download.url)) as response:
                    while chunk := response.read(CHUNK_BYTES):
                        digest.update(chunk)
                        with _file_errors(f"write {temporary}"):
                            file.write(chunk)
                        written += len(chunk)
                        if progress is not None:
                            progress.add(len(chunk))
            except TRANSFER_ERRORS as error:
                if progress is not None:
                    progress.add(-written)
                raise _TransferFailed() from error
        if download.expected and digest.hexdigest() != download.expected:
            raise ModelDownloadError(f"{download.url} does not match its checksum.")
        with _file_errors(f"save {download.target}"):
            # mkstemp makes the file private; the old script left files readable by all.
            temporary.chmod(0o644)
            os.replace(temporary, download.target)
    finally:
        temporary.unlink(missing_ok=True)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while chunk := file.read(CHUNK_BYTES):
            digest.update(chunk)
    return digest.hexdigest()
