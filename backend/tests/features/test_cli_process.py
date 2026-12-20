"""The features CLI in a fresh interpreter, as the installer (#198) runs it.

The other tests run in a process that has already imported every model, which hid a
missing import: inserting a setup job needs the tables its foreign keys name.
"""

import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import text

from tests.db import migrate, throwaway_database

BACKEND_DIR = Path(__file__).resolve().parents[2]

# Registers a feature with a setup step, then runs the CLI as `python -m src.features.cli`.
ENABLE_A_FEATURE_WITH_SETUP = """
import sys
from src.features import cli
from src.features.constants import FEATURES, Feature, FeatureSetup
from src.jobs.constants import JOB_TYPES, JobQueue, JobTypeConfig

FEATURES["demo"] = Feature(
    key="demo", name="Demo", description="For tests.",
    setup=FeatureSetup(job_type="demo_setup", version="v1", description="Needs files."),
)
JOB_TYPES["demo_setup"] = JobTypeConfig("tests.features.handlers.set_up", JobQueue.HEAVY, 60)
sys.exit(cli.main(["enable", "demo"]))
"""


def test_enable_creates_the_setup_job_in_a_fresh_interpreter() -> None:
    with throwaway_database() as engine:
        migrate(engine, "head")
        assert engine.url.database is not None
        result = subprocess.run(
            [sys.executable, "-c", ENABLE_A_FEATURE_WITH_SETUP],
            cwd=BACKEND_DIR,
            # Nothing listens on this Redis port, so the job is recorded, then fails to queue.
            env={**os.environ, "POSTGRES_DB": engine.url.database, "REDIS_PORT": "1"},
            capture_output=True,
            text=True,
            timeout=120,
        )
        with engine.connect() as connection:
            jobs = connection.execute(text("SELECT type, project_id FROM jobs")).all()

    assert "NoReferencedTableError" not in result.stderr, result.stderr
    assert result.returncode == 1
    assert "demo: The job queue is unavailable" in result.stderr
    assert jobs == [("demo_setup", None)]


def test_a_worker_process_knows_every_table_once_it_runs_a_job() -> None:
    script = (
        "from unittest import mock\n"
        "from src.jobs import tasks\n"
        "from src.clients.postgres import Base\n"
        "with mock.patch.object(tasks, 'SessionLocal', side_effect=SystemExit(0)):\n"
        "    try:\n"
        "        tasks.run_job(1, 1)\n"
        "    except SystemExit:\n"
        "        pass\n"
        "Base.metadata.sorted_tables\n"
    )

    result = subprocess.run(
        [sys.executable, "-c", script], cwd=BACKEND_DIR, capture_output=True, text=True, timeout=120
    )

    assert result.returncode == 0, result.stderr
