from datetime import datetime
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, Field, field_validator, model_validator


class AlertType(str, Enum):
    """Supported IoT smart plug alert types."""

    OUTSIDE_SCHEDULE = "OUTSIDE_SCHEDULE"
    POWER_EXCEEDED = "POWER_EXCEEDED"
    DAILY_BUDGET_EXCEEDED = "DAILY_BUDGET_EXCEEDED"
    PZEM_ERROR = "PZEM_ERROR"
    PZEM_RECOVERED = "PZEM_RECOVERED"
    WIFI_CONNECTED = "WIFI_CONNECTED"
    WIFI_DISCONNECTED = "WIFI_DISCONNECTED"


class AlertSeverity(str, Enum):
    """Supported alert severity levels."""

    INFO = "INFO"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


class AlertCreate(BaseModel):
    """Request payload for recording an alert from Telegram Bot."""

    device_id: int | None = Field(default=None, ge=1, examples=[1])
    device_code: str | None = Field(default=None, min_length=1, max_length=64, examples=["SMART_PLUG_001"])
    event_id: str = Field(..., min_length=1, max_length=128, examples=["alert-evt-001"])
    alert_type: AlertType = Field(..., examples=[AlertType.POWER_EXCEEDED])
    severity: AlertSeverity = Field(..., examples=[AlertSeverity.CRITICAL])
    message: str = Field(..., min_length=1, max_length=500, examples=["Power exceeded 2500W threshold"])
    value: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=4, examples=[2650.5])
    threshold: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=4, examples=[2500.0])
    occurred_at: datetime | None = Field(default=None, examples=["2026-12-07T09:30:00Z"])

    @field_validator("device_code")
    @classmethod
    def strip_optional_device_code(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("device_code must not be blank")
        return cleaned

    @field_validator("event_id", "message")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must not be blank")
        return cleaned

    @model_validator(mode="after")
    def validate_device_identifier(self) -> "AlertCreate":
        if self.device_id is None and self.device_code is None:
            raise ValueError("Either device_id or device_code must be provided")
        return self


class AlertResponse(BaseModel):
    """Response payload representing a persisted or deduplicated alert."""

    id: int
    device_id: int
    device_code: str
    event_id: str | None
    alert_type: str
    severity: str
    message: str
    value: Decimal | None
    threshold: Decimal | None
    occurred_at: datetime
    acknowledged: bool
    duplicate: bool = False
