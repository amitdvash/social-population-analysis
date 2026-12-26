import pytest

from src.features.constants import FEATURES, Feature, FeatureSetup
from src.jobs.constants import JOB_TYPES, JobQueue, JobTypeConfig
from tests.features import handlers

# The jobs tests' fixture that runs a setup job on the test's connection.
from tests.jobs.conftest import task_sessions  # noqa: F401

DEMO = Feature(
    key="demo",
    name="Demo analysis",
    description="A feature for tests, with a setup step.",
    job_types=("demo_run",),
    setup=FeatureSetup(job_type="demo_setup", version="v2", description="Its files are missing."),
)


@pytest.fixture
def demo_feature(monkeypatch: pytest.MonkeyPatch) -> Feature:
    """Register DEMO, whose setup job records its context and marks the feature set up."""
    monkeypatch.setitem(FEATURES, DEMO.key, DEMO)
    monkeypatch.setitem(
        JOB_TYPES, "demo_setup", JobTypeConfig("tests.features.handlers.set_up", JobQueue.HEAVY, 60)
    )
    monkeypatch.setitem(
        JOB_TYPES,
        "demo_run",
        JobTypeConfig("tests.jobs.handlers.record_context", JobQueue.LIGHT, 60),
    )
    monkeypatch.setattr(handlers, "received", [])
    return DEMO
