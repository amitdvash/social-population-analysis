"""The large-machine measurements of scripts/stress, on fake models and a fake Ollama."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from src.config import REPO_ROOT
from src.datasets.parquet_dao import ParquetDAO
from src.shared.post_selection import EVERY_POST
from tests.emotions.fake_models import write_fake_models

STRESS = REPO_ROOT / "backend" / "scripts" / "stress"
# Answers every question, except in the reply to the author measured last.
FAKE_OLLAMA = """#!{python}
import json, os, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

replies = 0

class Handler(BaseHTTPRequestHandler):
    def answer(self, body):
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.answer({{"models": [{{"size": 6 * 1024**3, "size_vram": 4 * 1024**3}}]}})

    def do_POST(self):
        global replies
        replies += 1
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert request["options"]["num_thread"] == len(os.sched_getaffinity(0))
        count = {items} if replies < 3 else 0
        answers = {{str(n): "Somewhat accurate" for n in range(1, count + 1)}}
        self.answer({{"message": {{"content": json.dumps(answers)}}, "model": request["model"]}})

    def log_message(self, *args):
        pass

print("load_tensors:  AMX model buffer size =  4491.48 MiB", file=sys.stderr, flush=True)
host, port = os.environ["OLLAMA_HOST"].split(":")
ThreadingHTTPServer((host, int(port)), Handler).serve_forever()
"""


@pytest.fixture
def work_dir(tmp_path: Path) -> Path:
    write_fake_models(tmp_path / "models")
    program = tmp_path / "ollama" / "bin" / "ollama"
    program.parent.mkdir(parents=True)
    definition = REPO_ROOT / "backend/src/questionnaires/definitions/big_five_demo.json"
    items = len(json.loads(definition.read_text(encoding="utf-8"))["items"])
    program.write_text(FAKE_OLLAMA.format(python=sys.executable, items=items))
    program.chmod(0o755)
    return tmp_path


def run_smoke_plan(work_dir: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "round1.py", "smoke", f"--work-dir={work_dir}"],
        cwd=STRESS,
        env=os.environ,
        capture_output=True,
        text=True,
        check=False,
    )


def rows_of(work_dir: Path) -> list[dict[str, object]]:
    lines = (work_dir / "results-smoke.jsonl").read_text().splitlines()
    return [json.loads(line) for line in lines]


def test_smoke_plan_measures_both_analyses_once(work_dir: Path) -> None:
    result = run_smoke_plan(work_dir)

    assert result.returncode == 0, result.stderr
    emotions, llm = rows_of(work_dir)
    assert emotions["posts"] == 512
    assert float(str(emotions["posts_per_s"])) > 0
    assert (llm["authors"], llm["invalid"], llm["failed"]) == (2, 1, 0)
    assert (llm["model_gib"], llm["model_on_gpu_gib"]) == (6, 0)
    assert "| repeats |" in (work_dir / "summary-smoke.md").read_text()

    again = run_smoke_plan(work_dir)

    assert again.returncode == 0, again.stderr
    assert len(rows_of(work_dir)) == 2


def test_a_failed_measurement_is_recorded_and_tried_again(work_dir: Path) -> None:
    program = work_dir / "ollama" / "bin" / "ollama"
    working = program.read_text()
    program.write_text("#!/bin/sh\nexit 1\n")

    assert run_smoke_plan(work_dir).returncode != 0
    assert "error" in rows_of(work_dir)[1]

    program.write_text(working)

    assert run_smoke_plan(work_dir).returncode == 0
    assert [("error" in row) for row in rows_of(work_dir)] == [False, True, False]


def test_scores_of_two_runs_are_compared(work_dir: Path, tmp_path: Path) -> None:
    assert run_smoke_plan(work_dir).returncode == 0
    dataset = work_dir / "dataset-512"

    def measure(name: str, *options: str) -> dict[str, object]:
        output = subprocess.run(
            [
                sys.executable,
                "measure_emotions.py",
                f"--dataset={dataset}",
                f"--run-dir={tmp_path / name}",
                "--threads=1",
                *options,
            ],
            cwd=STRESS,
            env=os.environ
            | {
                "PYTHONPATH": str(REPO_ROOT / "backend"),
                "MODELS_DIR": str(work_dir / "models"),
                "DATA_DIR": str(tmp_path / f"{name}-data"),
            },
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        row: dict[str, object] = json.loads(output)
        return row

    measure("one-by-one")
    row = measure(
        "several-at-once",
        "--batches-at-once=2",
        "--micro-batch=64",
        f"--reference={tmp_path / 'one-by-one'}",
    )

    assert float(str(row["max_score_difference"])) <= 1e-4


def test_a_small_dataset_is_the_start_of_a_large_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.syspath_prepend(STRESS)
    from synthetic import write_dataset

    write_dataset(tmp_path / "small", 100)
    write_dataset(tmp_path / "large", 300)

    small, large = (
        next(ParquetDAO(tmp_path / name, 100).iter_post_batches())[1] for name in ("small", "large")
    )
    assert small.equals(large)
    assert ParquetDAO(tmp_path / "large").count_selection(EVERY_POST).authors == 5


def test_a_gpu_that_reports_no_utilization_is_still_summarized(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    program = tmp_path / "nvidia-smi"
    program.write_text(
        """#!/bin/sh
for option in "$@"; do [ "$option" = "--id=3" ] && found=1; done
[ -n "$found" ] || exit 1
echo "Example GPU, 100, [N/A]"
echo "Example GPU, 300, [N/A]"
"""
    )
    program.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", "3,4")
    monkeypatch.syspath_prepend(STRESS)
    from gpu import GpuMonitor

    with GpuMonitor() as monitor:
        assert monitor._process is not None
        monitor._process.wait(timeout=10)

    assert monitor.summary() == {"gpu": "Example GPU", "gpu_memory_mib": 300}
