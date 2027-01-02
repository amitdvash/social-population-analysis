"""GET /api/features, GET and PATCH /api/admin/features (#196)."""

import pytest
from fakeredis import FakeServer
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.accounts.constants import Role
from src.features.constants import FEATURES
from src.jobs.constants import JobStatus
from tests.auth_helpers import EMAIL, log_in, make_user
from tests.features.conftest import DEMO
from tests.features.helpers import add_setup_job, set_toggle

ADMIN_EMAIL = "admin@lab.example"


pytestmark = pytest.mark.usefixtures("demo_feature")


@pytest.fixture
def admin_client(client: TestClient, db_session: Session) -> TestClient:
    make_user(db_session, email=ADMIN_EMAIL, role=Role.ADMIN)
    log_in(client, ADMIN_EMAIL)
    return client


@pytest.fixture
def user_client(client: TestClient, db_session: Session) -> TestClient:
    make_user(db_session)
    log_in(client, EMAIL)
    return client


def test_any_logged_in_user_learns_which_features_are_on_and_why_one_is_not_ready(
    user_client: TestClient, db_session: Session
) -> None:
    set_toggle(db_session, "topics", True)
    set_toggle(db_session, "demo", True)

    response = user_client.get("/api/features")

    assert response.status_code == 200
    assert sorted(response.json(), key=lambda feature: feature["key"]) == [
        {"key": "demo", "ready": False, "reason": "Its files are missing."},
        {"key": "topics", "ready": True, "reason": None},
        {"key": "update_notice", "ready": True, "reason": None},
    ]


def test_the_usable_features_need_a_session(client: TestClient) -> None:
    assert client.get("/api/features").status_code == 401


def test_an_admin_lists_every_feature_with_its_state(
    admin_client: TestClient, db_session: Session
) -> None:
    setup = DEMO.setup
    assert setup is not None
    set_toggle(db_session, "demo", True)
    add_setup_job(db_session, setup.job_type, JobStatus.RUNNING, progress_done=2, progress_total=6)

    response = admin_client.get("/api/admin/features")

    assert response.status_code == 200
    by_key = {feature["key"]: feature for feature in response.json()}
    assert list(by_key) == list(FEATURES)
    assert by_key["demo"] == {
        "key": "demo",
        "name": DEMO.name,
        "description": DEMO.description,
        "enabled": True,
        "status": "setting_up",
        "reason": None,
        "setup_progress": {"done": 2, "total": 6},
        "can_run_setup": False,
    }
    assert (by_key["topics"]["enabled"], by_key["topics"]["status"]) == (False, "off")


@pytest.mark.usefixtures("redis_server")
def test_an_admin_turns_a_feature_on_and_off(admin_client: TestClient) -> None:
    on = admin_client.patch("/api/admin/features/topics", json={"enabled": True})
    off = admin_client.patch("/api/admin/features/topics", json={"enabled": False})

    assert (on.status_code, on.json()["status"]) == (200, "ready")
    assert (off.status_code, off.json()["status"]) == (200, "off")


def test_a_feature_whose_setup_failed_can_run_it_again(
    admin_client: TestClient, db_session: Session
) -> None:
    setup = DEMO.setup
    assert setup is not None
    set_toggle(db_session, "demo", True)
    add_setup_job(db_session, setup.job_type, JobStatus.FAILED, error_message="Disk full.")
    set_toggle(db_session, "topics", True)

    by_key = {feature["key"]: feature for feature in admin_client.get("/api/admin/features").json()}

    assert (by_key["demo"]["status"], by_key["demo"]["reason"]) == (
        "needs_setup",
        "The setup failed: Disk full.",
    )
    assert by_key["demo"]["can_run_setup"] is True
    assert by_key["topics"]["can_run_setup"] is False


def test_an_unknown_feature_is_404(admin_client: TestClient) -> None:
    response = admin_client.patch("/api/admin/features/astrology", json={"enabled": True})

    assert (response.status_code, response.json()["code"]) == (404, "feature_not_found")


def test_a_user_who_is_not_an_admin_cannot_see_or_change_features(
    user_client: TestClient, db_session: Session, redis_server: FakeServer
) -> None:
    listed = user_client.get("/api/admin/features")
    changed = user_client.patch("/api/admin/features/topics", json={"enabled": True})

    assert (listed.status_code, listed.json()["code"]) == (403, "admin_required")
    assert (changed.status_code, changed.json()["code"]) == (403, "admin_required")
    assert "topics" not in [feature["key"] for feature in user_client.get("/api/features").json()]
