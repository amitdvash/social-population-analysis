from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert

from src.features.models import FeatureToggle
from src.shared.dao import BaseDAO


class FeatureToggleDAO(BaseDAO[FeatureToggle]):
    model = FeatureToggle

    def list_all(self) -> list[FeatureToggle]:
        return list(self.session.scalars(select(FeatureToggle)))

    def set_enabled_and_lock(self, key: str, enabled: bool) -> FeatureToggle:
        """Create or update the feature's row, which stays locked until the transaction ends."""
        return self.session.scalars(
            insert(FeatureToggle)
            .values(key=key, enabled=enabled)
            .on_conflict_do_update(
                index_elements=[FeatureToggle.key],
                set_={"enabled": enabled, "updated_at": func.now()},
            )
            .returning(FeatureToggle),
            execution_options={"populate_existing": True},
        ).one()

    def set_setup_version(self, key: str, version: str) -> None:
        self.session.execute(
            update(FeatureToggle)
            .where(FeatureToggle.key == key)
            .values(setup_version=version, updated_at=func.now())
        )
