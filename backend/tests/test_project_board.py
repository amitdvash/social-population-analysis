import importlib.util
import io
import json
from collections.abc import Callable
from datetime import date, timedelta
from types import ModuleType
from typing import Any

import pytest

from src.config import REPO_ROOT

TODAY = date.today()
UNKNOWN_ISSUE = 999
ITERATIONS = [
    {
        "id": "it-next",
        "title": "Sprint 7",
        "startDate": str(TODAY + timedelta(days=9)),
        "duration": 14,
    },
    {
        "id": "it-now",
        "title": "Sprint 6",
        "startDate": str(TODAY - timedelta(days=5)),
        "duration": 14,
    },
]
STATUSES = [{"id": "st-ready", "name": "Ready"}, {"id": "st-progress", "name": "In Progress"}]
PROJECT = {
    "id": "project-1",
    "title": "Board",
    "fields": {
        "nodes": [
            {},
            {"id": "f-size", "name": "Size", "options": [{"id": "s", "name": "S"}]},
            {"id": "f-status", "name": "Status", "options": STATUSES},
            {"id": "f-it", "name": "Sprint", "configuration": {"iterations": ITERATIONS}},
        ]
    },
}


def board_item(number: int, iteration: str | None, status: str | None) -> dict[str, Any]:
    return {
        "content": {
            "number": number,
            "state": "OPEN",
            "repository": {"nameWithOwner": "lab/app"},
        },
        "iteration": {"title": iteration} if iteration else None,
        "status": {"name": status} if status else None,
    }


@pytest.fixture
def board(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    script = REPO_ROOT / "infra" / "project-board.py"
    spec = importlib.util.spec_from_file_location("project_board", script)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for name, value in {
        "GITHUB_REPOSITORY": "lab/app",
        "PROJECT_TITLE": "Board",
        "ISSUES": "",
        "ITERATION": "",
        "STATUS": "",
    }.items():
        monkeypatch.setenv(name, value)
    return module


@pytest.fixture
def changes(board: ModuleType, monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Replaces GitHub: answers the queries and records the variables of each mutation."""
    recorded: list[dict[str, Any]] = []
    pages: dict[str | None, dict[str, Any]] = {
        None: {
            "pageInfo": {"hasNextPage": True, "endCursor": "page-2"},
            "nodes": [board_item(1, "Sprint 6", "Ready"), {"content": {}}, {"content": None}],
        },
        "page-2": {
            "pageInfo": {"hasNextPage": False, "endCursor": None},
            "nodes": [board_item(2, None, None)],
        },
    }

    def find_issue(sent: dict[str, Any]) -> dict[str, Any]:
        if sent["number"] == UNKNOWN_ISSUE:
            raise SystemExit("GitHub refused: no such issue")
        return {"repository": {"issue": {"id": f"i-{sent['number']}"}}}

    answers: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
        board.PROJECT_QUERY: lambda _: {"user": {"projectsV2": {"nodes": [PROJECT]}}},
        board.ITEMS_QUERY: lambda sent: {"node": {"items": pages[sent["after"]]}},
        board.ISSUE_QUERY: find_issue,
        board.ADD_MUTATION: lambda sent: {
            "addProjectV2ItemById": {"item": {"id": f"item-{sent['issue']}"}}
        },
        board.SET_MUTATION: lambda _: {},
    }

    def fake_graphql(query: str, **variables: Any) -> dict[str, Any]:
        if query in (board.ADD_MUTATION, board.SET_MUTATION):
            recorded.append(variables)
        return answers[query](variables)

    monkeypatch.setattr(board, "graphql", fake_graphql)
    return recorded


def test_lists_the_issues_of_every_page_without_drafts(
    board: ModuleType, changes: list[dict[str, Any]], capsys: pytest.CaptureFixture[str]
) -> None:
    board.main()

    assert capsys.readouterr().out.splitlines() == [
        "#1 | open | Sprint 6 | Ready",
        "#2 | open | no iteration | no status",
    ]
    assert changes == []


def test_adds_each_issue_and_sets_iteration_and_status(
    board: ModuleType,
    changes: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("ISSUES", "7 8")
    monkeypatch.setenv("ITERATION", "current")
    monkeypatch.setenv("STATUS", "in progress")

    board.main()

    assert [change.get("value") for change in changes] == [
        None,
        {"iterationId": "it-now"},
        {"singleSelectOptionId": "st-progress"},
    ] * 2
    assert changes[1]["item"] == "item-i-7"
    assert changes[2]["field"] == "f-status"
    assert changes[3]["issue"] == "i-8"
    assert capsys.readouterr().out.splitlines()[0] == "#7 | on the board | Sprint 6 | In Progress"


@pytest.mark.parametrize(("wanted", "chosen"), [("Next", "it-next"), ("sprint 7", "it-next")])
def test_chooses_an_iteration(board: ModuleType, wanted: str, chosen: str) -> None:
    assert board.choose_iteration(ITERATIONS, wanted, TODAY)["id"] == chosen


@pytest.mark.parametrize(
    ("name", "value", "message"),
    [
        ("ITERATION", "Sprint 99", "Use current, next or a title: Sprint 7, Sprint 6"),
        ("STATUS", "Doing", "Statuses: Ready, In Progress"),
    ],
)
def test_an_unknown_value_changes_nothing(
    board: ModuleType,
    changes: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    value: str,
    message: str,
) -> None:
    monkeypatch.setenv("ISSUES", "7")
    monkeypatch.setenv(name, value)

    with pytest.raises(SystemExit, match=message):
        board.main()

    assert changes == []


def test_a_value_without_issues_is_refused(
    board: ModuleType, changes: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("STATUS", "Ready")

    with pytest.raises(SystemExit, match="need ISSUES"):
        board.main()


def test_an_unknown_issue_changes_nothing(
    board: ModuleType, changes: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ISSUES", f"7 {UNKNOWN_ISSUE}")

    with pytest.raises(SystemExit, match="no such issue"):
        board.main()

    assert changes == []


def test_issue_numbers_with_other_characters_are_refused(
    board: ModuleType, changes: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ISSUES", "#7, 8")

    with pytest.raises(SystemExit, match="numbers separated by spaces"):
        board.main()

    assert changes == []


def test_an_error_in_githubs_answer_stops_the_run(
    board: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    answer = {"data": {"repository": None}, "errors": [{"message": "Could not resolve"}]}
    monkeypatch.setenv("PROJECT_TOKEN", "test-token")
    monkeypatch.setattr(
        board.urllib.request, "urlopen", lambda *_, **__: io.BytesIO(json.dumps(answer).encode())
    )

    with pytest.raises(SystemExit, match="Could not resolve"):
        board.graphql(board.ISSUE_QUERY, owner="lab", repo="app", number=999)
