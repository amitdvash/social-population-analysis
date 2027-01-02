from contextlib import nullcontext

import pytest
from fakeredis import FakeServer
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy.orm import Session

from src.config import settings
from src.features import cli
from src.features.constants import FEATURES
from src.features.models import FeatureToggle
from tests.features.conftest import DEMO

pytestmark = pytest.mark.usefixtures("redis_server", "demo_feature")


@pytest.fixture(autouse=True)
def cli_session(db_session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "SessionLocal", lambda: nullcontext(db_session))


def test_enable_turns_features_on_and_prints_their_state(
    db_session: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["enable", "topics", "demo"]) == 0

    lines = capsys.readouterr().out.splitlines()
    assert lines[0].split() == ["topics", "ready"]
    assert lines[1].split()[:3] == ["demo", "setting_up", "0/?"]
    assert db_session.get_one(FeatureToggle, "demo").enabled


def test_disable_turns_a_feature_off(
    db_session: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    cli.main(["enable", "topics"])

    assert cli.main(["disable", "topics"]) == 0

    assert capsys.readouterr().out.splitlines()[-1].split() == ["topics", "off"]
    assert not db_session.get_one(FeatureToggle, "topics").enabled


def test_list_prints_every_feature_with_why_it_is_not_ready(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "smtp_host", "")
    cli.main(["enable", "password_reset_email"])
    capsys.readouterr()

    assert cli.main(["list"]) == 0

    lines = capsys.readouterr().out.splitlines()
    assert [line.split()[0] for line in lines] == list(FEATURES)
    [email] = [line for line in lines if line.startswith("password_reset_email")]
    assert "needs_setup" in email and "SMTP_HOST" in email


def test_an_unknown_feature_is_refused(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["enable", "astrology"])

    assert exit_info.value.code == 2
    assert "invalid choice: 'astrology'" in capsys.readouterr().err


def test_a_queue_that_is_down_fails_the_command(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], redis_server: FakeServer
) -> None:
    def unreachable(*args: object, **kwargs: object) -> None:
        raise RedisConnectionError()

    monkeypatch.setattr("rq.Queue.enqueue", unreachable)

    assert cli.main(["enable", "demo"]) == 1
    assert capsys.readouterr().err.startswith("demo: The job queue is unavailable")


def test_describe_prints_each_feature_that_starts_off_with_the_settings_it_misses(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "smtp_host", "")

    assert cli.main(["describe"]) == 0

    rows = [line.split("\t") for line in capsys.readouterr().out.splitlines()]
    assert [row[0] for row in rows] == [key for key in FEATURES if key != "update_notice"]
    by_key = {row[0]: row for row in rows}
    assert by_key["demo"] == ["demo", DEMO.name, DEMO.description, ""]
    assert by_key["password_reset_email"][3] == "SMTP_HOST"
