import calendar
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy.orm import Session

from app.models.device_event import DeviceEvent
from app.models.device_session import DeviceSession
from app.models.power_reading import PowerReading
from app.repositories.report import ReportRepository
from app.repositories.setting import SettingRepository
from app.schemas.report import (
    ActivationChartItem,
    ActivationChartResponse,
    DashboardOverviewResponse,
    EnergyReportResponse,
    PowerChartResponse,
    PowerPointItem,
    ReportBreakdownItem,
    UsageChartItem,
    UsageChartResponse,
)
from app.services.device import DeviceService
from app.services.setting import DEFAULT_DEVICE_CODE
from app.utils.datetime import (
    utc_naive_to_vn_date,
    vn_date_range_to_utc_naive,
    vn_now_utc_naive,
    vn_today,
)

ZERO_ENERGY = Decimal("0.0000")
ZERO_MONEY = Decimal("0.00")
ZERO_POWER = Decimal("0.00")


class ReportService:
    """Service layer for dashboard overview, energy reports, and chart statistics."""

    @staticmethod
    def _resolve_device(
        db: Session, device_id: int | None, device_code: str | None
    ):
        target_code = device_code
        if device_id is None and target_code is None:
            target_code = DEFAULT_DEVICE_CODE
        return DeviceService.resolve_device(
            db, device_id=device_id, device_code=target_code
        )

    @staticmethod
    def _get_electricity_price(db: Session, device_id: int) -> Decimal:
        setting = SettingRepository.get_by_device_id(db, device_id)
        if setting is None:
            return ZERO_MONEY
        return setting.electricity_price

    @staticmethod
    def calculate_energy_per_day(
        readings: list[PowerReading],
        baseline_reading: PowerReading | None,
    ) -> dict[date, Decimal]:
        """Compute consumed energy per Asia/Ho_Chi_Minh date from cumulative PZEM readings."""
        daily_energy: dict[date, Decimal] = defaultdict(lambda: ZERO_ENERGY)
        prev = baseline_reading

        for curr in readings:
            if prev is None:
                delta = ZERO_ENERGY
            elif curr.energy >= prev.energy:
                delta = curr.energy - prev.energy
            else:
                # Counter reset or device reboot: treat positive post-reset reading as consumed energy.
                delta = curr.energy if curr.energy > Decimal("0") else ZERO_ENERGY

            local_day = utc_naive_to_vn_date(curr.recorded_at)
            daily_energy[local_day] = (daily_energy[local_day] + delta).quantize(
                ZERO_ENERGY, rounding=ROUND_HALF_UP
            )
            prev = curr

        return daily_energy

    @staticmethod
    def calculate_usage_seconds_for_window(
        sessions: list[DeviceSession],
        utc_start: datetime,
        utc_end_exclusive: datetime,
        now_utc: datetime,
    ) -> int:
        """Compute total usage seconds within [utc_start, utc_end_exclusive) from device_sessions."""
        total_seconds = 0
        for session in sessions:
            eff_end = session.ended_at if session.ended_at is not None else now_utc
            clip_start = max(session.started_at, utc_start)
            clip_end = min(eff_end, utc_end_exclusive)
            if clip_end > clip_start:
                total_seconds += int((clip_end - clip_start).total_seconds())
        return total_seconds

    @staticmethod
    def calculate_activations_per_day(events: list[DeviceEvent]) -> dict[date, int]:
        """Count distinct RELAY_ON events per Asia/Ho_Chi_Minh date."""
        counts: dict[date, int] = defaultdict(int)
        seen_event_ids: set[str] = set()
        for event in events:
            if event.event_id is not None:
                if event.event_id in seen_event_ids:
                    continue
                seen_event_ids.add(event.event_id)
            local_day = utc_naive_to_vn_date(event.occurred_at)
            counts[local_day] += 1
        return counts

    @classmethod
    def _compute_daily_buckets(
        cls,
        db: Session,
        *,
        device_id: int,
        start_date: date,
        end_date: date,
        electricity_price: Decimal,
        sync_daily_stats: bool = True,
    ) -> list[ReportBreakdownItem]:
        """Compute daily metrics across [start_date, end_date] and idempotently sync daily_statistics."""
        utc_start, utc_end_exclusive = vn_date_range_to_utc_naive(start_date, end_date)
        now_utc = vn_now_utc_naive()

        baseline = ReportRepository.get_reading_before(db, device_id, utc_start)
        readings = ReportRepository.list_readings_in_range(
            db, device_id, utc_start, utc_end_exclusive
        )
        sessions = ReportRepository.list_sessions_overlapping_range(
            db, device_id, utc_start, utc_end_exclusive
        )
        events = ReportRepository.list_relay_on_events_in_range(
            db, device_id, utc_start, utc_end_exclusive
        )

        energy_by_day = cls.calculate_energy_per_day(readings, baseline)
        activations_by_day = cls.calculate_activations_per_day(events)

        max_power_by_day: dict[date, Decimal] = defaultdict(lambda: ZERO_POWER)
        for r in readings:
            d = utc_naive_to_vn_date(r.recorded_at)
            if r.power > max_power_by_day[d]:
                max_power_by_day[d] = r.power

        items: list[ReportBreakdownItem] = []
        current_day = start_date
        while current_day <= end_date:
            day_utc_start, day_utc_end = vn_date_range_to_utc_naive(
                current_day, current_day
            )
            day_energy = energy_by_day.get(current_day, ZERO_ENERGY)
            day_cost = (day_energy * electricity_price).quantize(
                ZERO_MONEY, rounding=ROUND_HALF_UP
            )
            day_max_power = max_power_by_day.get(current_day, ZERO_POWER).quantize(
                ZERO_POWER, rounding=ROUND_HALF_UP
            )
            day_usage = cls.calculate_usage_seconds_for_window(
                sessions, day_utc_start, day_utc_end, now_utc
            )
            day_activations = activations_by_day.get(current_day, 0)

            has_activity = (
                day_energy > ZERO_ENERGY
                or day_max_power > ZERO_POWER
                or day_usage > 0
                or day_activations > 0
            )
            if sync_daily_stats and has_activity:
                ReportRepository.upsert_daily_statistic(
                    db,
                    device_id=device_id,
                    statistic_date=current_day,
                    total_energy=day_energy,
                    total_cost=day_cost,
                    max_power=day_max_power,
                    usage_seconds=day_usage,
                    activation_count=day_activations,
                )

            items.append(
                ReportBreakdownItem(
                    label=current_day.isoformat(),
                    period_date=current_day,
                    total_energy=day_energy,
                    total_cost=day_cost,
                    max_power=day_max_power,
                    usage_seconds=day_usage,
                    activation_count=day_activations,
                )
            )
            current_day += timedelta(days=1)

        return items

    @classmethod
    def get_dashboard_overview(
        cls,
        db: Session,
        *,
        device_id: int | None = None,
        device_code: str | None = None,
    ) -> DashboardOverviewResponse:
        """Build real-time status and today's summary for the dashboard."""
        device = cls._resolve_device(db, device_id, device_code)
        latest = ReportRepository.get_latest_reading(db, device.id)
        today = vn_today()
        price = cls._get_electricity_price(db, device.id)

        daily_items = cls._compute_daily_buckets(
            db,
            device_id=device.id,
            start_date=today,
            end_date=today,
            electricity_price=price,
            sync_daily_stats=True,
        )
        today_stats = daily_items[0]

        return DashboardOverviewResponse(
            device_id=device.id,
            device_code=device.device_code,
            device_name=device.device_name,
            relay_status=device.relay_status,
            wifi_status=device.wifi_status,
            pzem_status=device.pzem_status,
            current_voltage=latest.voltage if latest else None,
            current_current=latest.current if latest else None,
            current_power=latest.power if latest else None,
            last_reading_at=latest.recorded_at if latest else None,
            today_date=today,
            today_energy=today_stats.total_energy,
            today_cost=today_stats.total_cost,
            today_max_power=today_stats.max_power,
            today_usage_seconds=today_stats.usage_seconds,
            today_activation_count=today_stats.activation_count,
        )

    @classmethod
    def _build_report_response(
        cls,
        db: Session,
        *,
        device_id: int | None,
        device_code: str | None,
        period_type: str,
        start_date: date,
        end_date: date,
        group_by_month: bool = False,
    ) -> EnergyReportResponse:
        device = cls._resolve_device(db, device_id, device_code)
        price = cls._get_electricity_price(db, device.id)
        daily_items = cls._compute_daily_buckets(
            db,
            device_id=device.id,
            start_date=start_date,
            end_date=end_date,
            electricity_price=price,
            sync_daily_stats=True,
        )

        total_energy = sum((i.total_energy for i in daily_items), ZERO_ENERGY).quantize(
            ZERO_ENERGY, rounding=ROUND_HALF_UP
        )
        total_cost = sum((i.total_cost for i in daily_items), ZERO_MONEY).quantize(
            ZERO_MONEY, rounding=ROUND_HALF_UP
        )
        max_power = max((i.max_power for i in daily_items), default=ZERO_POWER).quantize(
            ZERO_POWER, rounding=ROUND_HALF_UP
        )
        usage_seconds = sum(i.usage_seconds for i in daily_items)
        activation_count = sum(i.activation_count for i in daily_items)

        breakdown = daily_items
        if group_by_month:
            monthly_map: dict[tuple[int, int], list[ReportBreakdownItem]] = defaultdict(list)
            for item in daily_items:
                assert item.period_date is not None
                monthly_map[(item.period_date.year, item.period_date.month)].append(item)

            breakdown = []
            for (yr, mo) in sorted(monthly_map.keys()):
                bucket = monthly_map[(yr, mo)]
                breakdown.append(
                    ReportBreakdownItem(
                        label=f"{yr:04d}-{mo:02d}",
                        year=yr,
                        month=mo,
                        total_energy=sum((b.total_energy for b in bucket), ZERO_ENERGY).quantize(
                            ZERO_ENERGY, rounding=ROUND_HALF_UP
                        ),
                        total_cost=sum((b.total_cost for b in bucket), ZERO_MONEY).quantize(
                            ZERO_MONEY, rounding=ROUND_HALF_UP
                        ),
                        max_power=max((b.max_power for b in bucket), default=ZERO_POWER).quantize(
                            ZERO_POWER, rounding=ROUND_HALF_UP
                        ),
                        usage_seconds=sum(b.usage_seconds for b in bucket),
                        activation_count=sum(b.activation_count for b in bucket),
                    )
                )

        return EnergyReportResponse(
            device_id=device.id,
            device_code=device.device_code,
            period_type=period_type,
            from_date=start_date,
            to_date=end_date,
            electricity_price=price,
            total_energy=total_energy,
            total_cost=total_cost,
            max_power=max_power,
            usage_seconds=usage_seconds,
            activation_count=activation_count,
            breakdown=breakdown,
        )

    @classmethod
    def get_daily_report(
        cls,
        db: Session,
        *,
        report_date: date | None = None,
        device_id: int | None = None,
        device_code: str | None = None,
    ) -> EnergyReportResponse:
        target = report_date or vn_today()
        return cls._build_report_response(
            db,
            device_id=device_id,
            device_code=device_code,
            period_type="daily",
            start_date=target,
            end_date=target,
        )

    @classmethod
    def get_yesterday_report(
        cls,
        db: Session,
        *,
        device_id: int | None = None,
        device_code: str | None = None,
    ) -> EnergyReportResponse:
        yesterday = vn_today() - timedelta(days=1)
        return cls._build_report_response(
            db,
            device_id=device_id,
            device_code=device_code,
            period_type="yesterday",
            start_date=yesterday,
            end_date=yesterday,
        )

    @classmethod
    def get_monthly_report(
        cls,
        db: Session,
        *,
        year: int,
        month: int,
        device_id: int | None = None,
        device_code: str | None = None,
    ) -> EnergyReportResponse:
        last_day = calendar.monthrange(year, month)[1]
        return cls._build_report_response(
            db,
            device_id=device_id,
            device_code=device_code,
            period_type="monthly",
            start_date=date(year, month, 1),
            end_date=date(year, month, last_day),
        )

    @classmethod
    def get_quarterly_report(
        cls,
        db: Session,
        *,
        year: int,
        quarter: int,
        device_id: int | None = None,
        device_code: str | None = None,
    ) -> EnergyReportResponse:
        start_month = (quarter - 1) * 3 + 1
        end_month = start_month + 2
        last_day = calendar.monthrange(year, end_month)[1]
        return cls._build_report_response(
            db,
            device_id=device_id,
            device_code=device_code,
            period_type="quarterly",
            start_date=date(year, start_month, 1),
            end_date=date(year, end_month, last_day),
        )

    @classmethod
    def get_yearly_report(
        cls,
        db: Session,
        *,
        year: int,
        device_id: int | None = None,
        device_code: str | None = None,
    ) -> EnergyReportResponse:
        return cls._build_report_response(
            db,
            device_id=device_id,
            device_code=device_code,
            period_type="yearly",
            start_date=date(year, 1, 1),
            end_date=date(year, 12, 31),
            group_by_month=True,
        )

    @classmethod
    def get_custom_report(
        cls,
        db: Session,
        *,
        from_date: date,
        to_date: date,
        device_id: int | None = None,
        device_code: str | None = None,
    ) -> EnergyReportResponse:
        return cls._build_report_response(
            db,
            device_id=device_id,
            device_code=device_code,
            period_type="custom",
            start_date=from_date,
            end_date=to_date,
        )

    @classmethod
    def get_power_chart(
        cls,
        db: Session,
        *,
        from_date: date,
        to_date: date,
        device_id: int | None = None,
        device_code: str | None = None,
    ) -> PowerChartResponse:
        device = cls._resolve_device(db, device_id, device_code)
        utc_start, utc_end_exclusive = vn_date_range_to_utc_naive(from_date, to_date)
        readings = ReportRepository.list_readings_in_range(
            db, device.id, utc_start, utc_end_exclusive
        )

        points = [
            PowerPointItem(
                recorded_at=r.recorded_at,
                voltage=r.voltage,
                current=r.current,
                power=r.power,
                energy=r.energy,
            )
            for r in readings
        ]
        max_power = max((p.power for p in points), default=ZERO_POWER).quantize(
            ZERO_POWER, rounding=ROUND_HALF_UP
        )
        avg_power = (
            (sum((p.power for p in points), ZERO_POWER) / Decimal(len(points))).quantize(
                ZERO_POWER, rounding=ROUND_HALF_UP
            )
            if points
            else ZERO_POWER
        )

        return PowerChartResponse(
            device_id=device.id,
            device_code=device.device_code,
            from_date=from_date,
            to_date=to_date,
            max_power=max_power,
            avg_power=avg_power,
            points=points,
        )

    @classmethod
    def get_usage_chart(
        cls,
        db: Session,
        *,
        from_date: date,
        to_date: date,
        device_id: int | None = None,
        device_code: str | None = None,
    ) -> UsageChartResponse:
        device = cls._resolve_device(db, device_id, device_code)
        price = cls._get_electricity_price(db, device.id)
        daily_items = cls._compute_daily_buckets(
            db,
            device_id=device.id,
            start_date=from_date,
            end_date=to_date,
            electricity_price=price,
            sync_daily_stats=False,
        )
        chart_items = [
            UsageChartItem(
                date=item.period_date,  # type: ignore[arg-type]
                usage_seconds=item.usage_seconds,
                usage_hours=(Decimal(item.usage_seconds) / Decimal(3600)).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                ),
            )
            for item in daily_items
        ]
        return UsageChartResponse(
            device_id=device.id,
            device_code=device.device_code,
            from_date=from_date,
            to_date=to_date,
            total_usage_seconds=sum(i.usage_seconds for i in chart_items),
            items=chart_items,
        )

    @classmethod
    def get_activations_chart(
        cls,
        db: Session,
        *,
        from_date: date,
        to_date: date,
        device_id: int | None = None,
        device_code: str | None = None,
    ) -> ActivationChartResponse:
        device = cls._resolve_device(db, device_id, device_code)
        price = cls._get_electricity_price(db, device.id)
        daily_items = cls._compute_daily_buckets(
            db,
            device_id=device.id,
            start_date=from_date,
            end_date=to_date,
            electricity_price=price,
            sync_daily_stats=False,
        )
        chart_items = [
            ActivationChartItem(
                date=item.period_date,  # type: ignore[arg-type]
                activation_count=item.activation_count,
            )
            for item in daily_items
        ]
        return ActivationChartResponse(
            device_id=device.id,
            device_code=device.device_code,
            from_date=from_date,
            to_date=to_date,
            total_activations=sum(i.activation_count for i in chart_items),
            items=chart_items,
        )
