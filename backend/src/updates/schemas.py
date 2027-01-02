from typing import Self

from pydantic import AwareDatetime, BaseModel

from src.clients.github import GitHubRelease
from src.config import UpdateChannel


class VersionOut(BaseModel):
    # "1.2.0". Null for code from before the first version, and in development.
    version: str | None
    # How many commits the code has after that version.
    later_changes: int
    # The code's commit, when it is not exactly a version. Null in development.
    commit: str | None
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
