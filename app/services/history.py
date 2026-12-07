import math
from datetime import datetime

from sqlalchemy.orm import Session

from app.repositories.alert import AlertRepository
from app.repositories.device import DeviceRepository
from app.schemas.alert import AlertResponse
from app.schemas.common import PaginatedResponse
from app.schemas.device import DeviceEventResponse
from app.services.alert import AlertService
from app.utils.datetime import normalize_utc_naive


class HistoryService:
    """Business logic for querying paginated alert and device event history."""

    @staticmethod
    def get_alerts_history(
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
    ) -> PaginatedResponse[AlertResponse]:
        """Return paginated alert history sorted newest first."""
        normalized_from = normalize_utc_naive(from_date) if from_date is not None else None
        normalized_to = normalize_utc_naive(to_date) if to_date is not None else None

        rows, total = AlertRepository.list_alerts(
            db,
            device_id=device_id,
            device_code=device_code,
            alert_type=alert_type,
            severity=severity,
            from_date=normalized_from,
            to_date=normalized_to,
            page=page,
            page_size=page_size,
        )
        items = [
            AlertService.to_alert_response(alert, dev_code, duplicate=False)
            for alert, dev_code in rows
        ]
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        return PaginatedResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    @staticmethod
    def get_events_history(
        db: Session,
        *,
        device_id: int | None = None,
        device_code: str | None = None,
        event_type: str | None = None,
        from_date: datetime | None = None,
        to_date: datetime | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResponse[DeviceEventResponse]:
        """Return paginated device event history sorted newest first."""
        normalized_from = normalize_utc_naive(from_date) if from_date is not None else None
        normalized_to = normalize_utc_naive(to_date) if to_date is not None else None

        rows, total = DeviceRepository.list_events(
            db,
            device_id=device_id,
            device_code=device_code,
            event_type=event_type,
            from_date=normalized_from,
            to_date=normalized_to,
            page=page,
            page_size=page_size,
        )
        items = [
            DeviceEventResponse(
                id=event.id,
                device_id=event.device_id,
                device_code=dev_code,
                event_id=event.event_id,
                event_type=event.event_type,
                description=event.description,
                metadata=event.event_metadata,
                occurred_at=event.occurred_at,
                duplicate=False,
            )
            for event, dev_code in rows
        ]
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        return PaginatedResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )
