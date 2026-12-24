from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.accounts.dependencies import get_current_user, require_admin
from src.accounts.models import User
from src.clients.postgres import get_db
from src.features import service, status
from src.features.schemas import EnabledFeatureOut, FeatureChangeIn, FeatureOut

router = APIRouter(prefix="/api/features", tags=["features"])
admin_router = APIRouter(prefix="/api/admin/features", tags=["admin"])

DB = Annotated[Session, Depends(get_db)]


@router.get("", dependencies=[Depends(get_current_user)])
def list_enabled_features(db: DB) -> list[EnabledFeatureOut]:
    return [EnabledFeatureOut.from_state(state) for state in status.list_enabled(db)]


@admin_router.get("", dependencies=[Depends(require_admin)])
def list_features(db: DB) -> list[FeatureOut]:
    return [FeatureOut.from_state(state) for state in service.list_states(db)]


@admin_router.patch("/{key}")
def update_feature(
    key: str, body: FeatureChangeIn, admin: Annotated[User, Depends(require_admin)], db: DB
) -> FeatureOut:
    state = service.set_enabled(db, key, body.enabled, actor=f"user {admin.id}")
    return FeatureOut.from_state(state)
