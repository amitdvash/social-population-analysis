from collections.abc import Sequence
from typing import Any

from sqlalchemy import ColumnExpressionArgument, Select, func, select
from sqlalchemy.orm import DeclarativeBase, Session


class BaseDAO[ModelT: DeclarativeBase]:
    """Common queries for one table; subclasses set ``model`` and add their own queries."""

    model: type[ModelT]

    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, id_: Any) -> ModelT | None:
        """Return the row with this primary key, or None."""
        return self.session.get(self.model, id_)

    def create(self, row: ModelT) -> ModelT:
        """Add a new row and flush, so database defaults and the id are filled in."""
        self.session.add(row)
        self.session.flush()
        return row

    def list_page(
        self,
        page: int,
        page_size: int,
        *,
        order_by: Sequence[ColumnExpressionArgument[Any]],
        where: Sequence[ColumnExpressionArgument[bool]] = (),
    ) -> tuple[list[ModelT], int]:
        """Return one page of rows matching ``where``, and the total number of matches."""
        return self.paginate(select(self.model).where(*where).order_by(*order_by), page, page_size)

    def paginate(
        self, statement: Select[ModelT], page: int, page_size: int
    ) -> tuple[list[ModelT], int]:
        """Run a select of this DAO's model for one 1-based page, and count all its rows.

        The statement must be ordered by a unique key (e.g. end with the primary key), or
        rows with equal sort values can move between pages. Selects that return extra
        columns need their own query, since only the model rows are returned.
        """
        total = self.session.scalar(
            select(func.count()).select_from(statement.order_by(None).subquery())
        )
        rows = self.session.scalars(statement.limit(page_size).offset((page - 1) * page_size))
        return list(rows), total or 0
