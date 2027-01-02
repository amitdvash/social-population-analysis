from fastapi import APIRouter, Depends

from src.accounts.dependencies import require_admin
from src.config import settings
from src.features.dependencies import require_feature
from src.updates import service
from src.updates.constants import FEATURE_KEY
from src.updates.exceptions import UpdateCheckError
from src.updates.schemas import ReleaseOut, UpdateOut, VersionOut

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])


@router.get("/version")
def get_version() -> VersionOut:
    installed = service.get_version()
    return VersionOut(
        version=installed.version,
        later_changes=installed.later_changes,
        commit=installed.commit,
        update_channel=settings.update_channel,
    )


@router.get("/update", dependencies=[Depends(require_feature(FEATURE_KEY))])
def get_update() -> UpdateOut:
    try:
        release = service.find_newer_release()
    except UpdateCheckError:
        return UpdateOut(release=None, check_failed=True)
    return UpdateOut(
        release=None if release is None else ReleaseOut.from_release(release), check_failed=False
    )
