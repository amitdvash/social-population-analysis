from collections.abc import Callable
from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from src.clients.postgres import get_db
from src.features import status


def require_feature(key: str) -> Callable[[Session], None]:
    """Return a dependency that lets a request through only while the feature is usable.

    A feature that is off answers 404 ``feature_disabled``; one that is on but not set up
    answers 409 ``feature_not_ready``.
    """

    def dependency(db: Annotated[Session, Depends(get_db)]) -> None:
        status.require_usable(db, key)

    return dependency
