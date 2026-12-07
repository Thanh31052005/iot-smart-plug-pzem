"""Database seeder for the IoT Smart Plug project.

Provides idempotent seeding, inspection, and targeted cleanup for sample data
in development and testing environments only.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import random
import sys
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models.alert_history import AlertHistory
from app.models.daily_statistic import DailyStatistic
from app.models.device import Device
from app.models.device_event import DeviceEvent
from app.models.device_session import DeviceSession
from app.models.device_setting import DeviceSetting
from app.models.power_reading import PowerReading
from app.models.schedule import Schedule
from app.schemas.alert import AlertSeverity, AlertType
from app.schemas.device import DeviceEventType
from app.services.report import ReportService
from app.utils.datetime import (
    VN_TIMEZONE,
    utc_naive_to_vn_date,
    vn_date_range_to_utc_naive,
    vn_now_utc_naive,
)

DEFAULT_SAMPLE_DEVICE_CODE = "SMART_PLUG_001"
DEFAULT_SAMPLE_DEVICE_NAME = "Ổ cắm điện thông minh phòng làm việc"

MAX_POWER_WATTS = Decimal("2000.00")
DAILY_BUDGET_VND = Decimal("20000.00")
ELECTRICITY_PRICE_VND = Decimal("2500.00")
CONTINUOUS_ALERT_MINUTES = 15

ZERO_ENERGY = Decimal("0.0000")
ZERO_POWER = Decimal("0.00")
ZERO_MONEY = Decimal("0.00")


@dataclass(frozen=True)
class PlannedSession:
    """Internal representation of a planned usage session in local VN time."""

    start_vn: datetime
    end_vn: datetime
    base_power_w: float
    outside_schedule: bool = False
    power_spike_w: float | None = None


def _to_utc_naive(dt_vn: datetime) -> datetime:
    """Convert an Asia/Ho_Chi_Minh datetime to naive UTC."""
    if dt_vn.tzinfo is None:
        dt_vn = dt_vn.replace(tzinfo=VN_TIMEZONE)
    return dt_vn.astimezone(timezone.utc).replace(tzinfo=None)


def _ensure_non_production() -> None:
    """Refuse to run seeder commands in production environments."""
    settings = get_settings()
    if settings.APP_ENV.strip().lower() == "production":
        raise RuntimeError(
            "Seeder is disabled when APP_ENV=production. "
            "Only run in development or testing environments."
        )


def _floor_to_30_minutes(dt_vn: datetime) -> datetime:
    """Floor a local datetime to the nearest 30-minute boundary."""
    minute = 30 if dt_vn.minute >= 30 else 0
    return dt_vn.replace(minute=minute, second=0, microsecond=0)


def _build_planned_sessions(
    start_date_vn: date,
    today_vn: date,
    now_vn_grid: datetime,
    rng: random.Random,
) -> list[PlannedSession]:
    """Generate 35-45 realistic short and long sessions across 30 days."""
    sessions: list[PlannedSession] = []
    total_days = (today_vn - start_date_vn).days + 1

    # Pick specific days for special test scenarios:
    # - Days with power > 2000W spikes (for POWER_EXCEEDED alerts)
    # - Days with heavy usage > 8 kWh (for DAILY_BUDGET_EXCEEDED alerts)
    # - Days with outside-schedule sessions (for OUTSIDE_SCHEDULE events/alerts)
    spike_days = {4, 14, 23}
    heavy_budget_days = {7, 19}
    outside_schedule_days = {3, 11, 20, 26}

    for day_offset in range(total_days):
        current_day = start_date_vn + timedelta(days=day_offset)
        is_today = current_day == today_vn

        # Morning session (07:00 - 09:00 window) on roughly every other day
        if day_offset % 2 == 0 or day_offset in heavy_budget_days:
            dur_slots = rng.choice([1, 2, 3, 4])  # 30m, 60m, 90m, 120m
            start_slot = rng.choice([0, 1])  # 07:00 or 07:30
            s_start = datetime.combine(current_day, time(7, 0), tzinfo=VN_TIMEZONE) + timedelta(
                minutes=30 * start_slot
            )
            s_end = s_start + timedelta(minutes=30 * dur_slots)
            if not is_today or s_end <= now_vn_grid:
                sessions.append(
                    PlannedSession(
                        start_vn=s_start,
                        end_vn=s_end,
                        base_power_w=rng.uniform(350.0, 950.0),
                    )
                )

        # Afternoon or Evening session
        if day_offset in heavy_budget_days:
            # Long high-load afternoon + evening sessions to exceed 20,000 VND (> 8.0 kWh)
            aft_start = datetime.combine(current_day, time(13, 0), tzinfo=VN_TIMEZONE)
            aft_end = datetime.combine(current_day, time(17, 0), tzinfo=VN_TIMEZONE)
            eve_start = datetime.combine(current_day, time(19, 0), tzinfo=VN_TIMEZONE)
            eve_end = datetime.combine(current_day, time(22, 30), tzinfo=VN_TIMEZONE)
            if not is_today or aft_end <= now_vn_grid:
                sessions.append(
                    PlannedSession(
                        start_vn=aft_start,
                        end_vn=aft_end,
                        base_power_w=1350.0,
                    )
                )
            if not is_today or eve_end <= now_vn_grid:
                sessions.append(
                    PlannedSession(
                        start_vn=eve_start,
                        end_vn=eve_end,
                        base_power_w=1250.0,
                    )
                )
        else:
            # Regular afternoon or evening session
            use_evening = (day_offset % 2 == 0) or is_today
            if use_evening:
                base_hour = 19
                dur_slots = rng.choice([2, 3, 4, 5, 6])  # 1h to 3h
            else:
                base_hour = 13
                dur_slots = rng.choice([1, 2, 4, 6])  # 30m to 3h

            s_start = datetime.combine(current_day, time(base_hour, 0), tzinfo=VN_TIMEZONE) + timedelta(
                minutes=30 * rng.choice([0, 1])
            )
            s_end = s_start + timedelta(minutes=30 * dur_slots)
            if is_today and s_end > now_vn_grid:
                # Fallback to an earlier completed session today so today always has data
                s_start = max(
                    datetime.combine(current_day, time(0, 30), tzinfo=VN_TIMEZONE),
                    now_vn_grid - timedelta(minutes=60),
                )
                s_end = now_vn_grid

            if s_end > s_start and (not is_today or s_end <= now_vn_grid):
                spike_w = rng.uniform(2120.0, 2380.0) if day_offset in spike_days else None
                sessions.append(
                    PlannedSession(
                        start_vn=s_start,
                        end_vn=s_end,
                        base_power_w=rng.uniform(280.0, 1150.0),
                        power_spike_w=spike_w,
                    )
                )

        # Outside-schedule late-night / midday sessions
        if day_offset in outside_schedule_days:
            out_start = datetime.combine(current_day, time(11, 0), tzinfo=VN_TIMEZONE)
            out_end = datetime.combine(current_day, time(11, 30), tzinfo=VN_TIMEZONE)
            if not is_today or out_end <= now_vn_grid:
                sessions.append(
                    PlannedSession(
                        start_vn=out_start,
                        end_vn=out_end,
                        base_power_w=rng.uniform(420.0, 780.0),
                        outside_schedule=True,
                    )
                )

    sessions.sort(key=lambda item: item.start_vn)
    return sessions


def _upsert_device(db: Session, device_code: str, device_name: str) -> Device:
    """Create or update the sample smart plug device."""
    device = db.scalar(select(Device).where(Device.device_code == device_code))
    if device is None:
        device = Device(
            device_code=device_code,
            device_name=device_name,
            relay_status=True,
            wifi_status=True,
            pzem_status=True,
        )
        db.add(device)
        db.flush()
    else:
        device.device_name = device_name
        device.relay_status = True
        device.wifi_status = True
        device.pzem_status = True
        db.flush()
    return device


def _upsert_device_setting(db: Session, device_id: int) -> DeviceSetting:
    """Create or update the 1-to-1 device settings for the sample device."""
    setting = db.scalar(select(DeviceSetting).where(DeviceSetting.device_id == device_id))
    if setting is None:
        setting = DeviceSetting(
            device_id=device_id,
            max_power=MAX_POWER_WATTS,
            daily_budget=DAILY_BUDGET_VND,
            electricity_price=ELECTRICITY_PRICE_VND,
            continuous_alert_minutes=CONTINUOUS_ALERT_MINUTES,
        )
        db.add(setting)
    else:
        setting.max_power = MAX_POWER_WATTS
        setting.daily_budget = DAILY_BUDGET_VND
        setting.electricity_price = ELECTRICITY_PRICE_VND
        setting.continuous_alert_minutes = CONTINUOUS_ALERT_MINUTES
    db.flush()
    return setting


def _upsert_schedules(db: Session, device_id: int) -> int:
    """Create sample morning, afternoon, and evening schedules if missing."""
    sample_schedules = [
        {
            "schedule_name": "Lịch buổi sáng",
            "start_time": time(7, 0),
            "end_time": time(9, 0),
            "days_of_week": ["MON", "TUE", "WED", "THU", "FRI"],
            "is_enabled": True,
        },
        {
            "schedule_name": "Lịch buổi chiều",
            "start_time": time(13, 0),
            "end_time": time(17, 0),
            "days_of_week": ["MON", "TUE", "WED", "THU", "FRI", "SAT"],
            "is_enabled": True,
        },
        {
            "schedule_name": "Lịch buổi tối",
            "start_time": time(19, 0),
            "end_time": time(23, 0),
            "days_of_week": ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"],
            "is_enabled": True,
        },
    ]

    existing_by_name = {
        sched.schedule_name: sched
        for sched in db.scalars(select(Schedule).where(Schedule.device_id == device_id)).all()
    }
    inserted = 0
    for item in sample_schedules:
        if item["schedule_name"] not in existing_by_name:
            db.add(Schedule(device_id=device_id, **item))
            inserted += 1
    db.flush()
    return inserted


def seed_database(db: Session, *, device_code: str = DEFAULT_SAMPLE_DEVICE_CODE) -> dict[str, int]:
    """Seed realistic, consistent 30-day sample data idempotently."""
    _ensure_non_production()
    rng = random.Random(42)

    now_vn = datetime.now(VN_TIMEZONE)
    now_vn_grid = _floor_to_30_minutes(now_vn)
    today_vn = now_vn.date()
    start_date_vn = today_vn - timedelta(days=29)

    device = _upsert_device(db, device_code, DEFAULT_SAMPLE_DEVICE_NAME)
    _upsert_device_setting(db, device.id)
    schedules_added = _upsert_schedules(db, device.id)

    planned_sessions = _build_planned_sessions(start_date_vn, today_vn, now_vn_grid, rng)

    # Counter reset point: day 10 at 03:00 VN (guaranteed outside any session)
    reset_vn = datetime.combine(start_date_vn + timedelta(days=10), time(3, 0), tzinfo=VN_TIMEZONE)
    reset_triggered = False

    # Build 30-minute telemetry grid from start_date_vn 00:00 to now_vn_grid
    grid_start_vn = datetime.combine(start_date_vn, time(0, 0), tzinfo=VN_TIMEZONE)
    cumulative_energy = Decimal("12.5000")

    # Track per-session energy accumulation
    session_start_energy: dict[int, Decimal] = {}
    session_end_energy: dict[int, Decimal] = {}
    spike_readings: list[tuple[datetime, Decimal]] = []

    readings_to_insert: list[dict[str, Any]] = []
    cur_vn = grid_start_vn
    while cur_vn <= now_vn_grid:
        if not reset_triggered and cur_vn >= reset_vn:
            cumulative_energy = Decimal("0.0000")
            reset_triggered = True

        # Check if cur_vn falls inside any session's active interval (start_vn, end_vn]
        active_idx: int | None = None
        for idx, sess in enumerate(planned_sessions):
            if idx not in session_start_energy and cur_vn == sess.start_vn:
                session_start_energy[idx] = cumulative_energy
            if sess.start_vn < cur_vn <= sess.end_vn:
                active_idx = idx
                break

        voltage = Decimal(str(round(rng.uniform(216.5, 224.2), 2)))

        if active_idx is not None:
            sess = planned_sessions[active_idx]
            if sess.power_spike_w is not None and cur_vn == sess.end_vn:
                power_val = sess.power_spike_w
                spike_readings.append((cur_vn, Decimal(str(round(power_val, 2)))))
            else:
                power_val = max(60.0, sess.base_power_w * rng.uniform(0.88, 1.12))

            power = Decimal(str(round(power_val, 2)))
            current = (power / voltage).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
            delta_kwh = (power * Decimal("0.5") / Decimal("1000")).quantize(
                ZERO_ENERGY, rounding=ROUND_HALF_UP
            )
            cumulative_energy = (cumulative_energy + delta_kwh).quantize(
                ZERO_ENERGY, rounding=ROUND_HALF_UP
            )

            if cur_vn == sess.end_vn:
                session_end_energy[active_idx] = cumulative_energy
        else:
            power = ZERO_POWER
            current = Decimal("0.000")

        readings_to_insert.append(
            {
                "device_id": device.id,
                "voltage": voltage,
                "current": current,
                "power": power,
                "energy": cumulative_energy,
                "recorded_at": _to_utc_naive(cur_vn),
            }
        )
        cur_vn += timedelta(minutes=30)

    # Idempotently insert power_readings (skip timestamps already present)
    existing_reading_times = set(
        db.scalars(select(PowerReading.recorded_at).where(PowerReading.device_id == device.id)).all()
    )
    new_readings = [
        PowerReading(**row)
        for row in readings_to_insert
        if row["recorded_at"] not in existing_reading_times
    ]
    if new_readings:
        db.add_all(new_readings)

    # Idempotently insert device_sessions
    existing_session_starts = set(
        db.scalars(select(DeviceSession.started_at).where(DeviceSession.device_id == device.id)).all()
    )
    new_sessions: list[DeviceSession] = []
    for idx, sess in enumerate(planned_sessions):
        start_utc = _to_utc_naive(sess.start_vn)
        if start_utc in existing_session_starts:
            continue
        end_utc = _to_utc_naive(sess.end_vn)
        s_energy = session_start_energy.get(idx, ZERO_ENERGY)
        e_energy = session_end_energy.get(idx, s_energy)
        consumed = (e_energy - s_energy).quantize(ZERO_ENERGY, rounding=ROUND_HALF_UP)
        duration_sec = int((end_utc - start_utc).total_seconds())
        new_sessions.append(
            DeviceSession(
                device_id=device.id,
                started_at=start_utc,
                ended_at=end_utc,
                start_energy=s_energy,
                end_energy=e_energy,
                consumed_energy=consumed,
                duration_seconds=duration_sec,
            )
        )
    if new_sessions:
        db.add_all(new_sessions)

    # Build device_events (deterministic event_id for idempotency)
    events_payload: list[dict[str, Any]] = []
    evt_counter = 1

    def add_event(
        event_type: DeviceEventType,
        occurred_vn: datetime,
        description: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        nonlocal evt_counter
        events_payload.append(
            {
                "device_id": device.id,
                "event_id": f"seed-{device_code}-evt-{evt_counter:04d}",
                "event_type": event_type.value,
                "description": description,
                "event_metadata": metadata,
                "occurred_at": _to_utc_naive(occurred_vn),
            }
        )
        evt_counter += 1

    for sess in planned_sessions:
        add_event(
            DeviceEventType.RELAY_ON,
            sess.start_vn,
            "Relay turned ON",
            {"source": "schedule" if not sess.outside_schedule else "manual"},
        )
        add_event(
            DeviceEventType.SESSION_STARTED,
            sess.start_vn + timedelta(seconds=1),
            "Usage session started",
        )
        if sess.outside_schedule:
            add_event(
                DeviceEventType.OUTSIDE_SCHEDULE,
                sess.start_vn + timedelta(seconds=5),
                "Device operated outside configured schedule window",
            )
        add_event(
            DeviceEventType.SESSION_ENDED,
            sess.end_vn - timedelta(seconds=1),
            "Usage session ended",
        )
        add_event(
            DeviceEventType.RELAY_OFF,
            sess.end_vn,
            "Relay turned OFF",
            {"source": "schedule" if not sess.outside_schedule else "manual"},
        )

    # Wi-Fi disconnect/reconnect pairs
    wifi_outages = [
        (datetime.combine(start_date_vn + timedelta(days=5), time(10, 15), tzinfo=VN_TIMEZONE), 6),
        (datetime.combine(start_date_vn + timedelta(days=16), time(18, 20), tzinfo=VN_TIMEZONE), 4),
        (datetime.combine(start_date_vn + timedelta(days=25), time(8, 10), tzinfo=VN_TIMEZONE), 5),
    ]
    for outage_vn, mins in wifi_outages:
        if outage_vn + timedelta(minutes=mins) <= now_vn:
            add_event(
                DeviceEventType.WIFI_DISCONNECTED,
                outage_vn,
                "Wi-Fi connection lost",
            )
            add_event(
                DeviceEventType.WIFI_CONNECTED,
                outage_vn + timedelta(minutes=mins),
                "Wi-Fi connection restored",
            )

    # PZEM error/recovery pairs (first one precedes the energy counter reset at day 10 03:00)
    pzem_incidents = [
        (reset_vn - timedelta(minutes=10), 8),
        (datetime.combine(start_date_vn + timedelta(days=21), time(12, 10), tzinfo=VN_TIMEZONE), 5),
    ]
    for err_vn, mins in pzem_incidents:
        if err_vn + timedelta(minutes=mins) <= now_vn:
            add_event(
                DeviceEventType.PZEM_ERROR,
                err_vn,
                "PZEM-004T sensor read timeout",
            )
            add_event(
                DeviceEventType.PZEM_RECOVERED,
                err_vn + timedelta(minutes=mins),
                "PZEM-004T sensor communication recovered",
            )

    existing_event_ids = set(
        db.scalars(
            select(DeviceEvent.event_id).where(
                DeviceEvent.device_id == device.id,
                DeviceEvent.event_id.is_not(None),
            )
        ).all()
    )
    new_events = [
        DeviceEvent(**row) for row in events_payload if row["event_id"] not in existing_event_ids
    ]
    if new_events:
        db.add_all(new_events)

    db.flush()

    # Compute daily statistics directly from persisted readings, sessions, and events
    utc_start, utc_end_exclusive = vn_date_range_to_utc_naive(start_date_vn, today_vn)
    now_utc = vn_now_utc_naive()

    all_readings = db.scalars(
        select(PowerReading)
        .where(
            PowerReading.device_id == device.id,
            PowerReading.recorded_at >= utc_start,
            PowerReading.recorded_at < utc_end_exclusive,
        )
        .order_by(PowerReading.recorded_at.asc(), PowerReading.id.asc())
    ).all()
    all_sessions = db.scalars(
        select(DeviceSession)
        .where(
            DeviceSession.device_id == device.id,
            DeviceSession.started_at < utc_end_exclusive,
        )
        .order_by(DeviceSession.started_at.asc(), DeviceSession.id.asc())
    ).all()
    all_relay_on_events = db.scalars(
        select(DeviceEvent)
        .where(
            DeviceEvent.device_id == device.id,
            DeviceEvent.event_type == DeviceEventType.RELAY_ON.value,
            DeviceEvent.occurred_at >= utc_start,
            DeviceEvent.occurred_at < utc_end_exclusive,
        )
        .order_by(DeviceEvent.occurred_at.asc(), DeviceEvent.id.asc())
    ).all()

    energy_by_day = ReportService.calculate_energy_per_day(all_readings, None)
    activations_by_day = ReportService.calculate_activations_per_day(all_relay_on_events)
    max_power_by_day: dict[date, Decimal] = {}
    for r in all_readings:
        d = utc_naive_to_vn_date(r.recorded_at)
        if d not in max_power_by_day or r.power > max_power_by_day[d]:
            max_power_by_day[d] = r.power

    existing_stat_dates = {
        stat.statistic_date: stat
        for stat in db.scalars(
            select(DailyStatistic).where(DailyStatistic.device_id == device.id)
        ).all()
    }

    budget_exceeded_days: list[tuple[date, Decimal]] = []
    stats_added = 0
    for day_offset in range(30):
        stat_date = start_date_vn + timedelta(days=day_offset)
        day_utc_start, day_utc_end = vn_date_range_to_utc_naive(stat_date, stat_date)
        total_energy = energy_by_day.get(stat_date, ZERO_ENERGY)
        total_cost = (total_energy * ELECTRICITY_PRICE_VND).quantize(
            ZERO_MONEY, rounding=ROUND_HALF_UP
        )
        max_power = max_power_by_day.get(stat_date, ZERO_POWER).quantize(
            ZERO_POWER, rounding=ROUND_HALF_UP
        )
        usage_seconds = ReportService.calculate_usage_seconds_for_window(
            all_sessions, day_utc_start, day_utc_end, now_utc
        )
        activation_count = activations_by_day.get(stat_date, 0)

        if total_cost > DAILY_BUDGET_VND:
            budget_exceeded_days.append((stat_date, total_cost))

        if stat_date not in existing_stat_dates:
            db.add(
                DailyStatistic(
                    device_id=device.id,
                    statistic_date=stat_date,
                    total_energy=total_energy,
                    total_cost=total_cost,
                    max_power=max_power,
                    usage_seconds=usage_seconds,
                    activation_count=activation_count,
                )
            )
            stats_added += 1

    # Build 15-25 realistic AlertHistory records consistent with events/readings/stats
    alerts_payload: list[dict[str, Any]] = []
    alert_counter = 1

    def add_alert(
        alert_type: AlertType,
        severity: AlertSeverity,
        message: str,
        occurred_vn: datetime,
        *,
        value: Decimal | None = None,
        threshold: Decimal | None = None,
        acknowledged: bool = False,
    ) -> None:
        nonlocal alert_counter
        alerts_payload.append(
            {
                "device_id": device.id,
                "event_id": f"seed-{device_code}-alert-{alert_counter:04d}",
                "alert_type": alert_type.value,
                "severity": severity.value,
                "message": message,
                "value": value,
                "threshold": threshold,
                "occurred_at": _to_utc_naive(occurred_vn),
                "acknowledged": acknowledged,
            }
        )
        alert_counter += 1

    for idx, sess in enumerate(planned_sessions):
        if sess.outside_schedule:
            add_alert(
                AlertType.OUTSIDE_SCHEDULE,
                AlertSeverity.WARNING,
                f"Thiết bị bật ngoài khung giờ lịch hẹn lúc {sess.start_vn.strftime('%H:%M')}.",
                sess.start_vn + timedelta(seconds=5),
                acknowledged=(today_vn - sess.start_vn.date()).days > 5,
            )

    for spike_vn, spike_power in spike_readings:
        add_alert(
            AlertType.POWER_EXCEEDED,
            AlertSeverity.CRITICAL,
            f"Công suất vượt ngưỡng an toàn ({spike_power}W > {MAX_POWER_WATTS}W).",
            spike_vn,
            value=spike_power,
            threshold=MAX_POWER_WATTS,
            acknowledged=(today_vn - spike_vn.date()).days > 7,
        )

    for stat_date, total_cost in budget_exceeded_days:
        add_alert(
            AlertType.DAILY_BUDGET_EXCEEDED,
            AlertSeverity.WARNING,
            f"Chi phí điện ngày {stat_date.isoformat()} vượt ngân sách ({total_cost} VND > {DAILY_BUDGET_VND} VND).",
            datetime.combine(stat_date, time(22, 30), tzinfo=VN_TIMEZONE),
            value=total_cost,
            threshold=DAILY_BUDGET_VND,
            acknowledged=(today_vn - stat_date).days > 10,
        )

    for err_vn, _ in pzem_incidents:
        if err_vn <= now_vn:
            add_alert(
                AlertType.PZEM_ERROR,
                AlertSeverity.CRITICAL,
                "Mất kết nối cảm biến đo điện PZEM-004T.",
                err_vn,
                acknowledged=(today_vn - err_vn.date()).days > 10,
            )

    for outage_vn, mins in wifi_outages:
        if outage_vn <= now_vn:
            add_alert(
                AlertType.WIFI_DISCONNECTED,
                AlertSeverity.INFO,
                f"Ổ cắm tạm mất kết nối Wi-Fi ({mins} phút).",
                outage_vn,
                acknowledged=(today_vn - outage_vn.date()).days > 5,
            )

    # Add informational/warning alerts to ensure 15-25 alerts total across severities
    extra_alert_offsets = [1, 2, 6, 8, 12, 15, 18, 22, 27]
    for offset in extra_alert_offsets:
        if len(alerts_payload) >= 20:
            break
        target_day = start_date_vn + timedelta(days=offset)
        if target_day >= today_vn:
            continue
        add_alert(
            AlertType.WIFI_DISCONNECTED if offset % 2 == 0 else AlertType.OUTSIDE_SCHEDULE,
            AlertSeverity.INFO if offset % 2 == 0 else AlertSeverity.WARNING,
            (
                "Tín hiệu Wi-Fi không ổn định, thiết bị tự kết nối lại."
                if offset % 2 == 0
                else "Phát hiện thiết bị hoạt động ngoài lịch hẹn buổi trưa."
            ),
            datetime.combine(target_day, time(12, 15), tzinfo=VN_TIMEZONE),
            acknowledged=offset < 20,
        )

    existing_alert_ids = set(
        db.scalars(
            select(AlertHistory.event_id).where(
                AlertHistory.device_id == device.id,
                AlertHistory.event_id.is_not(None),
            )
        ).all()
    )
    new_alerts = [
        AlertHistory(**row) for row in alerts_payload if row["event_id"] not in existing_alert_ids
    ]
    if new_alerts:
        db.add_all(new_alerts)

    db.flush()

    return {
        "devices_total": 1,
        "device_settings_total": 1,
        "schedules_added": schedules_added,
        "power_readings_added": len(new_readings),
        "device_sessions_added": len(new_sessions),
        "device_events_added": len(new_events),
        "alert_history_added": len(new_alerts),
        "daily_statistics_added": stats_added,
    }


def inspect_seed_data(db: Session, *, device_code: str = DEFAULT_SAMPLE_DEVICE_CODE) -> dict[str, int]:
    """Return record counts for the given device_code across all tables."""
    device = db.scalar(select(Device).where(Device.device_code == device_code))
    if device is None:
        return {
            "devices": 0,
            "device_settings": 0,
            "schedules": 0,
            "power_readings": 0,
            "device_sessions": 0,
            "device_events": 0,
            "alert_history": 0,
            "daily_statistics": 0,
        }

    return {
        "devices": 1,
        "device_settings": db.scalar(
            select(func.count(DeviceSetting.id)).where(DeviceSetting.device_id == device.id)
        )
        or 0,
        "schedules": db.scalar(
            select(func.count(Schedule.id)).where(Schedule.device_id == device.id)
        )
        or 0,
        "power_readings": db.scalar(
            select(func.count(PowerReading.id)).where(PowerReading.device_id == device.id)
        )
        or 0,
        "device_sessions": db.scalar(
            select(func.count(DeviceSession.id)).where(DeviceSession.device_id == device.id)
        )
        or 0,
        "device_events": db.scalar(
            select(func.count(DeviceEvent.id)).where(DeviceEvent.device_id == device.id)
        )
        or 0,
        "alert_history": db.scalar(
            select(func.count(AlertHistory.id)).where(AlertHistory.device_id == device.id)
        )
        or 0,
        "daily_statistics": db.scalar(
            select(func.count(DailyStatistic.id)).where(DailyStatistic.device_id == device.id)
        )
        or 0,
    }


def clear_seed_data(db: Session, *, device_code: str = DEFAULT_SAMPLE_DEVICE_CODE) -> dict[str, int]:
    """Delete all data associated with the specified device_code only."""
    _ensure_non_production()
    device = db.scalar(select(Device).where(Device.device_code == device_code))
    if device is None:
        return inspect_seed_data(db, device_code=device_code)

    counts = inspect_seed_data(db, device_code=device_code)
    db.execute(delete(DailyStatistic).where(DailyStatistic.device_id == device.id))
    db.execute(delete(AlertHistory).where(AlertHistory.device_id == device.id))
    db.execute(delete(DeviceEvent).where(DeviceEvent.device_id == device.id))
    db.execute(delete(DeviceSession).where(DeviceSession.device_id == device.id))
    db.execute(delete(PowerReading).where(PowerReading.device_id == device.id))
    db.execute(delete(Schedule).where(Schedule.device_id == device.id))
    db.execute(delete(DeviceSetting).where(DeviceSetting.device_id == device.id))
    db.execute(delete(Device).where(Device.id == device.id))
    db.flush()
    return counts


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="IoT Smart Plug database seeder CLI (development/testing only)."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    seed_parser = subparsers.add_parser("seed", help="Insert sample data idempotently.")
    seed_parser.add_argument("--device-code", default=DEFAULT_SAMPLE_DEVICE_CODE)

    inspect_parser = subparsers.add_parser("inspect", help="Show record counts for sample device.")
    inspect_parser.add_argument("--device-code", default=DEFAULT_SAMPLE_DEVICE_CODE)

    clear_parser = subparsers.add_parser(
        "clear", help="Delete all records belonging to the specified sample device_code."
    )
    clear_parser.add_argument("--device-code", default=DEFAULT_SAMPLE_DEVICE_CODE)
    clear_parser.add_argument(
        "--yes",
        action="store_true",
        help="Confirm deletion of all records for --device-code.",
    )

    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for seeding, inspecting, and clearing sample data."""
    args = _parse_args(argv)
    _ensure_non_production()

    with SessionLocal() as db:
        if args.command == "seed":
            with db.begin():
                added = seed_database(db, device_code=args.device_code)
            totals = inspect_seed_data(db, device_code=args.device_code)
            print(f"[SEED] Device={args.device_code}")
            print(f"Added: {added}")
            print(f"Totals: {totals}")
            return 0

        if args.command == "inspect":
            totals = inspect_seed_data(db, device_code=args.device_code)
            print(f"[INSPECT] Device={args.device_code}")
            print(f"Totals: {totals}")
            return 0

        if args.command == "clear":
            if not args.yes:
                print(
                    f"Refusing to delete data for device_code='{args.device_code}' without --yes. "
                    "Pass --yes to confirm."
                )
                return 1
            with db.begin():
                deleted = clear_seed_data(db, device_code=args.device_code)
            print(f"[CLEAR] Deleted records for device_code={args.device_code}: {deleted}")
            return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
