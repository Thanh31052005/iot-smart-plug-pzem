from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.device import Device
from app.models.device_event import DeviceEvent


class DeviceRepository:
    """Data access layer for devices and device events."""

    @staticmethod
    def get_by_id(db: Session, device_id: int) -> Device | None:
        """Fetch a device by its primary key id."""
        stmt = select(Device).where(Device.id == device_id)
        return db.scalar(stmt)

    @staticmethod
    def get_by_code(db: Session, device_code: str) -> Device | None:
        """Fetch a device by its unique device_code."""
        stmt = select(Device).where(Device.device_code == device_code)
        return db.scalar(stmt)

    @staticmethod
    def update_status(
        db: Session,
        device: Device,
        *,
        relay_status: bool,
        wifi_status: bool,
        pzem_status: bool,
        updated_at: datetime,
    ) -> Device:
        """Update hardware status flags on a device and persist changes."""
        device.relay_status = relay_status
        device.wifi_status = wifi_status
        device.pzem_status = pzem_status
        device.updated_at = updated_at
        db.add(device)
        db.commit()
        db.refresh(device)
        return device

    @staticmethod
    def get_event_by_device_and_event_id(
        db: Session, device_id: int, event_id: str
    ) -> DeviceEvent | None:
        """Find an existing device event by (device_id, event_id) for deduplication."""
        stmt = select(DeviceEvent).where(
            DeviceEvent.device_id == device_id,
            DeviceEvent.event_id == event_id,
        )
        return db.scalar(stmt)

    @staticmethod
    def create_event(
        db: Session,
        *,
        device_id: int,
        event_id: str | None,
        event_type: str,
        description: str | None,
        metadata: dict[str, Any] | None,
        occurred_at: datetime,
    ) -> DeviceEvent:
        """Insert a new device event record."""
        event = DeviceEvent(
            device_id=device_id,
            event_id=event_id,
            event_type=event_type,
            description=description,
            event_metadata=metadata,
            occurred_at=occurred_at,
        )
        db.add(event)
        db.commit()
        db.refresh(event)
        return event

    @staticmethod
    def list_events(
        db: Session,
        *,
        device_id: int | None = None,
        device_code: str | None = None,
        event_type: str | None = None,
        from_date: datetime | None = None,
        to_date: datetime | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[tuple[DeviceEvent, str]], int]:
        """Query paginated device events ordered newest first."""
        filters = []
        if device_id is not None:
            filters.append(DeviceEvent.device_id == device_id)
        if device_code is not None:
            filters.append(Device.device_code == device_code)
        if event_type is not None:
            filters.append(DeviceEvent.event_type == event_type)
        if from_date is not None:
            filters.append(DeviceEvent.occurred_at >= from_date)
        if to_date is not None:
            filters.append(DeviceEvent.occurred_at <= to_date)

        count_stmt = (
            select(func.count(DeviceEvent.id))
            .select_from(DeviceEvent)
            .join(Device, DeviceEvent.device_id == Device.id)
            .where(*filters)
        )
        total = int(db.scalar(count_stmt) or 0)

        offset = (page - 1) * page_size
        data_stmt = (
            select(DeviceEvent, Device.device_code)
            .join(Device, DeviceEvent.device_id == Device.id)
            .where(*filters)
            .order_by(DeviceEvent.occurred_at.desc(), DeviceEvent.id.desc())
            .offset(offset)
            .limit(page_size)
        )
        rows = list(db.execute(data_stmt).all())
        return [(row[0], row[1]) for row in rows], total
