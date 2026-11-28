from typing import Annotated

import pytest
from fastapi import FastAPI, Query
from fastapi.testclient import TestClient
from pydantic import BaseModel, ValidationError

from src.shared.schemas import MAX_PAGE, MAX_PAGE_SIZE, Page, PageParams


class ItemOut(BaseModel):
    name: str


def test_page_params_default_to_the_first_page() -> None:
    assert PageParams() == PageParams(page=1, page_size=20)


@pytest.mark.parametrize(
    "params",
    [{"page": 0}, {"page": MAX_PAGE + 1}, {"page_size": 0}, {"page_size": MAX_PAGE_SIZE + 1}],
)
def test_page_params_reject_out_of_range_values(params: dict[str, int]) -> None:
    with pytest.raises(ValidationError):
        PageParams.model_validate(params)


def test_page_serializes_its_items_with_their_schema() -> None:
    page = Page[ItemOut](items=[ItemOut(name="a")], total=3, page=1, page_size=1)

    assert page.model_dump() == {"items": [{"name": "a"}], "total": 3, "page": 1, "page_size": 1}


def test_page_params_are_read_from_the_query_string() -> None:
    app = FastAPI()

    @app.get("/items")
    def list_items(params: Annotated[PageParams, Query()]) -> PageParams:
        return params

    client = TestClient(app)

    assert client.get("/items?page=3&page_size=5").json() == {"page": 3, "page_size": 5}
    assert client.get(f"/items?page_size={MAX_PAGE_SIZE + 1}").status_code == 422
