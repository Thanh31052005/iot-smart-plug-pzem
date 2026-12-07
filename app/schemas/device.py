from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class DeviceEventType(str, Enum):
    """Supported smart plug operational event types."""

    RELAY_ON = "RELAY_ON"
    RELAY_OFF = "RELAY_OFF"
    WIFI_CONNECTED = "WIFI_CONNECTED"
    WIFI_DISCONNECTED = "WIFI_DISCONNECTED"
    PZEM_ERROR = "PZEM_ERROR"
    PZEM_RECOVERED = "PZEM_RECOVERED"
    SESSION_STARTED = "SESSION_STARTED"
    SESSION_ENDED = "SESSION_ENDED"
    OUTSIDE_SCHEDULE = "OUTSIDE_SCHEDULE"


class DeviceStatusUpdate(BaseModel):
    """Request payload for updating smart plug hardware statuses."""

    device_code: str = Field(..., min_length=1, max_length=64, examples=["SMART_PLUG_001"])
    relay_status: bool = Field(..., examples=[True])
    wifi_status: bool = Field(..., examples=[True])
    pzem_status: bool = Field(..., examples=[True])
    occurred_at: datetime | None = Field(default=None, examples=["2026-12-07T09:30:00Z"])

    @field_validator("device_code")
    @classmethod
    def strip_device_code(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("device_code must not be blank")
        return cleaned


class DeviceStatusResponse(BaseModel):
    """Response payload representing updated device statuses."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    device_code: str
    device_name: str
    relay_status: bool
    wifi_status: bool
    pzem_status: bool
    updated_at: datetime


class DeviceEventCreate(BaseModel):
    """Request payload for recording a device event with optional idempotency key."""

    device_id: int | None = Field(default=None, ge=1, examples=[1])
    device_code: str | None = Field(default=None, min_length=1, max_length=64, examples=["SMART_PLUG_001"])
    event_type: DeviceEventType = Field(..., examples=[DeviceEventType.RELAY_ON])
    description: str | None = Field(default=None, max_length=2000, examples=["Relay turned on via Telegram"])
    metadata: dict[str, Any] | None = Field(default=None, examples=[{"source": "telegram", "user_id": 12345}])
    occurred_at: datetime | None = Field(default=None, examples=["2026-12-07T09:30:00Z"])
    event_id: str | None = Field(default=None, min_length=1, max_length=128, examples=["tg-msg-987654"])

    @field_validator("device_code")
    @classmethod
    def strip_optional_device_code(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("device_code must not be blank")
        return cleaned

    @field_validator("event_id")
    @classmethod
    def strip_optional_event_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @model_validator(mode="after")
    def validate_device_identifier(self) -> "DeviceEventCreate":
        if self.device_id is None and self.device_code is None:
            raise ValueError("Either device_id or device_code must be provided")
        return self


class DeviceEventResponse(BaseModel):
    """Response payload representing a recorded or deduplicated device event."""

    id: int
    device_id: int
    device_code: str
    event_id: str | None
    event_type: str
    description: str | None
    metadata: dict[str, Any] | None
    occurred_at: datetime
    duplicate: bool = False
