import logging

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.alert_history import AlertHistory
from app.repositories.alert import AlertRepository
from app.schemas.alert import AlertCreate, AlertResponse
from app.services.device import DeviceService
from app.utils.datetime import normalize_utc_naive

logger = logging.getLogger(__name__)


class AlertService:
    """Business logic for recording IoT smart plug alerts."""

    @staticmethod
    def to_alert_response(
        alert: AlertHistory, device_code: str, *, duplicate: bool = False
    ) -> AlertResponse:
        """Map an AlertHistory ORM model to AlertResponse schema."""
        return AlertResponse(
            id=alert.id,
            device_id=alert.device_id,
            device_code=device_code,
            event_id=alert.event_id,
            alert_type=alert.alert_type,
            severity=alert.severity,
            message=alert.message,
            value=alert.value,
            threshold=alert.threshold,
            occurred_at=alert.occurred_at,
            acknowledged=alert.acknowledged,
            duplicate=duplicate,
        )

    @classmethod
    def record_alert(
        cls, db: Session, payload: AlertCreate
    ) -> tuple[bool, AlertResponse]:
        """Record an alert with idempotent deduplication via (device_id, event_id)."""
        device = DeviceService.resolve_device(
            db, device_id=payload.device_id, device_code=payload.device_code
        )

        existing = AlertRepository.get_by_device_and_event_id(
            db, device.id, payload.event_id
        )
        if existing is not None:
            logger.info(
                "Duplicate alert ignored: device=%s event_id=%s",
                device.device_code,
                payload.event_id,
            )
            return False, cls.to_alert_response(
                existing, device.device_code, duplicate=True
            )

        occurred_at = normalize_utc_naive(payload.occurred_at)
        try:
            alert = AlertRepository.create_alert(
                db,
                device_id=device.id,
                event_id=payload.event_id,
                alert_type=payload.alert_type.value,
                severity=payload.severity.value,
                message=payload.message,
                value=payload.value,
                threshold=payload.threshold,
                occurred_at=occurred_at,
            )
        except IntegrityError:
            db.rollback()
            existing = AlertRepository.get_by_device_and_event_id(
                db, device.id, payload.event_id
            )
            if existing is not None:
                logger.info(
                    "Concurrent duplicate alert resolved: device=%s event_id=%s",
                    device.device_code,
                    payload.event_id,
                )
                return False, cls.to_alert_response(
                    existing, device.device_code, duplicate=True
                )
            raise

        logger.info(
            "Recorded alert id=%s for device=%s type=%s severity=%s",
            alert.id,
            device.device_code,
            alert.alert_type,
            alert.severity,
        )
        return True, cls.to_alert_response(alert, device.device_code, duplicate=False)
