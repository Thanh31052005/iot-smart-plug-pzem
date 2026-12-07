from datetime import datetime, time
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class DayOfWeek(str, Enum):
    """Valid days of the week for smart plug schedules."""

    MON = "MON"
    TUE = "TUE"
    WED = "WED"
    THU = "THU"
    FRI = "FRI"
    SAT = "SAT"
    SUN = "SUN"


class ScheduleBase(BaseModel):
    """Shared schedule fields and validation rules."""

    schedule_name: str = Field(..., min_length=1, max_length=120, examples=["Night Lamp"])
    start_time: time = Field(..., examples=["22:00:00"])
    end_time: time = Field(..., examples=["06:00:00"])
    days_of_week: list[DayOfWeek] = Field(..., min_length=1, examples=[["MON", "TUE", "WED", "THU", "FRI"]])
    is_enabled: bool = Field(default=True, examples=[True])

    @field_validator("schedule_name")
    @classmethod
    def strip_schedule_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("schedule_name must not be blank")
        return cleaned

    @field_validator("days_of_week")
    @classmethod
    def deduplicate_days(cls, value: list[DayOfWeek]) -> list[DayOfWeek]:
        if not value:
            raise ValueError("days_of_week must contain at least one day")
        seen: set[DayOfWeek] = set()
        unique_days: list[DayOfWeek] = []
        for day in value:
            if day not in seen:
                seen.add(day)
                unique_days.append(day)
        return unique_days

    @model_validator(mode="after")
    def validate_time_window(self) -> "ScheduleBase":
        # Overnight schedules (start_time > end_time) are valid; equal start and end times are not.
        if self.start_time == self.end_time:
            raise ValueError("start_time and end_time must not be equal")
        return self


class ScheduleCreate(ScheduleBase):
    """Request payload for creating a schedule."""

    device_id: int = Field(..., ge=1, examples=[1])


class ScheduleUpdate(ScheduleBase):
    """Request payload for updating an existing schedule."""

    device_id: int | None = Field(default=None, ge=1, examples=[1])


class ScheduleToggle(BaseModel):
    """Optional request payload for explicitly setting or toggling schedule state."""

    is_enabled: bool | None = Field(default=None, examples=[False])


class ScheduleResponse(BaseModel):
    """Response payload representing a persisted schedule."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    device_id: int
    device_code: str
    schedule_name: str
    start_time: time
    end_time: time
    days_of_week: list[str]
    is_enabled: bool
    is_overnight: bool
    created_at: datetime
    updated_at: datetime
