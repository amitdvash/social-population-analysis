from enum import StrEnum


class ProjectRole(StrEnum):
    """Role inside one project: an owner also manages its members."""

    OWNER = "owner"
    MEMBER = "member"


PROJECT_NAME_MAX_LENGTH = 100
