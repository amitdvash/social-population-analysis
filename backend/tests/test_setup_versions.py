"""Which code ./setup.sh installs and updates to, with real git and a fake docker."""

import os
import subprocess
from pathlib import Path

import pytest

from tests.test_setup_script import OLD_ENV, installation, run, write_env  # noqa: F401

ENV = f"{OLD_ENV}\nAPI_KEYS_SECRET=keep-me\n"
GIT_IDENTITY = {
    name: "test@example.org"
    for name in (
        "GIT_AUTHOR_NAME",
        "GIT_AUTHOR_EMAIL",
        "GIT_COMMITTER_NAME",
        "GIT_COMMITTER_EMAIL",
    )
}


def git(root: Path, *arguments: str) -> str:
    result = subprocess.run(
        ["git", *arguments],
        cwd=root,
        env={**os.environ, **GIT_IDENTITY},
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


class Remote:
    """The team's repository: commits on main, some of them released."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def commit(self, name: str, *tags: str) -> None:
        (self.root / "change.txt").write_text(name)
        git(self.root, "add", "-A")
        git(self.root, "commit", "-m", name)
        for tag in tags:
            git(self.root, "tag", tag)


@pytest.fixture
def remote(installation: Path, tmp_path: Path) -> Remote:  # noqa: F811
    """A repository with the scripts on main, and no version yet."""
    (tmp_path / "bin" / "git").unlink()
    # Records the version each start builds into the image.
    docker = tmp_path / "bin" / "docker"
    record = f'    *" up -d"*) echo "$APP_VERSION" >{tmp_path}/built ;;'
    docker.write_text(docker.read_text().replace('case "$*" in', f'case "$*" in\n{record}'))
    root = tmp_path / "remote"
    installation.rename(root)
    (root / ".gitignore").write_text(".env\ndata/\nmodels/\n")
    git(root, "init", "--initial-branch=main")
    repository = Remote(root)
    repository.commit("first")
    return repository


def clone(remote: Remote) -> Path:
    root = remote.root.parent / "clone"
    git(remote.root.parent, "clone", str(remote.root), str(root))
    return root


def built(root: Path) -> str:
    return (root.parent / "built").read_text().strip()


def change(root: Path) -> str:
    return (root / "change.txt").read_text()


def test_a_first_run_installs_the_newest_version_and_not_later_changes(remote: Remote) -> None:
    remote.commit("one", "v1.9.0")
    remote.commit("two", "v1.10.0")
    remote.commit("candidate", "v2.0.0-rc1")
    remote.commit("unreleased")
    root = clone(remote)

    # No answers, so it stops at its first question.
    result = run(root, "bash", "setup.sh")

    assert "The code is now at version 1.10.0" in result.stdout
    assert change(root) == "two"


def test_an_update_moves_to_the_next_version_only_once_it_is_released(remote: Remote) -> None:
    remote.commit("one", "v1.0.0")
    root = clone(remote)
    write_env(root, ENV)
    remote.commit("two")

    before = run(root, "bash", "setup.sh")
    built_before = built(root)
    git(remote.root, "tag", "v1.1.0")
    after = run(root, "bash", "setup.sh")

    assert before.returncode == 0, before.stderr
    assert "at the newest version, 1.0.0" in before.stdout
    assert built_before == "v1.0.0"
    assert after.returncode == 0, after.stderr
    assert (change(root), built(root)) == ("two", "v1.1.0")
    # A further update works from the version's checkout, which is on no branch.
    remote.commit("three", "v1.2.0")
    assert run(root, "bash", "setup.sh").returncode == 0
    assert (change(root), built(root)) == ("three", "v1.2.0")


def test_a_trial_version_updates_to_the_first_full_one(remote: Remote) -> None:
    remote.commit("trial", "v0.9.0")
    remote.commit("trial fix", "v0.10.0")
    root = clone(remote)
    write_env(root, ENV)
    remote.commit("full", "v1.0.0")

    result = run(root, "bash", "setup.sh")

    assert result.returncode == 0, result.stderr
    assert (change(root), built(root)) == ("full", "v1.0.0")


def test_an_installation_ahead_of_the_newest_version_waits_for_one_with_its_changes(
    remote: Remote,
) -> None:
    remote.commit("one", "v1.0.0")
    remote.commit("two")
    root = clone(remote)
    write_env(root, ENV)

    ahead = run(root, "bash", "setup.sh")
    kept = change(root)
    remote.commit("three", "v1.1.0")
    after = run(root, "bash", "setup.sh")

    assert ahead.returncode == 0, ahead.stderr
    assert "It moves to the first version that has them" in ahead.stdout
    assert kept == "two"
    assert after.returncode == 0, after.stderr
    assert (change(root), built(root)) == ("three", "v1.1.0")


@pytest.mark.parametrize("channel", ["main", "releases"])
def test_main_or_no_version_yet_updates_to_every_change(remote: Remote, channel: str) -> None:
    if channel == "main":
        remote.commit("one", "v1.0.0")
    root = clone(remote)
    write_env(root, f"{ENV}UPDATE_CHANNEL={channel}\n")
    remote.commit("two")

    result = run(root, "bash", "setup.sh")

    assert result.returncode == 0, result.stderr
    assert change(root) == "two"


def test_a_release_candidate_is_not_the_version_and_moving_its_tag_blocks_nothing(
    remote: Remote,
) -> None:
    remote.commit("one", "v1.0.0")
    remote.commit("two", "v1.1.0-rc1")
    root = clone(remote)
    write_env(root, ENV)

    candidate = run(root, "bash", "setup.sh")
    built_candidate = built(root)
    remote.commit("three", "v1.1.0")
    git(remote.root, "tag", "--force", "v1.1.0-rc1")
    after = run(root, "bash", "setup.sh")

    assert candidate.returncode == 0, candidate.stderr
    assert built_candidate.startswith("v1.0.0-1-g")
    assert after.returncode == 0, after.stderr
    assert (change(root), built(root)) == ("three", "v1.1.0")


def test_following_main_from_a_version_says_how_to_get_on_the_branch(remote: Remote) -> None:
    remote.commit("one", "v1.0.0")
    root = clone(remote)
    write_env(root, f"{ENV}UPDATE_CHANNEL=main\n")
    git(root, "checkout", "v1.0.0")
    remote.commit("two")

    stuck = run(root, "bash", "setup.sh")
    git(root, "checkout", "main")
    after = run(root, "bash", "setup.sh")

    assert stuck.returncode == 1
    assert "Run git checkout main" in stuck.stderr
    assert after.returncode == 0, after.stderr
    assert change(root) == "two"


def test_of_two_versions_on_one_commit_the_site_gets_the_higher(remote: Remote) -> None:
    remote.commit("one", "v1.10.0", "v1.9.0")
    # The tag that `git describe` prefers: annotated.
    git(remote.root, "tag", "--force", "-a", "-m", "old", "v1.9.0")
    root = clone(remote)
    write_env(root, ENV)

    result = run(root, "bash", "setup.sh")

    assert result.returncode == 0, result.stderr
    assert built(root) == "v1.10.0"


def test_an_unknown_channel_changes_nothing(remote: Remote) -> None:
    remote.commit("one", "v1.0.0")
    root = clone(remote)
    write_env(root, f"{ENV}UPDATE_CHANNEL=nightly\n")

    result = run(root, "bash", "setup.sh")

    assert result.returncode == 1
    assert "It can be: releases main" in result.stderr


def test_an_edited_file_stops_the_update_before_anything_changes(remote: Remote) -> None:
    remote.commit("one", "v1.0.0")
    root = clone(remote)
    write_env(root, ENV)
    remote.commit("two", "v1.1.0")
    (root / "change.txt").write_text("edited")

    result = run(root, "bash", "setup.sh")

    assert result.returncode == 1
    assert "could not move to version 1.1.0" in result.stderr
    assert change(root) == "edited"
    assert not (root.parent / "built").exists()


@pytest.mark.parametrize("earlier", ["a database", "only data/", "unknown, docker is stopped"])
def test_a_folder_that_may_have_an_earlier_installation_keeps_its_code(
    remote: Remote, earlier: str
) -> None:
    remote.commit("one", "v1.0.0")
    remote.commit("two")
    root = clone(remote)
    docker = root.parent / "bin" / "docker"
    if earlier == "only data/":
        (root / "data").mkdir()
        (root / "data" / "posts.parquet").touch()
    else:
        answer = "echo old" if earlier == "a database" else "exit 1"
        docker.write_text(
            docker.read_text().replace(
                'case "$*" in', f'case "$*" in\n    "volume ls"*) {answer} ;;', 1
            )
        )

    run(root, "bash", "setup.sh")

    assert change(root) == "two"
