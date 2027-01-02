import httpx
from pydantic import AwareDatetime, BaseModel, ValidationError

NEWEST_RELEASE_URL = (
    "https://api.github.com/repos/amitdvash/social-population-analysis/releases/latest"
)
# An admin's page waits for it.
TIMEOUT_SECONDS = 5


class GitHubUnavailableError(Exception):
    """GitHub cannot be reached or gave an unusable answer."""


class GitHubRelease(BaseModel):
    """A published release of the platform; GitHub leaves out drafts and pre-releases."""

    tag_name: str
    # The notes, in Markdown.
    body: str | None
    html_url: str
    published_at: AwareDatetime


def get_newest_release(transport: httpx.BaseTransport | None = None) -> GitHubRelease | None:
    """Return the newest release, or None when there is none.

    Raises GitHubUnavailableError when that cannot be checked.
    """
    try:
        with httpx.Client(
            transport=transport, timeout=TIMEOUT_SECONDS, follow_redirects=True
        ) as client:
            response = client.get(NEWEST_RELEASE_URL)
        if response.status_code == httpx.codes.NOT_FOUND:
            return None
        response.raise_for_status()
        return GitHubRelease.model_validate_json(response.content)
    except (httpx.HTTPError, ValidationError) as error:
        raise GitHubUnavailableError(type(error).__name__) from error
