from collections.abc import Callable
from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from src.clients.postgres import get_db
from src.features import status


def require_feature(key: str) -> Callable[[Session], None]:
    """Return a dependency that lets a request through only while the feature is on.

    A feature that is off answers 404 ``feature_disabled``. Whether it is ready is checked
    where a run starts (``jobs.service``), so its results stay readable while it waits.
    """

    def dependency(db: Annotated[Session, Depends(get_db)]) -> None:
        status.require_enabled(db, key)

    return dependency
