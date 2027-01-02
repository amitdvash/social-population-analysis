import httpx
import pytest

from src.clients.github import GitHubUnavailableError, get_newest_release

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
        httpx.Response(403),
        httpx.Response(200, text="<html>a login page</html>"),
    ],
)
def test_an_unusable_answer_is_not_taken_for_no_release(response: httpx.Response) -> None:
    with pytest.raises(GitHubUnavailableError):
        get_newest_release(httpx.MockTransport(lambda _: response))


def test_no_release_yet_is_none() -> None:
    assert get_newest_release(httpx.MockTransport(lambda _: httpx.Response(404))) is None


def test_a_server_without_internet_cannot_check() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route to host")

    with pytest.raises(GitHubUnavailableError):
        get_newest_release(httpx.MockTransport(refuse))
