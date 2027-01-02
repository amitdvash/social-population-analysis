"""Which version this installation runs, and whether a newer one was released."""

import logging
import re
from dataclasses import dataclass

from redis.exceptions import RedisError

from src.clients import github
from src.clients import redis as redis_client
from src.clients.github import GitHubRelease, GitHubUnavailableError
from src.config import UpdateChannel, settings
from src.updates.constants import CHECK_AGAIN_AFTER, CHECK_EVERY
from src.updates.exceptions import UpdateCheckError

logger = logging.getLogger(__name__)

# v1.2.0, or what `git describe` adds after it for later commits.
_VERSION = re.compile(r"v?(\d+)\.(\d+)\.(\d+)(?:-(\d+)-g([0-9a-f]+))?")
_CACHE_KEY = "updates:newest_release"
# Cached in place of a release.
_NO_RELEASE = b"none"
_CHECK_FAILED = b"failed"


@dataclass(frozen=True)
class InstalledVersion:
    # None for code from before the first version, and in development.
    version: str | None
    later_changes: int
    # None exactly at a version, and in development.
    commit: str | None


def get_version() -> InstalledVersion:
    """Return the version this installation runs."""
    match = _VERSION.fullmatch(settings.app_version)
    if match is None:
        # A bare commit, or empty in development.
        return InstalledVersion(version=None, later_changes=0, commit=settings.app_version or None)
    major, minor, patch, later_changes, commit = match.groups()
    return InstalledVersion(
        version=f"{major}.{minor}.{patch}", later_changes=int(later_changes or 0), commit=commit
    )


def find_newer_release() -> GitHubRelease | None:
    """Return the newest release if it is newer than this installation.

    GitHub is asked when an admin opens the site, at most once a day.
    Raises UpdateCheckError when the last check failed.
    """
    if not settings.app_version or settings.update_channel is not UpdateChannel.RELEASES:
        return None
    release = _newest_release()
    if release is None:
        return None
    released = _parse(release.tag_name)
    if released is None:
        logger.warning("The newest release has no version number: %s", release.tag_name)
        return None
    current = _parse(settings.app_version)
    # Code with no version in its history is from before the first release.
    return release if current is None or released > current else None


def _parse(version: str) -> tuple[int, int, int] | None:
    match = _VERSION.fullmatch(version)
    return (int(match[1]), int(match[2]), int(match[3])) if match else None


def _newest_release() -> GitHubRelease | None:
    redis = redis_client.get_redis()
    try:
        answer = redis.get(_CACHE_KEY)
        if answer is None:
            answer = _ask_github()
            has_release = answer not in (_NO_RELEASE, _CHECK_FAILED)
            redis.set(_CACHE_KEY, answer, ex=CHECK_EVERY if has_release else CHECK_AGAIN_AFTER)
    except RedisError as error:
        # Without the cache every page would ask GitHub.
        logger.warning("Redis is unavailable, so new versions are not checked")
        raise UpdateCheckError from error
    if answer == _CHECK_FAILED:
        raise UpdateCheckError
    return None if answer == _NO_RELEASE else GitHubRelease.model_validate_json(answer)


def _ask_github() -> bytes:
    try:
        release = github.get_newest_release()
    except GitHubUnavailableError as error:
        # Expected on a server without internet access, so no traceback.
        logger.warning("Could not check for a new version: %s", error)
        return _CHECK_FAILED
    return _NO_RELEASE if release is None else release.model_dump_json().encode()
