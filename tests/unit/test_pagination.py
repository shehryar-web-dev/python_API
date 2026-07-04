"""Unit tests for pagination math."""

from __future__ import annotations

from app.core.pagination import Page, PaginationParams


def test_offset_and_limit() -> None:
    params = PaginationParams(page=3, size=20)
    assert params.limit == 20
    assert params.offset == 40  # (3 - 1) * 20


def test_page_metadata_rounds_up() -> None:
    params = PaginationParams(page=1, size=10)
    page = Page.create(items=[1, 2, 3], total=25, params=params)
    assert page.total == 25
    assert page.pages == 3  # ceil(25 / 10)
    assert page.page == 1
    assert page.size == 10
    assert list(page.items) == [1, 2, 3]


def test_empty_result_has_zero_pages() -> None:
    params = PaginationParams(page=1, size=10)
    page = Page.create(items=[], total=0, params=params)
    assert page.pages == 0
    assert page.items == []
