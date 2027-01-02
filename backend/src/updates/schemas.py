from typing import Self

from pydantic import AwareDatetime, BaseModel

from src.clients.github import GitHubRelease
from src.config import UpdateChannel


class VersionOut(BaseModel):
    # "1.2.0", "1.2.0-5-gabc1234" for five commits after it, or a commit from before the first
    # version. Null in development.
    version: str | None
    update_channel: UpdateChannel


class ReleaseOut(BaseModel):
    version: str
    notes: str
    url: str
    published_at: AwareDatetime

    @classmethod
    def from_release(cls, release: GitHubRelease) -> Self:
        return cls(
            version=release.tag_name.removeprefix("v"),
            notes=release.body or "",
            url=release.html_url,
            published_at=release.published_at,
        )


class UpdateOut(BaseModel):
    # Null when no version newer than this installation is known.
    release: ReleaseOut | None
    # True when the server could not check, for example without internet access.
    check_failed: bool
