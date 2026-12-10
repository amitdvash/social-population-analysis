from sqlalchemy import exists, func, select

from src.accounts.models import User
from src.datasets.models import Dataset
from src.shared.dao import BaseDAO

# Newest first; the id keeps the order stable across pages when two share a timestamp.
DATASET_ORDER = (Dataset.created_at.desc(), Dataset.id.desc())


class DatasetDAO(BaseDAO[Dataset]):
    model = Dataset

    def name_taken(self, project_id: int, name: str) -> bool:
        """Return whether the project already has a dataset with this name."""
        return bool(
            self.session.scalar(
                select(exists().where(Dataset.project_id == project_id, Dataset.name == name))
            )
        )

    def list_page_with_uploaders(
        self, project_id: int, page: int, page_size: int
    ) -> tuple[list[tuple[Dataset, User]], int]:
        """Return one page of the project's datasets with who uploaded each, and their total."""
        total = self.session.scalar(
            select(func.count()).select_from(Dataset).where(Dataset.project_id == project_id)
        )
        rows = self.session.execute(
            select(Dataset, User)
            .join(User, User.id == Dataset.uploaded_by)
            .where(Dataset.project_id == project_id)
            .order_by(*DATASET_ORDER)
            .limit(page_size)
            .offset((page - 1) * page_size)
        )
        return [(dataset, user) for dataset, user in rows], total or 0
