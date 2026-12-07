from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, Numeric, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.device import Device


class PowerReading(Base):
    """Stores electrical telemetry readings from a smart plug."""

    __tablename__ = "power_readings"
    __table_args__ = (
        Index("ix_power_readings_device_id_recorded_at", "device_id", "recorded_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    device_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("devices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    voltage: Mapped[Decimal] = mapped_column(Numeric(7, 2), nullable=False)
    current: Mapped[Decimal] = mapped_column(Numeric(8, 3), nullable=False)
    power: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    energy: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), index=True
    )

    device: Mapped["Device"] = relationship(back_populates="power_readings")
