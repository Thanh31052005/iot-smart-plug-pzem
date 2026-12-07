from typing import Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class ApiResponse(BaseModel, Generic[T]):
    """Standardized JSON response wrapper for API endpoints."""

    success: bool = True
    message: str
    data: T


class PaginatedResponse(BaseModel, Generic[T]):
    """Standardized pagination payload for list/history endpoints."""

    items: list[T]
    total: int
    page: int
    page_size: int
    total_pages: int
