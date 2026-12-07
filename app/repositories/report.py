from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.models.daily_statistic import DailyStatistic
from app.models.device_event import DeviceEvent
from app.models.device_session import DeviceSession
from app.models.power_reading import PowerReading


class ReportRepository:
    """Data access layer for telemetry, sessions, events, and daily_statistics."""

    @staticmethod
    def get_latest_reading(db: Session, device_id: int) -> PowerReading | None:
        """Return the most recent power reading for a device."""
        stmt = (
            select(PowerReading)
            .where(PowerReading.device_id == device_id)
            .order_by(PowerReading.recorded_at.desc(), PowerReading.id.desc())
            .limit(1)
        )
        return db.scalar(stmt)

    @staticmethod
    def get_reading_before(
        db: Session, device_id: int, utc_before: datetime
    ) -> PowerReading | None:
        """Return the latest reading strictly before a given UTC timestamp."""
        stmt = (
            select(PowerReading)
            .where(
                PowerReading.device_id == device_id,
                PowerReading.recorded_at < utc_before,
            )
            .order_by(PowerReading.recorded_at.desc(), PowerReading.id.desc())
            .limit(1)
        )
        return db.scalar(stmt)

    @staticmethod
    def list_readings_in_range(
        db: Session,
        device_id: int,
        utc_start: datetime,
        utc_end_exclusive: datetime,
    ) -> list[PowerReading]:
        """Return all power readings in [utc_start, utc_end_exclusive) ordered chronologically."""
        stmt = (
            select(PowerReading)
            .where(
                PowerReading.device_id == device_id,
                PowerReading.recorded_at >= utc_start,
                PowerReading.recorded_at < utc_end_exclusive,
            )
            .order_by(PowerReading.recorded_at.asc(), PowerReading.id.asc())
        )
        return list(db.scalars(stmt).all())

    @staticmethod
    def list_sessions_overlapping_range(
        db: Session,
        device_id: int,
        utc_start: datetime,
        utc_end_exclusive: datetime,
    ) -> list[DeviceSession]:
        """Return device sessions overlapping [utc_start, utc_end_exclusive)."""
        stmt = (
            select(DeviceSession)
            .where(
                DeviceSession.device_id == device_id,
                DeviceSession.started_at < utc_end_exclusive,
                or_(
                    DeviceSession.ended_at.is_(None),
                    DeviceSession.ended_at > utc_start,
                ),
            )
            .order_by(DeviceSession.started_at.asc(), DeviceSession.id.asc())
        )
        return list(db.scalars(stmt).all())

    @staticmethod
    def list_relay_on_events_in_range(
        db: Session,
        device_id: int,
        utc_start: datetime,
        utc_end_exclusive: datetime,
    ) -> list[DeviceEvent]:
        """Return RELAY_ON events in [utc_start, utc_end_exclusive)."""
        stmt = (
            select(DeviceEvent)
            .where(
                and_(
                    DeviceEvent.device_id == device_id,
                    DeviceEvent.event_type == "RELAY_ON",
                    DeviceEvent.occurred_at >= utc_start,
                    DeviceEvent.occurred_at < utc_end_exclusive,
                )
            )
            .order_by(DeviceEvent.occurred_at.asc(), DeviceEvent.id.asc())
        )
        return list(db.scalars(stmt).all())

    @staticmethod
    def upsert_daily_statistic(
        db: Session,
        *,
        device_id: int,
        statistic_date: date,
        total_energy: Decimal,
        total_cost: Decimal,
        max_power: Decimal,
        usage_seconds: int,
        activation_count: int,
    ) -> DailyStatistic:
        """Idempotently store or overwrite daily aggregated metrics for a device and date."""
        stmt = select(DailyStatistic).where(
            DailyStatistic.device_id == device_id,
            DailyStatistic.statistic_date == statistic_date,
        )
        stat = db.scalar(stmt)
        if stat is None:
            stat = DailyStatistic(
                device_id=device_id,
                statistic_date=statistic_date,
                total_energy=total_energy,
                total_cost=total_cost,
                max_power=max_power,
                usage_seconds=usage_seconds,
                activation_count=activation_count,
            )
            db.add(stat)
        else:
            stat.total_energy = total_energy
            stat.total_cost = total_cost
            stat.max_power = max_power
            stat.usage_seconds = usage_seconds
            stat.activation_count = activation_count
            db.add(stat)

        db.commit()
        db.refresh(stat)
        return stat
