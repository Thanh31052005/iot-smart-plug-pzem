import os
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

# Provide test environment defaults before importing app modules.
os.environ.setdefault("MYSQL_HOST", "localhost")
os.environ.setdefault("MYSQL_PORT", "3306")
os.environ.setdefault("MYSQL_USER", "test_user")
os.environ.setdefault("MYSQL_PASSWORD", "test_password")
os.environ.setdefault("MYSQL_DATABASE", "test_db")
os.environ["TELEGRAM_API_KEY"] = "test-telegram-secret"

from app.core.config import get_settings  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.main import app  # noqa: E402

get_settings.cache_clear()
client = TestClient(app)
AUTH_HEADERS = {"X-API-Key": "test-telegram-secret"}


def _override_db():
    mock_db = MagicMock()

    def _gen():
        yield mock_db

    return _gen


def test_ingestion_requires_valid_api_key() -> None:
    app.dependency_overrides[get_db] = _override_db()
    try:
        r1 = client.post(
            "/api/v1/telemetry/readings",
            json={
                "device_code": "SMART_PLUG_001",
                "voltage": 220.5,
                "current": 1.2,
                "power": 264.6,
                "energy": 10.5,
            },
        )
        r2 = client.post(
            "/api/v1/devices/status",
            headers={"X-API-Key": "wrong-key"},
            json={
                "device_code": "SMART_PLUG_001",
                "relay_status": True,
                "wifi_status": True,
                "pzem_status": True,
            },
        )
        r3 = client.post(
            "/api/v1/devices/events",
            json={
                "device_code": "SMART_PLUG_001",
                "event_type": "RELAY_ON",
            },
        )
        assert r1.status_code == 401
        assert r2.status_code == 401
        assert r3.status_code == 401
        assert r1.json()["success"] is False
    finally:
        app.dependency_overrides.clear()


def test_create_power_reading_success() -> None:
    app.dependency_overrides[get_db] = _override_db()
    fake_device = SimpleNamespace(id=1, device_code="SMART_PLUG_001")
    fake_reading = SimpleNamespace(
        id=101,
        device_id=1,
        voltage=Decimal("220.50"),
        current=Decimal("1.250"),
        power=Decimal("275.63"),
        energy=Decimal("12.3450"),
        recorded_at=datetime(2026, 12, 7, 9, 30, 0),
    )

    try:
        with (
            patch("app.services.telemetry.DeviceRepository.get_by_code", return_value=fake_device),
            patch(
                "app.services.telemetry.TelemetryRepository.create_reading",
                return_value=fake_reading,
            ),
        ):
            response = client.post(
                "/api/v1/telemetry/readings",
                headers=AUTH_HEADERS,
                json={
                    "device_code": "SMART_PLUG_001",
                    "voltage": "220.50",
                    "current": "1.250",
                    "power": "275.63",
                    "energy": "12.3450",
                    "recorded_at": "2026-12-07T09:30:00Z",
                },
            )
        assert response.status_code == 201
        body = response.json()
        assert body["success"] is True
        assert body["data"]["id"] == 101
        assert body["data"]["device_code"] == "SMART_PLUG_001"
    finally:
        app.dependency_overrides.clear()


def test_create_power_reading_device_not_found() -> None:
    app.dependency_overrides[get_db] = _override_db()
    try:
        with patch("app.services.telemetry.DeviceRepository.get_by_code", return_value=None):
            response = client.post(
                "/api/v1/telemetry/readings",
                headers=AUTH_HEADERS,
                json={
                    "device_code": "UNKNOWN_PLUG",
                    "voltage": 220.0,
                    "current": 1.0,
                    "power": 220.0,
                    "energy": 1.0,
                },
            )
        assert response.status_code == 404
        assert response.json()["success"] is False
        assert response.json()["error"] == "Device not found"
    finally:
        app.dependency_overrides.clear()


def test_create_power_reading_validation_error() -> None:
    app.dependency_overrides[get_db] = _override_db()
    try:
        response = client.post(
            "/api/v1/telemetry/readings",
            headers=AUTH_HEADERS,
            json={
                "device_code": "SMART_PLUG_001",
                "voltage": -10.0,
                "current": 1.0,
                "power": 220.0,
                "energy": 1.0,
            },
        )
        assert response.status_code == 422
        assert response.json()["success"] is False
    finally:
        app.dependency_overrides.clear()


def test_update_device_status_success() -> None:
    app.dependency_overrides[get_db] = _override_db()
    fake_device = SimpleNamespace(
        id=1,
        device_code="SMART_PLUG_001",
        device_name="Smart Plug 001",
        relay_status=True,
        wifi_status=True,
        pzem_status=True,
        updated_at=datetime(2026, 12, 7, 9, 30, 0),
    )

    try:
        with (
            patch("app.services.device.DeviceRepository.get_by_code", return_value=fake_device),
            patch("app.services.device.DeviceRepository.update_status", return_value=fake_device),
        ):
            response = client.post(
                "/api/v1/devices/status",
                headers=AUTH_HEADERS,
                json={
                    "device_code": "SMART_PLUG_001",
                    "relay_status": True,
                    "wifi_status": True,
                    "pzem_status": True,
                    "occurred_at": "2026-12-07T09:30:00Z",
                },
            )
        assert response.status_code == 200
        body = response.json()
        assert body["success"] is True
        assert body["data"]["relay_status"] is True
    finally:
        app.dependency_overrides.clear()


def test_create_device_event_and_deduplication() -> None:
    app.dependency_overrides[get_db] = _override_db()
    fake_device = SimpleNamespace(id=1, device_code="SMART_PLUG_001")
    fake_event = SimpleNamespace(
        id=55,
        device_id=1,
        event_id="tg-evt-001",
        event_type="RELAY_ON",
        description="Turned on via Telegram",
        event_metadata={"chat_id": 999},
        occurred_at=datetime.now(timezone.utc).replace(tzinfo=None),
    )

    try:
        with (
            patch("app.services.device.DeviceRepository.get_by_code", return_value=fake_device),
            patch(
                "app.services.device.DeviceRepository.get_event_by_device_and_event_id",
                return_value=None,
            ),
            patch("app.services.device.DeviceRepository.create_event", return_value=fake_event),
        ):
            first = client.post(
                "/api/v1/devices/events",
                headers=AUTH_HEADERS,
                json={
                    "device_code": "SMART_PLUG_001",
                    "event_type": "RELAY_ON",
                    "description": "Turned on via Telegram",
                    "metadata": {"chat_id": 999},
                    "event_id": "tg-evt-001",
                },
            )
        assert first.status_code == 201
        assert first.json()["data"]["duplicate"] is False

        with (
            patch("app.services.device.DeviceRepository.get_by_code", return_value=fake_device),
            patch(
                "app.services.device.DeviceRepository.get_event_by_device_and_event_id",
                return_value=fake_event,
            ),
        ):
            second = client.post(
                "/api/v1/devices/events",
                headers=AUTH_HEADERS,
                json={
                    "device_code": "SMART_PLUG_001",
                    "event_type": "RELAY_ON",
                    "event_id": "tg-evt-001",
                },
            )
        assert second.status_code == 200
        assert second.json()["data"]["duplicate"] is True
        assert second.json()["data"]["id"] == 55
    finally:
        app.dependency_overrides.clear()


def test_openapi_includes_ingestion_endpoints_and_security() -> None:
    response = client.get("/openapi.json")
    assert response.status_code == 200
    spec = response.json()
    assert "/api/v1/telemetry/readings" in spec["paths"]
    assert "/api/v1/devices/status" in spec["paths"]
    assert "/api/v1/devices/events" in spec["paths"]
    assert "APIKeyHeader" in spec["components"]["securitySchemes"]
