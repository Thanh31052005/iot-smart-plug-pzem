import os
from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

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


# -------------------------
# Alert Ingestion Tests
# -------------------------


def test_create_alert_success() -> None:
    app.dependency_overrides[get_db] = _override_db()
    fake_device = SimpleNamespace(id=1, device_code="SMART_PLUG_001")
    fake_alert = SimpleNamespace(
        id=10,
        device_id=1,
        event_id="alert-evt-001",
        alert_type="POWER_EXCEEDED",
        severity="CRITICAL",
        message="Power exceeded 2500W threshold",
        value=Decimal("2650.5000"),
        threshold=Decimal("2500.0000"),
        occurred_at=datetime(2026, 12, 7, 9, 30, 0),
        acknowledged=False,
    )
    try:
        with (
            patch("app.services.device.DeviceRepository.get_by_code", return_value=fake_device),
            patch(
                "app.services.alert.AlertRepository.get_by_device_and_event_id",
                return_value=None,
            ),
            patch("app.services.alert.AlertRepository.create_alert", return_value=fake_alert),
        ):
            response = client.post(
                "/api/v1/alerts",
                headers=AUTH_HEADERS,
                json={
                    "device_code": "SMART_PLUG_001",
                    "event_id": "alert-evt-001",
                    "alert_type": "POWER_EXCEEDED",
                    "severity": "CRITICAL",
                    "message": "Power exceeded 2500W threshold",
                    "value": "2650.50",
                    "threshold": "2500.00",
                    "occurred_at": "2026-12-07T09:30:00Z",
                },
            )
        assert response.status_code == 201
        body = response.json()
        assert body["success"] is True
        assert body["data"]["id"] == 10
        assert body["data"]["duplicate"] is False
        assert body["data"]["alert_type"] == "POWER_EXCEEDED"
    finally:
        app.dependency_overrides.clear()


def test_create_alert_missing_required_fields() -> None:
    app.dependency_overrides[get_db] = _override_db()
    try:
        response = client.post(
            "/api/v1/alerts",
            headers=AUTH_HEADERS,
            json={
                "device_code": "SMART_PLUG_001",
                "alert_type": "POWER_EXCEEDED",
            },
        )
        assert response.status_code == 422
        assert response.json()["success"] is False
    finally:
        app.dependency_overrides.clear()


def test_create_alert_invalid_alert_type() -> None:
    app.dependency_overrides[get_db] = _override_db()
    try:
        response = client.post(
            "/api/v1/alerts",
            headers=AUTH_HEADERS,
            json={
                "device_code": "SMART_PLUG_001",
                "event_id": "alert-evt-bad",
                "alert_type": "INVALID_TYPE",
                "severity": "WARNING",
                "message": "Bad alert type",
            },
        )
        assert response.status_code == 422
        assert response.json()["success"] is False
    finally:
        app.dependency_overrides.clear()


def test_create_alert_device_not_found() -> None:
    app.dependency_overrides[get_db] = _override_db()
    try:
        with patch("app.services.device.DeviceRepository.get_by_code", return_value=None):
            response = client.post(
                "/api/v1/alerts",
                headers=AUTH_HEADERS,
                json={
                    "device_code": "UNKNOWN_PLUG",
                    "event_id": "alert-evt-404",
                    "alert_type": "WIFI_DISCONNECTED",
                    "severity": "WARNING",
                    "message": "Wi-Fi lost",
                },
            )
        assert response.status_code == 404
        assert response.json()["error"] == "Device not found"
    finally:
        app.dependency_overrides.clear()


def test_create_alert_invalid_api_key() -> None:
    app.dependency_overrides[get_db] = _override_db()
    try:
        response = client.post(
            "/api/v1/alerts",
            headers={"X-API-Key": "wrong-key"},
            json={
                "device_code": "SMART_PLUG_001",
                "event_id": "alert-evt-401",
                "alert_type": "WIFI_DISCONNECTED",
                "severity": "WARNING",
                "message": "Wi-Fi lost",
            },
        )
        assert response.status_code == 401
        assert response.json()["success"] is False
    finally:
        app.dependency_overrides.clear()


def test_create_alert_duplicate_event_id() -> None:
    app.dependency_overrides[get_db] = _override_db()
    fake_device = SimpleNamespace(id=1, device_code="SMART_PLUG_001")
    fake_alert = SimpleNamespace(
        id=10,
        device_id=1,
        event_id="alert-evt-dup",
        alert_type="PZEM_ERROR",
        severity="CRITICAL",
        message="PZEM read timeout",
        value=None,
        threshold=None,
        occurred_at=datetime(2026, 12, 7, 9, 30, 0),
        acknowledged=False,
    )
    try:
        with (
            patch("app.services.device.DeviceRepository.get_by_code", return_value=fake_device),
            patch(
                "app.services.alert.AlertRepository.get_by_device_and_event_id",
                return_value=fake_alert,
            ),
        ):
            response = client.post(
                "/api/v1/alerts",
                headers=AUTH_HEADERS,
                json={
                    "device_code": "SMART_PLUG_001",
                    "event_id": "alert-evt-dup",
                    "alert_type": "PZEM_ERROR",
                    "severity": "CRITICAL",
                    "message": "PZEM read timeout",
                },
            )
        assert response.status_code == 200
        body = response.json()
        assert body["success"] is True
        assert body["data"]["duplicate"] is True
        assert body["data"]["id"] == 10
    finally:
        app.dependency_overrides.clear()


# -------------------------
# Alert History Query Tests
# -------------------------


def test_get_alerts_history_filter_and_pagination() -> None:
    app.dependency_overrides[get_db] = _override_db()
    fake_alert = SimpleNamespace(
        id=15,
        device_id=1,
        event_id="alert-evt-015",
        alert_type="POWER_EXCEEDED",
        severity="CRITICAL",
        message="Overload",
        value=Decimal("2600.0000"),
        threshold=Decimal("2500.0000"),
        occurred_at=datetime(2026, 12, 7, 10, 0, 0),
        acknowledged=False,
    )
    try:
        with patch(
            "app.services.history.AlertRepository.list_alerts",
            return_value=([(fake_alert, "SMART_PLUG_001")], 25),
        ) as mock_list:
            response = client.get(
                "/api/v1/history/alerts",
                params={
                    "device_code": "SMART_PLUG_001",
                    "alert_type": "POWER_EXCEEDED",
                    "severity": "CRITICAL",
                    "from_date": "2026-12-07T00:00:00Z",
                    "to_date": "2026-12-07T23:59:59Z",
                    "page": 2,
                    "page_size": 10,
                },
            )
        assert response.status_code == 200
        body = response.json()
        assert body["success"] is True
        data = body["data"]
        assert data["total"] == 25
        assert data["page"] == 2
        assert data["page_size"] == 10
        assert data["total_pages"] == 3
        assert len(data["items"]) == 1
        assert data["items"][0]["alert_type"] == "POWER_EXCEEDED"
        mock_list.assert_called_once()
        call_kwargs = mock_list.call_args.kwargs
        assert call_kwargs["alert_type"] == "POWER_EXCEEDED"
        assert call_kwargs["from_date"] == datetime(2026, 12, 7, 0, 0, 0)
        assert call_kwargs["to_date"] == datetime(2026, 12, 7, 23, 59, 59)
    finally:
        app.dependency_overrides.clear()


# -------------------------
# Event Ingestion & History Tests
# -------------------------


def test_create_device_event_invalid_event_type() -> None:
    app.dependency_overrides[get_db] = _override_db()
    try:
        response = client.post(
            "/api/v1/devices/events",
            headers=AUTH_HEADERS,
            json={
                "device_code": "SMART_PLUG_001",
                "event_type": "UNKNOWN_EVENT",
                "event_id": "evt-bad-type",
            },
        )
        assert response.status_code == 422
        assert response.json()["success"] is False
    finally:
        app.dependency_overrides.clear()


def test_create_device_event_device_not_found() -> None:
    app.dependency_overrides[get_db] = _override_db()
    try:
        with patch("app.services.device.DeviceRepository.get_by_code", return_value=None):
            response = client.post(
                "/api/v1/devices/events",
                headers=AUTH_HEADERS,
                json={
                    "device_code": "NON_EXISTENT",
                    "event_type": "SESSION_STARTED",
                    "event_id": "evt-404",
                },
            )
        assert response.status_code == 404
        assert response.json()["error"] == "Device not found"
    finally:
        app.dependency_overrides.clear()


def test_get_events_history_filter_and_pagination() -> None:
    app.dependency_overrides[get_db] = _override_db()
    fake_event = SimpleNamespace(
        id=21,
        device_id=1,
        event_id="evt-021",
        event_type="SESSION_STARTED",
        description="Session started",
        event_metadata={"source": "telegram"},
        occurred_at=datetime(2026, 12, 7, 11, 0, 0),
    )
    try:
        with patch(
            "app.services.history.DeviceRepository.list_events",
            return_value=([(fake_event, "SMART_PLUG_001")], 12),
        ) as mock_list:
            response = client.get(
                "/api/v1/history/events",
                params={
                    "device_code": "SMART_PLUG_001",
                    "event_type": "SESSION_STARTED",
                    "from_date": "2026-12-07T00:00:00Z",
                    "to_date": "2026-12-07T23:59:59Z",
                    "page": 1,
                    "page_size": 5,
                },
            )
        assert response.status_code == 200
        body = response.json()
        assert body["success"] is True
        data = body["data"]
        assert data["total"] == 12
        assert data["page"] == 1
        assert data["page_size"] == 5
        assert data["total_pages"] == 3
        assert len(data["items"]) == 1
        assert data["items"][0]["event_type"] == "SESSION_STARTED"
        mock_list.assert_called_once()
    finally:
        app.dependency_overrides.clear()
