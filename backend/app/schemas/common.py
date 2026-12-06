from typing import Any, Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


class Envelope(BaseModel):
    data: Any
    meta: dict = {}


def ok(data: Any, **meta: Any) -> dict:
    return {"data": data, "meta": meta}


def paged(items: list, total: int, page: int, page_size: int) -> dict:
    return {"data": items, "meta": {"total": total, "page": page, "page_size": page_size}}
