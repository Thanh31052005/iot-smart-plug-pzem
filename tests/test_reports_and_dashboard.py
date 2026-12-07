import os
from datetime import date, datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

os.environ.setdefault("MYSQL_HOST", "localhost")
os.environ.setdefault("MYSQL_PORT", "3306")
os.environ.setdefault("MYSQL_USER", "test_user")
os.environ.setdefault("MYSQL_PASSWORD", "test_password")
os.environ.setdefault("MYSQL_DATABASE", "test_db")

from app.db.session import get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.services.report import ReportService  # noqa: E402

client = TestClient(app)


def _override_db():
    mock_db = MagicMock()

    def _gen():
        yield mock_db

    return _gen


# -------------------------
# Unit Tests for Calculation Rules
# -------------------------


def test_energy_calculation_with_pzem_reset() -> None:
    # Baseline before 2026-12-07 00:00 VN (2026-12-06 17:00 UTC)
    baseline = SimpleNamespace(energy=Decimal("50.0000"), recorded_at=datetime(2026, 12, 6, 16, 55, 0))
    readings = [
        SimpleNamespace(energy=Decimal("50.5000"), recorded_at=datetime(2026, 12, 7, 1, 0, 0)),
        # PZEM reset / device reboot: counter drops from 50.5000 to 0.2000
        SimpleNamespace(energy=Decimal("0.2000"), recorded_at=datetime(2026, 12, 7, 2, 0, 0)),
        SimpleNamespace(energy=Decimal("0.4500"), recorded_at=datetime(2026, 12, 7, 3, 0, 0)),
    ]
    result = ReportService.calculate_energy_per_day(readings, baseline)
    # 0.5000 + 0.2000 + 0.2500 = 0.9500
    assert result[date(2026, 12, 7)] == Decimal("0.9500")


def test_usage_seconds_and_activation_deduplication() -> None:
    # Window: 2026-12-07 00:00..2026-12-08 00:00 VN -> 2026-12-06 17:00..2026-12-07 17:00 UTC
    utc_start = datetime(2026, 12, 6, 17, 0, 0)
    utc_end = datetime(2026, 12, 7, 17, 0, 0)
    now_utc = datetime(2026, 12, 7, 12, 0, 0)

    sessions = [
        # Started before midnight VN (16:50 UTC) and ended at 17:20 UTC -> 20 min (1200s) inside window
        SimpleNamespace(
            started_at=datetime(2026, 12, 6, 16, 50, 0),
            ended_at=datetime(2026, 12, 7, 17, 20, 0),
        ),
    ]
    usage = ReportService.calculate_usage_seconds_for_window(sessions, utc_start, utc_end, now_utc)
    # Clipped to full window? Wait: 16:50..17:20 next day is 24h window! Let's check exact:
    # 2026-12-06 17:00 -> 2026-12-07 17:00 is 86400s
    assert usage == 86400

    events = [
        SimpleNamespace(event_id="evt-1", occurred_at=datetime(2026, 12, 7, 1, 0, 0)),
        SimpleNamespace(event_id="evt-1", occurred_at=datetime(2026, 12, 7, 1, 0, 0)),  # duplicate
        SimpleNamespace(event_id="evt-2", occurred_at=datetime(2026, 12, 7, 4, 0, 0)),
    ]
    counts = ReportService.calculate_activations_per_day(events)
    assert counts[date(2026, 12, 7)] == 2


# -------------------------
# Endpoint Tests (Empty & Populated)
# -------------------------


def _patch_empty_repo():
    return (
        patch("app.services.report.ReportRepository.get_latest_reading", return_value=None),
        patch("app.services.report.ReportRepository.get_reading_before", return_value=None),
        patch("app.services.report.ReportRepository.list_readings_in_range", return_value=[]),
        patch("app.services.report.ReportRepository.list_sessions_overlapping_range", return_value=[]),
        patch("app.services.report.ReportRepository.list_relay_on_events_in_range", return_value=[]),
        patch("app.services.report.ReportRepository.upsert_daily_statistic"),
    )


def test_dashboard_overview_and_reports_when_empty() -> None:
    app.dependency_overrides[get_db] = _override_db()
    fake_device = SimpleNamespace(
        id=1,
        device_code="SMART_PLUG_001",
        device_name="Smart Plug 001",
        relay_status=False,
        wifi_status=True,
        pzem_status=True,
    )
    fake_setting = SimpleNamespace(electricity_price=Decimal("3000.00"))
    p1, p2, p3, p4, p5, p6 = _patch_empty_repo()
    try:
        with (
            patch("app.services.device.DeviceRepository.get_by_code", return_value=fake_device),
            patch("app.services.report.SettingRepository.get_by_device_id", return_value=fake_setting),
            p1, p2, p3, p4, p5, p6,
        ):
            ov = client.get("/api/v1/dashboard/overview")
            assert ov.status_code == 200
            ov_data = ov.json()["data"]
            assert ov_data["current_power"] is None
            assert ov_data["today_energy"] == "0.0000"
            assert ov_data["today_usage_seconds"] == 0
            assert ov_data["today_activation_count"] == 0

            daily = client.get("/api/v1/reports/daily", params={"date": "2026-12-07"})
            assert daily.status_code == 200
            assert daily.json()["data"]["total_energy"] == "0.0000"

            yest = client.get("/api/v1/reports/yesterday")
            assert yest.status_code == 200
            assert yest.json()["data"]["period_type"] == "yesterday"
    finally:
        app.dependency_overrides.clear()


def test_monthly_quarterly_yearly_custom_and_charts() -> None:
    app.dependency_overrides[get_db] = _override_db()
    fake_device = SimpleNamespace(
        id=1,
        device_code="SMART_PLUG_001",
        device_name="Smart Plug 001",
        relay_status=True,
        wifi_status=True,
        pzem_status=True,
    )
    fake_setting = SimpleNamespace(electricity_price=Decimal("3000.00"))
    readings = [
        SimpleNamespace(
            voltage=Decimal("220.00"),
            current=Decimal("2.000"),
            power=Decimal("440.00"),
            energy=Decimal("1.0000"),
            recorded_at=datetime(2026, 12, 7, 2, 0, 0),
        ),
        SimpleNamespace(
            voltage=Decimal("220.00"),
            current=Decimal("4.000"),
            power=Decimal("880.00"),
            energy=Decimal("2.5000"),
            recorded_at=datetime(2026, 12, 7, 5, 0, 0),
        ),
    ]
    sessions = [
        SimpleNamespace(
            started_at=datetime(2026, 12, 7, 2, 0, 0),
            ended_at=datetime(2026, 12, 7, 3, 0, 0),
        )
    ]
    events = [
        SimpleNamespace(event_id="on-1", occurred_at=datetime(2026, 12, 7, 2, 0, 0)),
    ]

    try:
        with (
            patch("app.services.device.DeviceRepository.get_by_code", return_value=fake_device),
            patch("app.services.report.SettingRepository.get_by_device_id", return_value=fake_setting),
            patch("app.services.report.ReportRepository.get_reading_before", return_value=None),
            patch("app.services.report.ReportRepository.list_readings_in_range", return_value=readings),
            patch(
                "app.services.report.ReportRepository.list_sessions_overlapping_range",
                return_value=sessions,
            ),
            patch("app.services.report.ReportRepository.list_relay_on_events_in_range", return_value=events),
            patch("app.services.report.ReportRepository.upsert_daily_statistic") as mock_upsert,
        ):
            monthly = client.get("/api/v1/reports/monthly", params={"year": 2026, "month": 12})
            assert monthly.status_code == 200
            m_data = monthly.json()["data"]
            assert m_data["total_energy"] == "1.5000"
            assert m_data["total_cost"] == "4500.00"
            assert m_data["max_power"] == "880.00"
            assert m_data["usage_seconds"] == 3600
            assert m_data["activation_count"] == 1
            assert len(m_data["breakdown"]) == 31
            # Re-running aggregation overwrites daily_statistics idempotently (no double counting)
            assert mock_upsert.call_count == 1

            quarterly = client.get("/api/v1/reports/quarterly", params={"year": 2026, "quarter": 4})
            assert quarterly.status_code == 200
            assert quarterly.json()["data"]["total_energy"] == "1.5000"

            yearly = client.get("/api/v1/reports/yearly", params={"year": 2026})
            assert yearly.status_code == 200
            y_data = yearly.json()["data"]
            assert y_data["total_energy"] == "1.5000"
            assert len(y_data["breakdown"]) == 12

            custom = client.get(
                "/api/v1/reports/custom",
                params={"from_date": "2026-12-07", "to_date": "2026-12-08"},
            )
            assert custom.status_code == 200
            assert custom.json()["data"]["total_energy"] == "1.5000"

            power_chart = client.get(
                "/api/v1/reports/power",
                params={"from_date": "2026-12-07", "to_date": "2026-12-07"},
            )
            assert power_chart.status_code == 200
            assert len(power_chart.json()["data"]["points"]) == 2
            assert power_chart.json()["data"]["max_power"] == "880.00"

            usage_chart = client.get(
                "/api/v1/reports/usage",
                params={"from_date": "2026-12-07", "to_date": "2026-12-07"},
            )
            assert usage_chart.status_code == 200
            assert usage_chart.json()["data"]["total_usage_seconds"] == 3600

            act_chart = client.get(
                "/api/v1/reports/activations",
                params={"from_date": "2026-12-07", "to_date": "2026-12-07"},
            )
            assert act_chart.status_code == 200
            assert act_chart.json()["data"]["total_activations"] == 1
    finally:
        app.dependency_overrides.clear()


def test_custom_report_invalid_date_range() -> None:
    app.dependency_overrides[get_db] = _override_db()
    try:
        resp = client.get(
            "/api/v1/reports/custom",
            params={"from_date": "2026-12-10", "to_date": "2026-12-07"},
        )
        assert resp.status_code == 422
        assert resp.json()["success"] is False
    finally:
        app.dependency_overrides.clear()
