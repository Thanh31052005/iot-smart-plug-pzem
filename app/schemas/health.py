from datetime import datetime

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Schema for basic backend health check response."""

    status: str
    service: str
    version: str
    environment: str
    timestamp: datetime


class DatabaseHealthResponse(BaseModel):
    """Schema for database connectivity health check response."""

    status: str
    database: str
    detail: str | None = None
    timestamp: datetime
