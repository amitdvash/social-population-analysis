import pytest
from sqlalchemy import String
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from src.shared.dao import BaseDAO


class DAOTestBase(DeclarativeBase):
    """Separate from the app's Base, so the migration test never expects this table."""


class Item(DAOTestBase):
    __tablename__ = "dao_test_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50))
    group: Mapped[str] = mapped_column(String(10))


class ItemDAO(BaseDAO[Item]):
    model = Item


@pytest.fixture
def dao(db_session: Session) -> ItemDAO:
    # Created inside the test's transaction, so the table is rolled back with it.
    DAOTestBase.metadata.create_all(db_session.connection())
    return ItemDAO(db_session)


def add_items(dao: ItemDAO, names: list[str], group: str = "a") -> None:
    for name in names:
        dao.create(Item(name=name, group=group))


def test_create_fills_in_the_id_and_get_returns_the_row(dao: ItemDAO) -> None:
    item = dao.create(Item(name="first", group="a"))

    assert item.id is not None
    assert dao.get(item.id) is item


def test_get_returns_none_for_a_missing_id(dao: ItemDAO) -> None:
    assert dao.get(12345) is None


def test_list_page_returns_the_requested_page_and_the_total(dao: ItemDAO) -> None:
    add_items(dao, ["e", "a", "d", "b", "c"])

    items, total = dao.list_page(2, 2, order_by=[Item.name])

    assert [item.name for item in items] == ["c", "d"]
    assert total == 5


def test_list_page_past_the_end_is_empty_but_keeps_the_total(dao: ItemDAO) -> None:
    add_items(dao, ["a", "b"])

    assert dao.list_page(3, 2, order_by=[Item.name]) == ([], 2)


def test_list_page_counts_only_rows_matching_where(dao: ItemDAO) -> None:
    add_items(dao, ["a", "b", "c"], group="kept")
    add_items(dao, ["x", "y"], group="other")

    items, total = dao.list_page(1, 2, order_by=[Item.name], where=[Item.group == "kept"])

    assert [item.name for item in items] == ["a", "b"]
    assert total == 3
