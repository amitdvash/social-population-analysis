"""Round 1 of the large-machine measurements: what cores, a GPU and parallel requests give.

Runs every configuration of a plan in a process of its own, three times, and appends one JSON
line per measurement to <work dir>/results-<plan>.jsonl. A plan that was cut off goes on where it
stopped. A measurement that fails is recorded and does not stop the others; running the plan
again tries it again. Start it with run.sh; see README.md in this folder.
"""

import argparse
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from synthetic import write_dataset

HERE = Path(__file__).parent
BACKEND = HERE.parents[1]
MODEL = "llama3.1:8b"
SMALL, LARGE, SMOKE = 2_048, 20_480, 512


@dataclass(frozen=True)
class Measurement:
    script: str  # measure_<script>.py
    posts: int  # in the dataset
    options: dict[str, str | int]
    repeats: int = 3

    @property
    def name(self) -> str:
        return " ".join([self.script, *(f"{key}={value}" for key, value in self.options.items())])


def emotions_plan(cores: int) -> list[Measurement]:
    return [
        Measurement("emotions", SMALL, {"threads": threads, "batches-at-once": batches})
        for threads in (7, 16, 32, 64)
        if threads <= cores
        for batches in (1, 2, 4)
    ]


def gpu_plan(cores: int) -> list[Measurement]:
    return [
        # First, because the GPU's scores are compared with its scores.
        Measurement("emotions", SMALL, {"threads": cores}, repeats=1),
        *(
            Measurement("emotions", LARGE, {"device": "gpu", "threads": cores, "micro-batch": size})
            for size in (8, 64, 256)
        ),
        *(
            Measurement(
                "emotions",
                LARGE,
                {"device": "gpu", "threads": cores, "micro-batch": size, "tf32": "off"},
            )
            for size in (8, 64, 256)
        ),
        *(
            Measurement(
                "llm", LARGE, {"device": "gpu", "threads": cores, "parallel": n, "authors": 32}
            )
            for n in (1, 4, 8, 16)
        ),
    ]


def llm_cpu_plan(cores: int) -> list[Measurement]:
    return [
        Measurement(
            "llm", SMALL, {"device": "cpu", "threads": threads, "parallel": n, "authors": 8}
        )
        for threads in (16, 32, 64)
        if threads <= cores
        for n in (1, 2, 4)
    ]


def smoke_plan(cores: int) -> list[Measurement]:
    """A few minutes on the CPU, to see that the installation works."""
    return [
        Measurement("emotions", SMOKE, {"threads": cores}, repeats=1),
        Measurement(
            "llm",
            SMOKE,
            {"device": "cpu", "threads": cores, "parallel": 1, "authors": 2},
            repeats=1,
        ),
    ]


def smoke_gpu_plan(cores: int) -> list[Measurement]:
    return [
        Measurement("emotions", SMOKE, {"threads": cores}, repeats=1),
        Measurement(
            "emotions", SMOKE, {"device": "gpu", "threads": cores, "micro-batch": 64}, repeats=1
        ),
        Measurement(
            "emotions",
            SMOKE,
            {"device": "gpu", "threads": cores, "micro-batch": 64, "tf32": "off"},
            repeats=1,
        ),
        Measurement(
            "llm",
            SMOKE,
            {"device": "gpu", "threads": cores, "parallel": 2, "authors": 4},
            repeats=1,
        ),
    ]


PLANS = {
    "smoke": smoke_plan,
    "smoke-gpu": smoke_gpu_plan,
    "emotions": emotions_plan,
    "llm-cpu": llm_cpu_plan,
    "gpu": gpu_plan,
}


def run_plan(plan: str, work_dir: Path, cores: int) -> bool:
    """Take the measurements the results file does not have; return whether all succeeded."""
    results_file = work_dir / f"results-{plan}.jsonl"
    done = {(row["name"], row["repeat"]) for row in read_results(results_file)}
    measurements = PLANS[plan](cores)
    reference = work_dir / f"reference-{plan}"
    failures = 0
    for measurement in measurements:
        dataset = work_dir / f"dataset-{measurement.posts}"
        if not (dataset / "authors.parquet").exists():
            write_dataset(dataset, measurement.posts)
        for repeat in range(1, measurement.repeats + 1):
            if (measurement.name, repeat) in done:
                continue
            print(f"{time.strftime('%H:%M:%S')}  {measurement.name}  ({repeat})", flush=True)
            row = {"name": measurement.name, "repeat": repeat, "cores": cores}
            result = measure(measurement, dataset, work_dir, reference, plan)
            failures += "error" in result
            with results_file.open("a") as file:
                file.write(json.dumps(row | result) + "\n")
    (work_dir / f"summary-{plan}.md").write_text(summarize(read_results(results_file)))
    print((work_dir / f"summary-{plan}.md").read_text())
    return failures == 0


def measure(
    measurement: Measurement, dataset: Path, work_dir: Path, reference: Path, plan: str
) -> dict[str, object]:
    options = [f"--{key}={value}" for key, value in measurement.options.items()]
    command = [sys.executable, str(HERE / f"measure_{measurement.script}.py"), *options]
    command.append(f"--dataset={dataset}")
    on_gpu = measurement.options.get("device") == "gpu"
    with tempfile.TemporaryDirectory(dir=work_dir) as scratch:
        run_dir = Path(scratch) / "run"
        if measurement.script == "llm":
            command += [f"--ollama={work_dir / 'ollama' / 'bin' / 'ollama'}", f"--model={MODEL}"]
            # Of its own, because the GPU check reads it while another plan may run.
            command.append(f"--server-log={work_dir / f'ollama-serve-{plan}.log'}")
        else:
            command.append(f"--run-dir={run_dir}")
            if on_gpu:
                command.append(f"--reference={reference}")
        env = os.environ | {
            "PYTHONPATH": str(BACKEND),
            # Of its own, because two processes can collide in a shared DuckDB folder (#282).
            "DATA_DIR": scratch,
            "MODELS_DIR": str(work_dir / "models"),
            "OLLAMA_MODELS": str(work_dir / "ollama-models"),
        }
        completed = subprocess.run(command, env=env, stdout=subprocess.PIPE, text=True)
        if completed.returncode != 0:
            return {"error": f"exit code {completed.returncode}; the reason is in the log"}
        if measurement.script == "emotions" and not on_gpu and plan in ("gpu", "smoke-gpu"):
            shutil.copytree(run_dir, reference, dirs_exist_ok=True)
        result: dict[str, object] = json.loads(completed.stdout.splitlines()[-1])
        return result


def read_results(path: Path) -> list[dict[str, object]]:
    """The successful measurements so far."""
    if not path.exists():
        return []
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    return [row for row in rows if "error" not in row]


def summarize(rows: list[dict[str, object]]) -> str:
    """A Markdown table per script: the median of each number over the repeats."""
    lines = []
    for script in ("emotions", "llm"):
        names = dict.fromkeys(
            str(row["name"]) for row in rows if str(row["name"]).startswith(script)
        )
        groups = [[row for row in rows if row["name"] == name] for name in names]
        columns = [
            key
            for key in dict.fromkeys(key for group in groups for row in group for key in row)
            if key not in ("name", "repeat")
        ]
        if not groups:
            continue
        lines += [
            f"| {script} | repeats | " + " | ".join(columns) + " |",
            "|---" * (len(columns) + 2) + "|",
        ]
        for name, group in zip(names, groups, strict=True):
            cells = [median_of([row[key] for row in group if key in row]) for key in columns]
            lines.append(f"| {name} | {len(group)} | " + " | ".join(cells) + " |")
        lines.append("")
    return "\n".join(lines)


def median_of(values: list[object]) -> str:
    if not values:
        return ""
    if isinstance(values[0], str):
        return values[0]
    return f"{statistics.median(map(float, values)):g}"  # type: ignore[arg-type]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", choices=PLANS)
    parser.add_argument("--work-dir", type=Path, required=True, help="what prepare.sh filled")
    args = parser.parse_args()
    # The cores this process may use: Slurm gives a job part of the machine.
    cores = len(os.sched_getaffinity(0))
    if not run_plan(args.plan, args.work_dir.resolve(), cores):
        raise SystemExit("some measurements failed; run the plan again to retry them")


if __name__ == "__main__":
    main()
