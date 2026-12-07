import logging

from fastapi import status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models.device import Device
from app.models.device_event import DeviceEvent
from app.repositories.device import DeviceRepository
from app.schemas.device import (
    DeviceEventCreate,
    DeviceEventResponse,
    DeviceStatusResponse,
    DeviceStatusUpdate,
)
from app.utils.datetime import normalize_utc_naive

logger = logging.getLogger(__name__)


class DeviceService:
    """Business logic for smart plug status updates and device events."""

    @staticmethod
    def resolve_device(
        db: Session, *, device_id: int | None = None, device_code: str | None = None
    ) -> Device:
        """Resolve a device by device_id and/or device_code, raising 404 or 422 on mismatch."""
        device_by_id: Device | None = None
        device_by_code: Device | None = None

        if device_id is not None:
            device_by_id = DeviceRepository.get_by_id(db, device_id)
            if device_by_id is None:
                raise AppException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    message="Device not found",
                    detail=f"Device with id '{device_id}' does not exist.",
                )

        if device_code is not None:
            device_by_code = DeviceRepository.get_by_code(db, device_code)
            if device_by_code is None:
                raise AppException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    message="Device not found",
                    detail=f"Device '{device_code}' does not exist.",
                )

        if device_by_id is not None and device_by_code is not None:
            if device_by_id.id != device_by_code.id:
                raise AppException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    message="Device identifier mismatch",
                    detail="Provided device_id and device_code refer to different devices.",
                )
            return device_by_id

        if device_by_id is not None:
            return device_by_id
        if device_by_code is not None:
            return device_by_code

        raise AppException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            message="Missing device identifier",
            detail="Either device_id or device_code must be provided.",
        )

    @staticmethod
    def update_status(db: Session, payload: DeviceStatusUpdate) -> DeviceStatusResponse:
        """Update relay, Wi-Fi, and PZEM statuses for an existing device."""
        device = DeviceRepository.get_by_code(db, payload.device_code)
        if device is None:
            raise AppException(
                status_code=status.HTTP_404_NOT_FOUND,
                message="Device not found",
                detail=f"Device '{payload.device_code}' does not exist.",
            )

        updated_at = normalize_utc_naive(payload.occurred_at)
        updated_device = DeviceRepository.update_status(
            db,
            device,
            relay_status=payload.relay_status,
            wifi_status=payload.wifi_status,
            pzem_status=payload.pzem_status,
            updated_at=updated_at,
        )
        logger.info(
            "Updated status for device=%s (relay=%s, wifi=%s, pzem=%s)",
            updated_device.device_code,
            updated_device.relay_status,
            updated_device.wifi_status,
            updated_device.pzem_status,
        )
        return DeviceStatusResponse.model_validate(updated_device)

    @staticmethod
    def _to_event_response(
        event: DeviceEvent, device_code: str, *, duplicate: bool
    ) -> DeviceEventResponse:
        return DeviceEventResponse(
            id=event.id,
            device_id=event.device_id,
            device_code=device_code,
            event_id=event.event_id,
            event_type=event.event_type,
            description=event.description,
            metadata=event.event_metadata,
            occurred_at=event.occurred_at,
            duplicate=duplicate,
        )

    @classmethod
    def record_event(
        cls, db: Session, payload: DeviceEventCreate
    ) -> tuple[bool, DeviceEventResponse]:
        """Record a device event with idempotent deduplication via event_id.

        Returns:
            Tuple of (created, DeviceEventResponse).
        """
        device = cls.resolve_device(
            db, device_id=payload.device_id, device_code=payload.device_code
        )

        if payload.event_id is not None:
            existing = DeviceRepository.get_event_by_device_and_event_id(
                db, device.id, payload.event_id
            )
            if existing is not None:
                logger.info(
                    "Duplicate device event ignored: device=%s event_id=%s",
                    device.device_code,
                    payload.event_id,
                )
                return False, cls._to_event_response(
                    existing, device.device_code, duplicate=True
                )

        occurred_at = normalize_utc_naive(payload.occurred_at)
        try:
            event = DeviceRepository.create_event(
                db,
                device_id=device.id,
                event_id=payload.event_id,
                event_type=payload.event_type.value,
                description=payload.description,
                metadata=payload.metadata,
                occurred_at=occurred_at,
            )
        except IntegrityError:
            db.rollback()
            if payload.event_id is not None:
                existing = DeviceRepository.get_event_by_device_and_event_id(
                    db, device.id, payload.event_id
                )
                if existing is not None:
                    logger.info(
                        "Concurrent duplicate device event resolved: device=%s event_id=%s",
                        device.device_code,
                        payload.event_id,
                    )
                    return False, cls._to_event_response(
                        existing, device.device_code, duplicate=True
                    )
            raise

        logger.info(
            "Recorded device event id=%s for device=%s type=%s",
            event.id,
            device.device_code,
            event.event_type,
        )
        return True, cls._to_event_response(event, device.device_code, duplicate=False)
