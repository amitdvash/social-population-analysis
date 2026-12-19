from src.exceptions import AppError


class FeatureNotFoundError(AppError):
    """No feature with this key in the registry."""

    status_code = 404
    code = "feature_not_found"

    def __init__(self, key: str) -> None:
        super().__init__(f"There is no feature {key!r}.")


class FeatureDisabledError(AppError):
    """The feature is turned off, so its endpoints and jobs act as if it did not exist."""

    status_code = 404
    code = "feature_disabled"

    def __init__(self, name: str) -> None:
        super().__init__(f"{name} is turned off on this server.")


class FeatureNotReadyError(AppError):
    """The feature is on, but the server is not set up for it yet.

    The reason may name server settings, so only admins see it, in Admin › Features.
    """

    status_code = 409
    code = "feature_not_ready"

    def __init__(self, name: str) -> None:
        super().__init__(
            f"{name} is not set up on this server yet. An admin can see why in Admin › Features."
        )
