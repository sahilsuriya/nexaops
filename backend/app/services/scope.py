"""Tenant-scoped query helpers. Routers and services must go through these for tenant tables."""

from typing import TypeVar

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.core.errors import NotFound

T = TypeVar("T")


def scoped(model: type[T], tenant_id: str) -> Select:
    return select(model).where(model.tenant_id == tenant_id)  # type: ignore[attr-defined]


def get_scoped(db: Session, model: type[T], obj_id: str, tenant_id: str) -> T:
    obj = db.scalar(scoped(model, tenant_id).where(model.id == obj_id))  # type: ignore[attr-defined]
    if obj is None:
        # Same response for "missing" and "belongs to another tenant" to avoid leaking existence.
        raise NotFound(f"{model.__name__} not found")
    return obj


def page_params(page: int, page_size: int) -> tuple[int, int]:
    page = max(page, 1)
    page_size = min(max(page_size, 1), 100)
    return (page - 1) * page_size, page_size
