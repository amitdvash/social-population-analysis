from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from src.config import settings
from src.features import status
from src.features.constants import FEATURES, FeatureStatus
from src.features.exceptions import (
    FeatureDisabledError,
    FeatureNotFoundError,
    FeatureNotReadyError,
)
from src.jobs.constants import RESUMABLE_QUEUED_AFTER, JobStatus
from tests.features.conftest import DEMO
from tests.features.helpers import add_setup_job, set_toggle

DEMO_SETUP = DEMO.setup
assert DEMO_SETUP is not None


pytestmark = pytest.mark.usefixtures("demo_feature")


def test_a_new_installation_has_only_the_features_that_start_on(db_session: Session) -> None:
    states = status.list_states(db_session)

    assert [state.feature.key for state in states] == list(FEATURES)
    assert [state.feature.key for state in status.list_enabled(db_session)] == ["update_notice"]


def test_a_feature_that_starts_on_can_be_turned_off(db_session: Session) -> None:
    status.require_enabled(db_session, "update_notice")

    set_toggle(db_session, "update_notice", False)

    with pytest.raises(FeatureDisabledError):
        status.require_enabled(db_session, "update_notice")


def test_a_feature_with_nothing_to_set_up_is_ready_once_on(db_session: Session) -> None:
    set_toggle(db_session, "topics", True)

    assert status.get_state(db_session, "topics").status is FeatureStatus.READY
    assert [state.feature.key for state in status.list_enabled(db_session)] == [
        "topics",
        "update_notice",
    ]
    status.require_usable(db_session, "topics")


def test_a_missing_setting_makes_the_feature_need_setup_and_names_it(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "smtp_host", "")
    set_toggle(db_session, "password_reset_email", True)

    state = status.get_state(db_session, "password_reset_email")

    assert state.status is FeatureStatus.NEEDS_SETUP
    assert state.reason is not None and "SMTP_HOST" in state.reason
    monkeypatch.setattr(settings, "smtp_host", "smtp.example")
    assert status.is_usable(db_session, "password_reset_email")


def test_a_feature_never_set_up_needs_its_setup(db_session: Session) -> None:
    set_toggle(db_session, "demo", True)

    state = status.get_state(db_session, "demo")

    assert (state.status, state.reason) == (FeatureStatus.NEEDS_SETUP, DEMO_SETUP.description)


def test_a_setup_of_an_older_version_needs_setup_again(db_session: Session) -> None:
    set_toggle(db_session, "demo", True, setup_version="old-revision")
    add_setup_job(db_session, DEMO_SETUP.job_type, JobStatus.SUCCEEDED)

    state = status.get_state(db_session, "demo")

    assert (state.status, state.reason) == (FeatureStatus.NEEDS_SETUP, DEMO_SETUP.description)


def test_a_feature_set_up_at_its_version_is_ready(db_session: Session) -> None:
    set_toggle(db_session, "demo", True, setup_version=DEMO_SETUP.version)

    assert status.get_state(db_session, "demo").status is FeatureStatus.READY


@pytest.mark.parametrize("job_status", [JobStatus.QUEUED, JobStatus.RUNNING])
def test_while_its_setup_job_is_active_the_feature_is_setting_up(
    db_session: Session, job_status: JobStatus
) -> None:
    set_toggle(db_session, "demo", True)
    job = add_setup_job(db_session, DEMO_SETUP.job_type, job_status, progress_done=2)

    state = status.get_state(db_session, "demo")

    assert state.status is FeatureStatus.SETTING_UP
    assert state.setup_job == job


def test_a_setup_job_queued_too_long_no_longer_counts_as_running(db_session: Session) -> None:
    set_toggle(db_session, "demo", True)
    add_setup_job(
        db_session,
        DEMO_SETUP.job_type,
        JobStatus.QUEUED,
        queued_at=datetime.now(UTC) - RESUMABLE_QUEUED_AFTER - timedelta(minutes=1),
    )

    state = status.get_state(db_session, "demo")

    assert (state.status, state.reason) == (
        FeatureStatus.NEEDS_SETUP,
        status.SETUP_WAITING_REASON,
    )


@pytest.mark.parametrize(
    ("job_status", "reason"),
    [
        (JobStatus.FAILED, "The setup failed: Could not download a file."),
        (JobStatus.INTERRUPTED, status.SETUP_STOPPED_REASON),
        (JobStatus.CANCELLED, status.SETUP_STOPPED_REASON),
    ],
)
def test_a_setup_that_did_not_finish_says_why(
    db_session: Session, job_status: JobStatus, reason: str
) -> None:
    set_toggle(db_session, "demo", True)
    add_setup_job(
        db_session,
        DEMO_SETUP.job_type,
        job_status,
        error_code="demo_download_failed",
        error_message="Could not download a file.",
    )

    state = status.get_state(db_session, "demo")

    assert (state.status, state.reason) == (FeatureStatus.NEEDS_SETUP, reason)


def test_require_usable_tells_off_from_not_ready(db_session: Session) -> None:
    with pytest.raises(FeatureDisabledError):
        status.require_usable(db_session, "demo")
    set_toggle(db_session, "demo", True)
    with pytest.raises(FeatureNotReadyError):
        status.require_usable(db_session, "demo")


def test_a_job_type_is_checked_against_its_feature_and_core_types_always_pass(
    db_session: Session,
) -> None:
    with pytest.raises(FeatureDisabledError):
        status.require_job_type_usable(db_session, "demo_run")
    status.require_job_type_usable(db_session, "not_a_feature_job")


def test_require_enabled_lets_a_feature_that_is_not_ready_through(db_session: Session) -> None:
    with pytest.raises(FeatureDisabledError):
        status.require_enabled(db_session, "demo")
    set_toggle(db_session, "demo", True)

    status.require_enabled(db_session, "demo")
    with pytest.raises(FeatureNotReadyError, match="Its files are missing."):
        status.require_usable(db_session, "demo")


def test_an_unknown_feature_is_not_found(db_session: Session) -> None:
    with pytest.raises(FeatureNotFoundError):
        status.get_state(db_session, "astrology")
