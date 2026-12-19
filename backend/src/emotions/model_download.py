"""Downloads the emotion models into the models folder and checks them, for the setup job.

Each file is checked against the SHA256SUMS published in its model repository at the
pinned revision. Files that already match are kept without a download, so the job can also
verify files copied in from another machine.
"""

import hashlib
import logging
import os
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO

from src.emotions.constants import MODELS, ONNX_FILE, ModelSpec
from src.emotions.exceptions import ModelDownloadError

logger = logging.getLogger(__name__)

HUGGING_FACE_URL = "https://huggingface.co"
CHECKSUMS_FILE = "SHA256SUMS"
MODEL_FILES = ("config.json", "tokenizer.json", ONNX_FILE)
CHUNK_BYTES = 1024 * 1024


def download_models(models_dir: Path, report_progress: Callable[[int, int | None], None]) -> None:
    """Fill models_dir with every pinned model file that is missing or does not match.

    Raises:
        ModelDownloadError: a download failed, a file does not match its checksum, or the
            checksums do not list it. No partial file is left behind.
    """
    files = [(model, name) for model in MODELS for name in MODEL_FILES]
    report_progress(0, len(files))
    for done, (model, name) in enumerate(files, start=1):
        folder = models_dir / model.repository / model.revision
        expected = _expected_checksum(model, folder, name)
        target = folder / name
        if target.is_file() and _sha256(target) == expected:
            logger.info("Kept %s", target)
        else:
            _download(_url(model, name), target, expected)
            logger.info("Downloaded %s", target)
        report_progress(done, len(files))


def _url(model: ModelSpec, name: str) -> str:
    return f"{HUGGING_FACE_URL}/{model.repository}/resolve/{model.revision}/{name}"


def _open(url: str) -> BinaryIO:
    response: BinaryIO = urllib.request.urlopen(url, timeout=60)
    return response


def _expected_checksum(model: ModelSpec, folder: Path, name: str) -> str:
    sums_path = folder / CHECKSUMS_FILE
    if not sums_path.is_file():
        _download(_url(model, CHECKSUMS_FILE), sums_path, expected=None)
    for line in sums_path.read_text(encoding="utf-8").splitlines():
        digest, _, path = line.partition(" ")
        # sha256sum writes "<digest>  <path>", or "<digest> *<path>" in binary mode.
        if path.strip().removeprefix("*") == name:
            return digest
    # A checksums file from a broken download would otherwise fail every later run.
    sums_path.unlink()
    raise ModelDownloadError(f"{model.repository}: {name} is not in {CHECKSUMS_FILE}.")


def _download(url: str, target: Path, expected: str | None) -> None:
    """Download to a temporary name beside the target, then rename once it checks out."""
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(f"{target.name}.part")
    digest = hashlib.sha256()
    try:
        with _open(url) as response, partial.open("wb") as file:
            while chunk := response.read(CHUNK_BYTES):
                digest.update(chunk)
                file.write(chunk)
        if expected is not None and digest.hexdigest() != expected:
            raise ModelDownloadError(f"{url} does not match its checksum.")
        os.replace(partial, target)
    except OSError as error:
        raise ModelDownloadError(f"Could not download {url}: {error}") from error
    finally:
        partial.unlink(missing_ok=True)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while chunk := file.read(CHUNK_BYTES):
            digest.update(chunk)
    return digest.hexdigest()
