"""Runs one real emotions run over a synthetic dataset and prints its speed as JSON.

It calls the application's own run_analysis and processor, without Postgres or Redis. The
processor scores only on the CPU (#284), so --device gpu opens the same model files on the GPU
here, and --micro-batch replaces the processor's constant.
"""

import argparse
import json
import resource
import time
from functools import partial
from pathlib import Path
from typing import Any

import numpy as np
import onnxruntime as ort
import pyarrow.parquet as pq
from gpu import GpuMonitor

from src.config import settings
from src.emotions import processor
from src.emotions.constants import EMOTION_COLUMNS, MODULE, SENTIMENT_COLUMNS
from src.emotions.schemas import EmotionsRunParams
from src.shared.analysis import run_analysis

CpuSession = ort.InferenceSession
CUDA = "CUDAExecutionProvider"


def open_on_gpu(
    path: str, options: ort.SessionOptions, *, tf32: str, **_: Any
) -> ort.InferenceSession:
    # onnxruntime lets newer cards multiply in TF32, which keeps about 3 digits instead of 7.
    provider_options = {"use_tf32": "1" if tf32 == "on" else "0"}
    session = CpuSession(path, options, providers=[(CUDA, provider_options)])
    # onnxruntime falls back to the CPU with only a warning, which would look like a slow GPU.
    if CUDA not in session.get_providers():
        raise SystemExit("onnxruntime could not use the GPU; see its warning above")
    return session


def cpu_seconds() -> float:
    usage = resource.getrusage(resource.RUSAGE_SELF)
    return usage.ru_utime + usage.ru_stime


def largest_difference(run_dir: Path, reference: Path) -> float:
    """The largest gap between two runs' scores, over the batches both of them have."""
    names = [*SENTIMENT_COLUMNS, *EMOTION_COLUMNS]
    differences = []
    for expected_file in sorted(reference.glob("part-*.parquet")):
        expected = pq.read_table(expected_file)
        actual = pq.read_table(run_dir / expected_file.name)
        if actual["post_id"] != expected["post_id"]:
            raise SystemExit(f"{expected_file.name} has other posts than the reference run")
        differences += [
            float(np.abs(actual[name].to_numpy() - expected[name].to_numpy()).max())
            for name in names
        ]
    return max(differences)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--threads", type=int, required=True)
    parser.add_argument("--batches-at-once", type=int, default=1)
    parser.add_argument("--micro-batch", type=int, default=processor.MICRO_BATCH_SIZE)
    parser.add_argument("--device", choices=["cpu", "gpu"], default="cpu")
    parser.add_argument("--tf32", choices=["on", "off"], default="on", help="GPU only")
    parser.add_argument("--reference", type=Path, help="run folder to compare the scores with")
    args = parser.parse_args()

    settings.omp_num_threads = args.threads
    processor.MICRO_BATCH_SIZE = args.micro_batch
    if args.device == "gpu":
        ort.preload_dlls()
        ort.InferenceSession = partial(open_on_gpu, tf32=args.tf32)

    # The first call comes after the models are loaded and before the first batch.
    calls: list[tuple[float, float]] = []

    def report_progress(done: int, total: int | None, *, starts_new_batches: bool = False) -> None:
        calls.append((time.perf_counter(), cpu_seconds()))

    started = time.perf_counter()
    with GpuMonitor() as monitor:
        run_analysis(
            MODULE,
            EmotionsRunParams(dataset_id=1),
            dataset_dir=args.dataset,
            provenance={},
            build_processor=processor.build_processor,
            run_dir=args.run_dir,
            report_progress=report_progress,
            max_in_flight=lambda: args.batches_at_once,
        )
    (first_at, first_cpu), (last_at, last_cpu) = calls[0], calls[-1]
    posts = pq.read_metadata(args.dataset / "posts.parquet").num_rows
    seconds = last_at - first_at
    result = {
        "posts": posts,
        "load_s": round(first_at - started, 2),
        "seconds": round(seconds, 2),
        "posts_per_s": round(posts / seconds, 2),
        "cores_used": round((last_cpu - first_cpu) / seconds, 1),
        "peak_memory_gib": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024**2, 2),
        **monitor.summary(),
    }
    if args.reference is not None:
        result["max_score_difference"] = largest_difference(args.run_dir, args.reference)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
