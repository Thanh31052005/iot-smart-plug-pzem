from datetime import datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.power_reading import PowerReading


class TelemetryRepository:
    """Data access layer for electrical telemetry readings."""

    @staticmethod
    def create_reading(
        db: Session,
        *,
        device_id: int,
        voltage: Decimal,
        current: Decimal,
        power: Decimal,
        energy: Decimal,
        recorded_at: datetime,
    ) -> PowerReading:
        """Insert a new PZEM power reading record."""
        reading = PowerReading(
            device_id=device_id,
            voltage=voltage,
            current=current,
            power=power,
            energy=energy,
            recorded_at=recorded_at,
        )
        db.add(reading)
        db.commit()
        db.refresh(reading)
        return reading
