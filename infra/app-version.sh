#!/usr/bin/env bash
# Prints the version of the checked-out code for the site: v1.2.0, v1.2.0-5-gabc1234 for five
# commits after it, or a bare commit from before the first version. Prints nothing without git.
set -euo pipefail

# The highest version, because two can be on one commit and `git describe` may name the older.
# Not a release candidate (v1.3.0-rc1), which the site cannot compare with a version.
version=$(git tag --merged HEAD --list 'v[0-9]*' --sort=-v:refname 2>/dev/null |
    grep -E '^v[0-9]+\.[0-9]+\.[0-9]+$' | head -n 1 || true)
git describe --tags --match "${version:-none}" --always 2>/dev/null || true
