from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Date,
    ForeignKey,
    Integer,
    Numeric,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.device import Device


class DailyStatistic(Base):
    """Stores daily aggregated energy, cost, and usage metrics per device."""

    __tablename__ = "daily_statistics"
    __table_args__ = (
        UniqueConstraint(
            "device_id",
            "statistic_date",
            name="uq_daily_statistics_device_id_statistic_date",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    device_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("devices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    statistic_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    total_energy: Mapped[Decimal] = mapped_column(
        Numeric(12, 4),
        nullable=False,
        server_default=text("0.0000"),
        default=Decimal("0.0000"),
    )
    total_cost: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
        server_default=text("0.00"),
        default=Decimal("0.00"),
    )
    max_power: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
        server_default=text("0.00"),
        default=Decimal("0.00"),
    )
    usage_seconds: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
        default=0,
    )
    activation_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
        default=0,
    )

    device: Mapped["Device"] = relationship(back_populates="daily_statistics")
