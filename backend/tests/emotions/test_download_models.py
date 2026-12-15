import hashlib
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from src.emotions.constants import EMOTIONS_MODEL, SENTIMENT_MODEL

SCRIPT = Path(__file__).resolve().parents[3] / "infra" / "download-models.sh"


def test_the_download_script_pins_the_models_the_code_loads() -> None:
    pins = re.findall(r'^\s*"([\w.-]+/[\w.-]+) ([0-9a-f]{40})"$', SCRIPT.read_text(), re.MULTILINE)

    assert sorted(pins) == sorted(
        (model.repository, model.revision) for model in (SENTIMENT_MODEL, EMOTIONS_MODEL)
    )


FAKE_CURL = """#!/usr/bin/env bash
# Writes the content that tests/emotions/test_download_models.py expects for each URL.
echo "$@" >> "$CURL_LOG"
while [ $# -gt 0 ]; do [ "$1" = -o ] && out=$2; url=$1; shift; done
case "$url" in
    */SHA256SUMS) cat "$SUMS_FILE" > "$out" ;;
    *) printf 'content of %s' "${url##*/}" > "$out" ;;
esac
"""


def _sums(tmp_path: Path, wrong: str = "", missing: str = "") -> Path:
    lines = []
    for name in ("config.json", "tokenizer.json", "onnx/model.onnx"):
        if name == missing:
            continue
        digest = hashlib.sha256(f"content of {name.rsplit('/', 1)[-1]}".encode()).hexdigest()
        lines.append(f"{'0' * 64 if name == wrong else digest}  {name}")
    sums = tmp_path / "sums"
    sums.write_text("\n".join(lines) + "\n")
    return sums


@pytest.mark.skipif(sys.platform == "win32", reason="bash on Windows may be WSL, not Git Bash")
def test_the_download_script_downloads_once_and_verifies(tmp_path: Path) -> None:
    (tmp_path / "infra").mkdir()
    shutil.copy(SCRIPT, tmp_path / "infra" / SCRIPT.name)
    (tmp_path / "bin").mkdir()
    curl = tmp_path / "bin" / "curl"
    curl.write_text(FAKE_CURL)
    curl.chmod(0o755)
    env = {
        **os.environ,
        "PATH": f"{tmp_path / 'bin'}{os.pathsep}{os.environ['PATH']}",
        "CURL_LOG": str(tmp_path / "curl.log"),
        "SUMS_FILE": str(_sums(tmp_path)),
    }

    def run() -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", "infra/download-models.sh"],
            cwd=tmp_path,
            env=env,
            capture_output=True,
            text=True,
        )

    assert run().returncode == 0
    assert len(list((tmp_path / "models").rglob("model.onnx"))) == 2
    calls = (tmp_path / "curl.log").read_text().count("\n")

    assert run().returncode == 0
    assert (tmp_path / "curl.log").read_text().count("\n") == calls

    shutil.rmtree(tmp_path / "models")
    env["SUMS_FILE"] = str(_sums(tmp_path, wrong="config.json"))
    failed = run()
    assert failed.returncode == 1
    assert "does not match" in failed.stderr
    assert not list((tmp_path / "models").rglob("*.part"))

    shutil.rmtree(tmp_path / "models")
    env["SUMS_FILE"] = str(_sums(tmp_path, missing="config.json"))
    failed = run()
    assert failed.returncode == 1
    assert "not in SHA256SUMS" in failed.stderr
    assert not list((tmp_path / "models").rglob("SHA256SUMS"))
