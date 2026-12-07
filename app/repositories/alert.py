from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.alert_history import AlertHistory
from app.models.device import Device


class AlertRepository:
    """Data access layer for alert_history records."""

    @staticmethod
    def get_by_device_and_event_id(
        db: Session, device_id: int, event_id: str
    ) -> AlertHistory | None:
        """Find an existing alert by (device_id, event_id) for deduplication."""
        stmt = select(AlertHistory).where(
            AlertHistory.device_id == device_id,
            AlertHistory.event_id == event_id,
        )
        return db.scalar(stmt)

    @staticmethod
    def create_alert(
        db: Session,
        *,
        device_id: int,
        event_id: str | None,
        alert_type: str,
        severity: str,
        message: str,
        value: Decimal | None,
        threshold: Decimal | None,
        occurred_at: datetime,
    ) -> AlertHistory:
        """Insert a new alert record."""
        alert = AlertHistory(
            device_id=device_id,
            event_id=event_id,
            alert_type=alert_type,
            severity=severity,
            message=message,
            value=value,
            threshold=threshold,
            occurred_at=occurred_at,
        )
        db.add(alert)
        db.commit()
        db.refresh(alert)
        return alert

    @staticmethod
    def list_alerts(
        db: Session,
        *,
        device_id: int | None = None,
        device_code: str | None = None,
        alert_type: str | None = None,
        severity: str | None = None,
        from_date: datetime | None = None,
        to_date: datetime | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[tuple[AlertHistory, str]], int]:
        """Query paginated alert history records ordered newest first."""
        filters = []
        if device_id is not None:
            filters.append(AlertHistory.device_id == device_id)
        if device_code is not None:
            filters.append(Device.device_code == device_code)
        if alert_type is not None:
            filters.append(AlertHistory.alert_type == alert_type)
        if severity is not None:
            filters.append(AlertHistory.severity == severity)
        if from_date is not None:
            filters.append(AlertHistory.occurred_at >= from_date)
        if to_date is not None:
            filters.append(AlertHistory.occurred_at <= to_date)

        count_stmt = (
            select(func.count(AlertHistory.id))
            .select_from(AlertHistory)
            .join(Device, AlertHistory.device_id == Device.id)
            .where(*filters)
        )
        total = int(db.scalar(count_stmt) or 0)

        offset = (page - 1) * page_size
        data_stmt = (
            select(AlertHistory, Device.device_code)
            .join(Device, AlertHistory.device_id == Device.id)
            .where(*filters)
            .order_by(AlertHistory.occurred_at.desc(), AlertHistory.id.desc())
            .offset(offset)
            .limit(page_size)
        )
        rows = list(db.execute(data_stmt).all())
        return [(row[0], row[1]) for row in rows], total
