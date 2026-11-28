from src.exceptions import AppError


class ProjectAccessDeniedError(AppError):
    """Not a member of the project; also raised when it does not exist, to hide which do."""

    status_code = 403
    code = "project_access_denied"

    def __init__(self) -> None:
        super().__init__("You do not have access to this project.")


class ProjectOwnerRequiredError(AppError):
    """The action needs the owner role in the project."""

    status_code = 403
    code = "project_owner_required"

    def __init__(self) -> None:
        super().__init__("Only a project owner can do this.")


class ProjectNotFoundError(AppError):
    """No such project; raised only for an admin, who may know which projects exist."""

    status_code = 404
    code = "project_not_found"

    def __init__(self) -> None:
        super().__init__("Project not found.")


class UserNotFoundError(AppError):
    """No active account with this email; deliberately one error for unknown and deactivated."""

    status_code = 404
    code = "user_not_found"

    def __init__(self) -> None:
        super().__init__("No active user with this email.")


class AlreadyMemberError(AppError):
    """The user is already in the project."""

    status_code = 409
    code = "already_member"

    def __init__(self) -> None:
        super().__init__("This user is already in the project.")


class MemberNotFoundError(AppError):
    """The user to remove is not in the project."""

    status_code = 404
    code = "member_not_found"

    def __init__(self) -> None:
        super().__init__("This user is not in the project.")


class LastActiveOwnerError(AppError):
    """Removing this owner would leave the project without an owner who can log in."""

    status_code = 400
    code = "last_active_owner"

    def __init__(self) -> None:
        super().__init__(
            "A project needs at least one active owner. Add another owner before removing this one."
        )
