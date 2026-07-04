"""Reusable pagination primitives.

Every list endpoint shares one pagination contract instead of re-inventing it:

* ``PaginationParams`` — a FastAPI dependency that parses ``?page=&size=`` and
  computes the SQL ``limit``/``offset``.
* ``Page[T]`` — a generic response envelope carrying ``items`` plus metadata
  (total count, page, size, pages). Generic so ``Page[TaskRead]`` documents the
  exact item type in OpenAPI.

We use classic offset pagination because it is the easiest to learn and pairs
naturally with ``LIMIT/OFFSET``. The trade-off (offset pagination degrades on
very large offsets; keyset/cursor pagination scales better) is noted in
``docs/architecture.md``.
"""

from collections.abc import Sequence
from typing import Annotated, Generic, TypeVar

from fastapi import Query
from pydantic import BaseModel, Field

T = TypeVar("T")


class PaginationParams:
    """Dependency that reads ``page`` and ``size`` query params.

    Usage in a route::

        @router.get("/")
        async def list_items(pagination: Annotated[PaginationParams, Depends()]):
            ...
    """

    def __init__(
        self,
        page: Annotated[int, Query(ge=1, description="1-based page number")] = 1,
        size: Annotated[int, Query(ge=1, le=100, description="Items per page (max 100)")] = 20,
    ) -> None:
        self.page = page
        self.size = size

    @property
    def limit(self) -> int:
        return self.size

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.size


class Page(BaseModel, Generic[T]):
    """A generic paginated response envelope."""

    items: Sequence[T]
    total: int = Field(description="Total number of matching records")
    page: int
    size: int
    pages: int = Field(description="Total number of pages")

    @classmethod
    def create(cls, items: Sequence[T], total: int, params: PaginationParams) -> "Page[T]":
        """Build a page from a slice of items + the total count."""
        pages = (total + params.size - 1) // params.size if params.size else 0
        return cls(items=items, total=total, page=params.page, size=params.size, pages=pages)
