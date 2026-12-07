import logging

from fastapi import status
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models.schedule import Schedule
from app.repositories.schedule import ScheduleRepository
from app.schemas.schedule import (
    ScheduleCreate,
    ScheduleResponse,
    ScheduleToggle,
    ScheduleUpdate,
)
from app.services.device import DeviceService

logger = logging.getLogger(__name__)


class ScheduleService:
    """Business logic for managing smart plug schedules (storage only)."""

    @staticmethod
    def _to_response(schedule: Schedule, device_code: str) -> ScheduleResponse:
        return ScheduleResponse(
            id=schedule.id,
            device_id=schedule.device_id,
            device_code=device_code,
            schedule_name=schedule.schedule_name,
            start_time=schedule.start_time,
            end_time=schedule.end_time,
            days_of_week=list(schedule.days_of_week),
            is_enabled=schedule.is_enabled,
            is_overnight=schedule.start_time > schedule.end_time,
            created_at=schedule.created_at,
            updated_at=schedule.updated_at,
        )

    @classmethod
    def list_schedules(
        cls,
        db: Session,
        *,
        device_id: int | None = None,
        device_code: str | None = None,
        is_enabled: bool | None = None,
    ) -> list[ScheduleResponse]:
        """List schedules with optional device and enabled-state filters."""
        rows = ScheduleRepository.list_schedules(
            db,
            device_id=device_id,
            device_code=device_code,
            is_enabled=is_enabled,
        )
        return [cls._to_response(schedule, dev_code) for schedule, dev_code in rows]

    @classmethod
    def create_schedule(
        cls, db: Session, payload: ScheduleCreate
    ) -> ScheduleResponse:
        """Validate device existence and create a new schedule."""
        device = DeviceService.resolve_device(db, device_id=payload.device_id)
        schedule = ScheduleRepository.create_schedule(
            db,
            device_id=device.id,
            schedule_name=payload.schedule_name,
            start_time=payload.start_time,
            end_time=payload.end_time,
            days_of_week=[day.value for day in payload.days_of_week],
            is_enabled=payload.is_enabled,
        )
        logger.info(
            "Created schedule id=%s name='%s' for device=%s",
            schedule.id,
            schedule.schedule_name,
            device.device_code,
        )
        return cls._to_response(schedule, device.device_code)

    @classmethod
    def get_schedule(cls, db: Session, schedule_id: int) -> ScheduleResponse:
        """Retrieve a single schedule by ID."""
        row = ScheduleRepository.get_by_id_with_device_code(db, schedule_id)
        if row is None:
            raise AppException(
                status_code=status.HTTP_404_NOT_FOUND,
                message="Schedule not found",
                detail=f"Schedule with id '{schedule_id}' does not exist.",
            )
        schedule, device_code = row
        return cls._to_response(schedule, device_code)

    @classmethod
    def update_schedule(
        cls, db: Session, schedule_id: int, payload: ScheduleUpdate
    ) -> ScheduleResponse:
        """Update an existing schedule by ID."""
        row = ScheduleRepository.get_by_id_with_device_code(db, schedule_id)
        if row is None:
            raise AppException(
                status_code=status.HTTP_404_NOT_FOUND,
                message="Schedule not found",
                detail=f"Schedule with id '{schedule_id}' does not exist.",
            )
        schedule, device_code = row

        target_device_id = schedule.device_id
        if payload.device_id is not None and payload.device_id != schedule.device_id:
            target_device = DeviceService.resolve_device(db, device_id=payload.device_id)
            target_device_id = target_device.id
            device_code = target_device.device_code

        updated = ScheduleRepository.update_schedule(
            db,
            schedule,
            device_id=target_device_id,
            schedule_name=payload.schedule_name,
            start_time=payload.start_time,
            end_time=payload.end_time,
            days_of_week=[day.value for day in payload.days_of_week],
            is_enabled=payload.is_enabled,
        )
        logger.info("Updated schedule id=%s", updated.id)
        return cls._to_response(updated, device_code)

    @classmethod
    def toggle_schedule(
        cls, db: Session, schedule_id: int, payload: ScheduleToggle | None = None
    ) -> ScheduleResponse:
        """Toggle or explicitly set a schedule's is_enabled status."""
        row = ScheduleRepository.get_by_id_with_device_code(db, schedule_id)
        if row is None:
            raise AppException(
                status_code=status.HTTP_404_NOT_FOUND,
                message="Schedule not found",
                detail=f"Schedule with id '{schedule_id}' does not exist.",
            )
        schedule, device_code = row

        next_state = (
            payload.is_enabled
            if payload is not None and payload.is_enabled is not None
            else not schedule.is_enabled
        )
        updated = ScheduleRepository.set_enabled(db, schedule, next_state)
        logger.info("Toggled schedule id=%s to is_enabled=%s", updated.id, updated.is_enabled)
        return cls._to_response(updated, device_code)

    @staticmethod
    def delete_schedule(db: Session, schedule_id: int) -> int:
        """Delete a schedule by ID."""
        row = ScheduleRepository.get_by_id_with_device_code(db, schedule_id)
        if row is None:
            raise AppException(
                status_code=status.HTTP_404_NOT_FOUND,
                message="Schedule not found",
                detail=f"Schedule with id '{schedule_id}' does not exist.",
            )
        schedule, _device_code = row
        ScheduleRepository.delete_schedule(db, schedule)
        logger.info("Deleted schedule id=%s", schedule_id)
        return schedule_id
