from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Boolean, DateTime, String, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.alert_history import AlertHistory
    from app.models.daily_statistic import DailyStatistic
    from app.models.device_event import DeviceEvent
    from app.models.device_session import DeviceSession
    from app.models.device_setting import DeviceSetting
    from app.models.power_reading import PowerReading
    from app.models.schedule import Schedule


class Device(Base):
    """Represents a smart plug IoT device."""

    __tablename__ = "devices"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    device_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    device_name: Mapped[str] = mapped_column(String(120), nullable=False)
    relay_status: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("0"), default=False
    )
    wifi_status: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("0"), default=False
    )
    pzem_status: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("0"), default=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )

    settings: Mapped["DeviceSetting | None"] = relationship(
        back_populates="device", uselist=False, cascade="all, delete-orphan"
    )
    power_readings: Mapped[list["PowerReading"]] = relationship(
        back_populates="device", cascade="all, delete-orphan"
    )
    schedules: Mapped[list["Schedule"]] = relationship(
        back_populates="device", cascade="all, delete-orphan"
    )
    sessions: Mapped[list["DeviceSession"]] = relationship(
        back_populates="device", cascade="all, delete-orphan"
    )
    events: Mapped[list["DeviceEvent"]] = relationship(
        back_populates="device", cascade="all, delete-orphan"
    )
    alerts: Mapped[list["AlertHistory"]] = relationship(
        back_populates="device", cascade="all, delete-orphan"
    )
    daily_statistics: Mapped[list["DailyStatistic"]] = relationship(
        back_populates="device", cascade="all, delete-orphan"
    )
