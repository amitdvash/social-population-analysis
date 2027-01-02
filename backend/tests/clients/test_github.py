import httpx
import pytest

from src.clients.github import get_newest_release

RELEASE = {
    "tag_name": "v1.2.0",
    "body": "What is new",
    "html_url": "https://github.com/example/releases/v1.2.0",
    "published_at": "2027-01-10T08:00:00Z",
}


def test_it_returns_the_newest_release() -> None:
    release = get_newest_release(httpx.MockTransport(lambda _: httpx.Response(200, json=RELEASE)))

    assert release is not None
    assert (release.tag_name, release.body) == ("v1.2.0", "What is new")


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(404),
        httpx.Response(403),
        httpx.Response(200, text="<html>a login page</html>"),
    ],
)
def test_no_release_or_an_unusable_answer_is_none(response: httpx.Response) -> None:
    assert get_newest_release(httpx.MockTransport(lambda _: response)) is None


def test_a_server_without_internet_gets_none() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route to host")

    assert get_newest_release(httpx.MockTransport(refuse)) is None
