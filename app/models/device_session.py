from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, Integer, Numeric, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.device import Device


class DeviceSession(Base):
    """Tracks continuous relay-on usage sessions for a smart plug."""

    __tablename__ = "device_sessions"
    __table_args__ = (
        Index("ix_device_sessions_device_id_started_at", "device_id", "started_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    device_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("devices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    started_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    start_energy: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    end_energy: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    consumed_energy: Mapped[Decimal] = mapped_column(
        Numeric(12, 4),
        nullable=False,
        server_default=text("0.0000"),
        default=Decimal("0.0000"),
    )
    duration_seconds: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
        default=0,
    )

    device: Mapped["Device"] = relationship(back_populates="sessions")
