import logging

from fastapi import status
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.repositories.device import DeviceRepository
from app.repositories.telemetry import TelemetryRepository
from app.schemas.telemetry import PowerReadingCreate, PowerReadingResponse
from app.utils.datetime import normalize_utc_naive

logger = logging.getLogger(__name__)


class TelemetryService:
    """Business logic for ingesting electrical telemetry readings."""

    @staticmethod
    def record_reading(db: Session, payload: PowerReadingCreate) -> PowerReadingResponse:
        """Validate device existence and persist a PZEM reading."""
        device = DeviceRepository.get_by_code(db, payload.device_code)
        if device is None:
            raise AppException(
                status_code=status.HTTP_404_NOT_FOUND,
                message="Device not found",
                detail=f"Device '{payload.device_code}' does not exist.",
            )

        recorded_at = normalize_utc_naive(payload.recorded_at)
        reading = TelemetryRepository.create_reading(
            db,
            device_id=device.id,
            voltage=payload.voltage,
            current=payload.current,
            power=payload.power,
            energy=payload.energy,
            recorded_at=recorded_at,
        )
        logger.info(
            "Recorded power reading id=%s for device=%s (P=%sW, E=%skWh)",
            reading.id,
            device.device_code,
            reading.power,
            reading.energy,
        )
        return PowerReadingResponse(
            id=reading.id,
            device_id=reading.device_id,
            device_code=device.device_code,
            voltage=reading.voltage,
            current=reading.current,
            power=reading.power,
            energy=reading.energy,
            recorded_at=reading.recorded_at,
        )
