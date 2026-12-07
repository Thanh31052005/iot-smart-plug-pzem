import os
from datetime import datetime, time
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

client = TestClient(app)


def _override_db():
    mock_db = MagicMock()

    def _gen():
        yield mock_db

    return _gen


# -------------------------
# Device Settings Tests
# -------------------------


def test_get_and_update_settings_success() -> None:
    app.dependency_overrides[get_db] = _override_db()
    fake_device = SimpleNamespace(id=1, device_code="SMART_PLUG_001")
    fake_setting = SimpleNamespace(
        id=1,
        device_id=1,
        max_power=Decimal("3000.00"),
        daily_budget=Decimal("60000.00"),
        electricity_price=Decimal("3200.00"),
        continuous_alert_minutes=90,
        updated_at=datetime(2026, 12, 7, 12, 0, 0),
    )
    try:
        with (
            patch("app.services.device.DeviceRepository.get_by_code", return_value=fake_device),
            patch("app.services.setting.SettingRepository.get_by_device_id", return_value=fake_setting),
        ):
            get_resp = client.get("/api/v1/settings")
        assert get_resp.status_code == 200
        assert get_resp.json()["data"]["max_power"] == "3000.00"

        with (
            patch("app.services.device.DeviceRepository.get_by_code", return_value=fake_device),
            patch("app.services.setting.SettingRepository.upsert_setting", return_value=fake_setting),
        ):
            put_resp = client.put(
                "/api/v1/settings",
                json={
                    "max_power": "3000.00",
                    "daily_budget": "60000.00",
                    "electricity_price": "3200.00",
                    "continuous_alert_minutes": 90,
                },
            )
        assert put_resp.status_code == 200
        body = put_resp.json()
        assert body["success"] is True
        assert body["data"]["electricity_price"] == "3200.00"
    finally:
        app.dependency_overrides.clear()


def test_update_settings_invalid_values() -> None:
    app.dependency_overrides[get_db] = _override_db()
    try:
        resp = client.put(
            "/api/v1/settings",
            json={
                "max_power": -100,
                "daily_budget": -50,
                "electricity_price": 3000,
                "continuous_alert_minutes": -1,
            },
        )
        assert resp.status_code == 422
        assert resp.json()["success"] is False
    finally:
        app.dependency_overrides.clear()


def test_get_settings_device_not_found() -> None:
    app.dependency_overrides[get_db] = _override_db()
    try:
        with patch("app.services.device.DeviceRepository.get_by_id", return_value=None):
            resp = client.get("/api/v1/settings", params={"device_id": 999})
        assert resp.status_code == 404
        assert resp.json()["error"] == "Device not found"
    finally:
        app.dependency_overrides.clear()


# -------------------------
# Schedule Tests
# -------------------------


def test_create_overnight_schedule_success() -> None:
    app.dependency_overrides[get_db] = _override_db()
    fake_device = SimpleNamespace(id=1, device_code="SMART_PLUG_001")
    fake_schedule = SimpleNamespace(
        id=5,
        device_id=1,
        schedule_name="Night Lamp",
        start_time=time(22, 0, 0),
        end_time=time(6, 0, 0),
        days_of_week=["MON", "TUE", "FRI"],
        is_enabled=True,
        created_at=datetime(2026, 12, 7, 12, 0, 0),
        updated_at=datetime(2026, 12, 7, 12, 0, 0),
    )
    try:
        with (
            patch("app.services.device.DeviceRepository.get_by_id", return_value=fake_device),
            patch("app.services.schedule.ScheduleRepository.create_schedule", return_value=fake_schedule),
        ):
            resp = client.post(
                "/api/v1/schedules",
                json={
                    "device_id": 1,
                    "schedule_name": "Night Lamp",
                    "start_time": "22:00:00",
                    "end_time": "06:00:00",
                    "days_of_week": ["MON", "TUE", "FRI"],
                    "is_enabled": True,
                },
            )
        assert resp.status_code == 201
        data = resp.json()["data"]
        assert data["id"] == 5
        assert data["is_overnight"] is True
        assert data["days_of_week"] == ["MON", "TUE", "FRI"]
    finally:
        app.dependency_overrides.clear()


def test_create_schedule_invalid_time_and_days() -> None:
    app.dependency_overrides[get_db] = _override_db()
    try:
        equal_time_resp = client.post(
            "/api/v1/schedules",
            json={
                "device_id": 1,
                "schedule_name": "Zero Duration",
                "start_time": "08:00:00",
                "end_time": "08:00:00",
                "days_of_week": ["MON"],
            },
        )
        assert equal_time_resp.status_code == 422

        bad_day_resp = client.post(
            "/api/v1/schedules",
            json={
                "device_id": 1,
                "schedule_name": "Bad Day",
                "start_time": "08:00:00",
                "end_time": "09:00:00",
                "days_of_week": ["FUNDAY"],
            },
        )
        assert bad_day_resp.status_code == 422
    finally:
        app.dependency_overrides.clear()


def test_create_schedule_device_not_found() -> None:
    app.dependency_overrides[get_db] = _override_db()
    try:
        with patch("app.services.device.DeviceRepository.get_by_id", return_value=None):
            resp = client.post(
                "/api/v1/schedules",
                json={
                    "device_id": 999,
                    "schedule_name": "Morning",
                    "start_time": "06:00:00",
                    "end_time": "07:00:00",
                    "days_of_week": ["MON"],
                },
            )
        assert resp.status_code == 404
        assert resp.json()["error"] == "Device not found"
    finally:
        app.dependency_overrides.clear()


def test_list_update_toggle_delete_schedules() -> None:
    app.dependency_overrides[get_db] = _override_db()
    fake_schedule = SimpleNamespace(
        id=5,
        device_id=1,
        schedule_name="Morning Fan",
        start_time=time(7, 0, 0),
        end_time=time(9, 0, 0),
        days_of_week=["MON", "WED"],
        is_enabled=True,
        created_at=datetime(2026, 12, 7, 12, 0, 0),
        updated_at=datetime(2026, 12, 7, 12, 0, 0),
    )
    toggled_schedule = SimpleNamespace(**{**fake_schedule.__dict__, "is_enabled": False})
    try:
        with patch(
            "app.services.schedule.ScheduleRepository.list_schedules",
            return_value=[(fake_schedule, "SMART_PLUG_001")],
        ):
            list_resp = client.get("/api/v1/schedules")
        assert list_resp.status_code == 200
        assert len(list_resp.json()["data"]) == 1

        with (
            patch(
                "app.services.schedule.ScheduleRepository.get_by_id_with_device_code",
                return_value=(fake_schedule, "SMART_PLUG_001"),
            ),
            patch(
                "app.services.schedule.ScheduleRepository.update_schedule",
                return_value=fake_schedule,
            ),
        ):
            put_resp = client.put(
                "/api/v1/schedules/5",
                json={
                    "schedule_name": "Morning Fan",
                    "start_time": "07:00:00",
                    "end_time": "09:00:00",
                    "days_of_week": ["MON", "WED"],
                    "is_enabled": True,
                },
            )
        assert put_resp.status_code == 200
        assert put_resp.json()["data"]["schedule_name"] == "Morning Fan"

        with (
            patch(
                "app.services.schedule.ScheduleRepository.get_by_id_with_device_code",
                return_value=(fake_schedule, "SMART_PLUG_001"),
            ),
            patch(
                "app.services.schedule.ScheduleRepository.set_enabled",
                return_value=toggled_schedule,
            ),
        ):
            toggle_resp = client.patch("/api/v1/schedules/5/toggle")
        assert toggle_resp.status_code == 200
        assert toggle_resp.json()["data"]["is_enabled"] is False

        with (
            patch(
                "app.services.schedule.ScheduleRepository.get_by_id_with_device_code",
                return_value=(fake_schedule, "SMART_PLUG_001"),
            ),
            patch("app.services.schedule.ScheduleRepository.delete_schedule"),
        ):
            del_resp = client.delete("/api/v1/schedules/5")
        assert del_resp.status_code == 200
        assert del_resp.json()["data"]["id"] == 5
    finally:
        app.dependency_overrides.clear()


def test_schedule_not_found_returns_404() -> None:
    app.dependency_overrides[get_db] = _override_db()
    try:
        with patch(
            "app.services.schedule.ScheduleRepository.get_by_id_with_device_code",
            return_value=None,
        ):
            assert client.get("/api/v1/schedules/999").status_code == 404
            assert client.patch("/api/v1/schedules/999/toggle").status_code == 404
            assert client.delete("/api/v1/schedules/999").status_code == 404
    finally:
        app.dependency_overrides.clear()
