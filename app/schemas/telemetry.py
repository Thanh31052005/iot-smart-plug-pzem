from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class PowerReadingCreate(BaseModel):
    """Request payload for ingesting PZEM sensor readings."""

    device_code: str = Field(..., min_length=1, max_length=64, examples=["SMART_PLUG_001"])
    voltage: Decimal = Field(..., ge=0, max_digits=7, decimal_places=2, examples=[220.5])
    current: Decimal = Field(..., ge=0, max_digits=8, decimal_places=3, examples=[1.25])
    power: Decimal = Field(..., ge=0, max_digits=10, decimal_places=2, examples=[275.63])
    energy: Decimal = Field(..., ge=0, max_digits=12, decimal_places=4, examples=[12.345])
    recorded_at: datetime | None = Field(default=None, examples=["2026-12-07T09:30:00Z"])

    @field_validator("device_code")
    @classmethod
    def strip_device_code(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("device_code must not be blank")
        return cleaned


class PowerReadingResponse(BaseModel):
    """Response payload representing a persisted power reading."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    device_id: int
    device_code: str
    voltage: Decimal
    current: Decimal
    power: Decimal
    energy: Decimal
    recorded_at: datetime
