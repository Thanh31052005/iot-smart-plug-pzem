from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DeviceSettingUpdate(BaseModel):
    """Request payload for updating device threshold and billing settings."""

    device_id: int | None = Field(default=None, ge=1, examples=[1])
    device_code: str | None = Field(default=None, min_length=1, max_length=64, examples=["SMART_PLUG_001"])
    max_power: Decimal = Field(..., gt=0, max_digits=10, decimal_places=2, examples=[2500.0])
    daily_budget: Decimal = Field(..., ge=0, max_digits=12, decimal_places=2, examples=[50000.0])
    electricity_price: Decimal = Field(..., ge=0, max_digits=10, decimal_places=2, examples=[3000.0])
    continuous_alert_minutes: int = Field(..., ge=0, le=10080, examples=[120])

    @field_validator("device_code")
    @classmethod
    def strip_optional_device_code(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("device_code must not be blank")
        return cleaned


class DeviceSettingResponse(BaseModel):
    """Response payload representing device settings."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    device_id: int
    device_code: str
    max_power: Decimal
    daily_budget: Decimal
    electricity_price: Decimal
    continuous_alert_minutes: int
    updated_at: datetime
