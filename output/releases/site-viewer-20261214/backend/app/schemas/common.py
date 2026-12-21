"""Shared response envelope and pagination schemas.

Every successful API response is wrapped as ``{code, message, data}`` with
``code == 0`` meaning success. Errors reuse the same envelope (with a non-zero
code) via the exception handlers in ``app.main`` so the frontend can rely on a
single, predictable shape.
"""
from __future__ import annotations

from typing import Generic, List, Optional, TypeVar

from pydantic import BaseModel, Field

DataT = TypeVar("DataT")


class ApiResponse(BaseModel, Generic[DataT]):
    code: int = 0
    message: str = "success"
    data: Optional[DataT] = None


def ok(data: DataT = None, message: str = "success") -> ApiResponse[DataT]:
    return ApiResponse(code=0, message=message, data=data)


class PageParams(BaseModel):
    page: int = Field(1, ge=1, description="1-based page number")
    page_size: int = Field(20, ge=1, le=200, description="items per page")

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


class Page(BaseModel, Generic[DataT]):
    items: List[DataT]
    total: int
    page: int
    page_size: int
    pages: int

    @classmethod
    def create(
        cls, items: List[DataT], total: int, page: int, page_size: int
    ) -> "Page[DataT]":
        pages = (total + page_size - 1) // page_size if page_size else 0
        return cls(
            items=items, total=total, page=page, page_size=page_size, pages=pages
        )


class Message(BaseModel):
    message: str
