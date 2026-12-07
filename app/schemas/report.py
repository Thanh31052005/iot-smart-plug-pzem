from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel


class DashboardOverviewResponse(BaseModel):
    """Real-time device status and today's summary metrics for the dashboard."""

    device_id: int
    device_code: str
    device_name: str
    relay_status: bool
    wifi_status: bool
    pzem_status: bool
    current_voltage: Decimal | None
    current_current: Decimal | None
    current_power: Decimal | None
    last_reading_at: datetime | None
    today_date: date
    today_energy: Decimal
    today_cost: Decimal
    today_max_power: Decimal
    today_usage_seconds: int
    today_activation_count: int


class ReportBreakdownItem(BaseModel):
    """Single bucket (day or month) in a period energy report."""

    label: str
    period_date: date | None = None
    year: int | None = None
    month: int | None = None
    total_energy: Decimal
    total_cost: Decimal
    max_power: Decimal
    usage_seconds: int
    activation_count: int


class EnergyReportResponse(BaseModel):
    """Aggregated energy, cost, power, usage, and activation report."""

    device_id: int
    device_code: str
    period_type: str
    from_date: date
    to_date: date
    electricity_price: Decimal
    total_energy: Decimal
    total_cost: Decimal
    max_power: Decimal
    usage_seconds: int
    activation_count: int
    breakdown: list[ReportBreakdownItem]


class PowerPointItem(BaseModel):
    """Single telemetry data point for power charts."""

    recorded_at: datetime
    voltage: Decimal
    current: Decimal
    power: Decimal
    energy: Decimal


class PowerChartResponse(BaseModel):
    """Time-series power chart payload."""

    device_id: int
    device_code: str
    from_date: date
    to_date: date
    max_power: Decimal
    avg_power: Decimal
    points: list[PowerPointItem]


class UsageChartItem(BaseModel):
    """Daily usage duration item for charts."""

    date: date
    usage_seconds: int
    usage_hours: Decimal


class UsageChartResponse(BaseModel):
    """Usage duration chart payload."""

    device_id: int
    device_code: str
    from_date: date
    to_date: date
    total_usage_seconds: int
    items: list[UsageChartItem]


class ActivationChartItem(BaseModel):
    """Daily relay activation count item for charts."""

    date: date
    activation_count: int


class ActivationChartResponse(BaseModel):
    """Relay activation chart payload."""

    device_id: int
    device_code: str
    from_date: date
    to_date: date
    total_activations: int
    items: list[ActivationChartItem]
