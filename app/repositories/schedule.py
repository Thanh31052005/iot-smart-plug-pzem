from datetime import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.device import Device
from app.models.schedule import Schedule


class ScheduleRepository:
    """Data access layer for smart plug schedules."""

    @staticmethod
    def list_schedules(
        db: Session,
        *,
        device_id: int | None = None,
        device_code: str | None = None,
        is_enabled: bool | None = None,
    ) -> list[tuple[Schedule, str]]:
        """List schedules with optional filters, ordered by id ascending."""
        filters = []
        if device_id is not None:
            filters.append(Schedule.device_id == device_id)
        if device_code is not None:
            filters.append(Device.device_code == device_code)
        if is_enabled is not None:
            filters.append(Schedule.is_enabled == is_enabled)

        stmt = (
            select(Schedule, Device.device_code)
            .join(Device, Schedule.device_id == Device.id)
            .where(*filters)
            .order_by(Schedule.id.asc())
        )
        rows = list(db.execute(stmt).all())
        return [(row[0], row[1]) for row in rows]

    @staticmethod
    def get_by_id_with_device_code(
        db: Session, schedule_id: int
    ) -> tuple[Schedule, str] | None:
        """Fetch a schedule by id along with its device_code."""
        stmt = (
            select(Schedule, Device.device_code)
            .join(Device, Schedule.device_id == Device.id)
            .where(Schedule.id == schedule_id)
        )
        row = db.execute(stmt).first()
        if row is None:
            return None
        return row[0], row[1]

    @staticmethod
    def create_schedule(
        db: Session,
        *,
        device_id: int,
        schedule_name: str,
        start_time: time,
        end_time: time,
        days_of_week: list[str],
        is_enabled: bool,
    ) -> Schedule:
        """Insert a new schedule."""
        schedule = Schedule(
            device_id=device_id,
            schedule_name=schedule_name,
            start_time=start_time,
            end_time=end_time,
            days_of_week=days_of_week,
            is_enabled=is_enabled,
        )
        db.add(schedule)
        db.commit()
        db.refresh(schedule)
        return schedule

    @staticmethod
    def update_schedule(
        db: Session,
        schedule: Schedule,
        *,
        device_id: int,
        schedule_name: str,
        start_time: time,
        end_time: time,
        days_of_week: list[str],
        is_enabled: bool,
    ) -> Schedule:
        """Update fields on an existing schedule."""
        schedule.device_id = device_id
        schedule.schedule_name = schedule_name
        schedule.start_time = start_time
        schedule.end_time = end_time
        schedule.days_of_week = days_of_week
        schedule.is_enabled = is_enabled
        db.add(schedule)
        db.commit()
        db.refresh(schedule)
        return schedule

    @staticmethod
    def set_enabled(db: Session, schedule: Schedule, is_enabled: bool) -> Schedule:
        """Update is_enabled flag on a schedule."""
        schedule.is_enabled = is_enabled
        db.add(schedule)
        db.commit()
        db.refresh(schedule)
        return schedule

    @staticmethod
    def delete_schedule(db: Session, schedule: Schedule) -> None:
        """Delete a schedule record."""
        db.delete(schedule)
        db.commit()
