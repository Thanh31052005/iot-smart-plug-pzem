import os
from collections.abc import Generator
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import BigInteger, create_engine, event
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault("MYSQL_HOST", "localhost")
os.environ.setdefault("MYSQL_PORT", "3306")
os.environ.setdefault("MYSQL_USER", "test_user")
os.environ.setdefault("MYSQL_PASSWORD", "test_password")
os.environ.setdefault("MYSQL_DATABASE", "test_db")
os.environ["TELEGRAM_API_KEY"] = "test-telegram-secret"

from app.core.config import get_settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Device, DeviceSession, DeviceSetting  # noqa: E402

get_settings.cache_clear()


@compiles(BigInteger, "sqlite")
def _compile_big_integer_sqlite(_type, _compiler, **_kw) -> str:
    """Allow BigInteger primary keys to autoincrement on SQLite test DB."""
    return "INTEGER"


AUTH_HEADERS = {"X-API-Key": "test-telegram-secret"}


@pytest.fixture()
def test_db_session() -> Generator[Session, None, None]:
    """Create a fresh isolated in-memory SQLite database per test."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fk(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    with TestingSessionLocal() as db:
        device = Device(
            device_code="SMART_PLUG_001",
            device_name="Smart Plug 001",
            relay_status=False,
            wifi_status=False,
            pzem_status=False,
        )
        db.add(device)
        db.commit()
        db.refresh(device)

        setting = DeviceSetting(device_id=device.id)
        db.add(setting)
        db.commit()

        yield db

    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture()
def e2e_client(test_db_session: Session) -> Generator[TestClient, None, None]:
    def _override_get_db():
        yield test_db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def test_e2e_full_iot_lifecycle(e2e_client: TestClient, test_db_session: Session) -> None:
    # 1. Health & CORS preflight
    assert e2e_client.get("/api/v1/health").status_code == 200
    assert e2e_client.get("/api/v1/health/db").status_code == 200
    cors_resp = e2e_client.options(
        "/api/v1/dashboard/overview",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert cors_resp.status_code == 200
    assert "access-control-allow-origin" in cors_resp.headers

    # 2. Invalid types & invalid timestamps
    assert (
        e2e_client.post(
            "/api/v1/telemetry/readings",
            headers=AUTH_HEADERS,
            json={
                "device_code": "SMART_PLUG_001",
                "voltage": "not-a-number",
                "current": 1.0,
                "power": 220.0,
                "energy": 1.0,
            },
        ).status_code
        == 422
    )
    assert (
        e2e_client.post(
            "/api/v1/telemetry/readings",
            headers=AUTH_HEADERS,
            json={
                "device_code": "SMART_PLUG_001",
                "voltage": 220.0,
                "current": 1.0,
                "power": 220.0,
                "energy": 1.0,
                "recorded_at": "invalid-timestamp",
            },
        ).status_code
        == 422
    )

    # 3. Telemetry ingestion (including PZEM reset)
    now_utc = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    t1 = (now_utc - timedelta(minutes=30)).isoformat()
    t2 = (now_utc - timedelta(minutes=20)).isoformat()
    t3 = (now_utc - timedelta(minutes=10)).isoformat()

    for ts, v, c, p, e in [
        (t1, 220.0, 1.0, 220.0, 10.0),
        (t2, 220.0, 2.0, 440.0, 10.5),
        (t3, 220.0, 1.5, 330.0, 0.2),  # PZEM counter reset
    ]:
        r = e2e_client.post(
            "/api/v1/telemetry/readings",
            headers=AUTH_HEADERS,
            json={
                "device_code": "SMART_PLUG_001",
                "voltage": v,
                "current": c,
                "power": p,
                "energy": e,
                "recorded_at": ts,
            },
        )
        assert r.status_code == 201

    # 4. Device status update
    st = e2e_client.post(
        "/api/v1/devices/status",
        headers=AUTH_HEADERS,
        json={
            "device_code": "SMART_PLUG_001",
            "relay_status": True,
            "wifi_status": True,
            "pzem_status": True,
        },
    )
    assert st.status_code == 200
    assert st.json()["data"]["relay_status"] is True

    # 5. Events + deduplication
    ev_payload = {
        "device_code": "SMART_PLUG_001",
        "event_type": "RELAY_ON",
        "description": "E2E relay on",
        "event_id": "e2e-evt-1",
        "occurred_at": t1,
    }
    ev1 = e2e_client.post("/api/v1/devices/events", headers=AUTH_HEADERS, json=ev_payload)
    ev2 = e2e_client.post("/api/v1/devices/events", headers=AUTH_HEADERS, json=ev_payload)
    assert ev1.status_code == 201
    assert ev2.status_code == 200
    assert ev2.json()["data"]["duplicate"] is True

    # 6. Alerts + deduplication + history query
    al_payload = {
        "device_code": "SMART_PLUG_001",
        "event_id": "e2e-alert-1",
        "alert_type": "POWER_EXCEEDED",
        "severity": "CRITICAL",
        "message": "Overload",
        "value": 2600.0,
        "threshold": 2500.0,
        "occurred_at": t2,
    }
    al1 = e2e_client.post("/api/v1/alerts", headers=AUTH_HEADERS, json=al_payload)
    al2 = e2e_client.post("/api/v1/alerts", headers=AUTH_HEADERS, json=al_payload)
    assert al1.status_code == 201
    assert al2.status_code == 200
    assert al2.json()["data"]["duplicate"] is True

    hist_alerts = e2e_client.get("/api/v1/history/alerts", params={"alert_type": "POWER_EXCEEDED"})
    assert hist_alerts.status_code == 200
    assert hist_alerts.json()["data"]["total"] == 1

    hist_events = e2e_client.get("/api/v1/history/events", params={"event_type": "RELAY_ON"})
    assert hist_events.status_code == 200
    assert hist_events.json()["data"]["total"] == 1

    # 7. Settings & Schedules CRUD
    put_set = e2e_client.put(
        "/api/v1/settings",
        json={
            "max_power": 3000.0,
            "daily_budget": 60000.0,
            "electricity_price": 3000.0,
            "continuous_alert_minutes": 60,
        },
    )
    assert put_set.status_code == 200
    assert put_set.json()["data"]["max_power"] == "3000.00"

    sched = e2e_client.post(
        "/api/v1/schedules",
        json={
            "device_id": 1,
            "schedule_name": "E2E Schedule",
            "start_time": "22:00:00",
            "end_time": "06:00:00",
            "days_of_week": ["MON", "WED"],
            "is_enabled": True,
        },
    )
    assert sched.status_code == 201
    sid = sched.json()["data"]["id"]
    assert e2e_client.patch(f"/api/v1/schedules/{sid}/toggle").json()["data"]["is_enabled"] is False
    assert e2e_client.delete(f"/api/v1/schedules/{sid}").status_code == 200

    # 8. Add real device_session in test DB and verify Dashboard Overview & Reports
    test_db_session.add(
        DeviceSession(
            device_id=1,
            started_at=(now_utc - timedelta(minutes=30)).replace(tzinfo=None),
            ended_at=(now_utc - timedelta(minutes=10)).replace(tzinfo=None),
            start_energy=10.0,
            end_energy=10.5,
            consumed_energy=0.5,
            duration_seconds=1200,
        )
    )
    test_db_session.commit()

    ov = e2e_client.get("/api/v1/dashboard/overview")
    assert ov.status_code == 200
    ov_data = ov.json()["data"]
    assert ov_data["relay_status"] is True
    assert ov_data["today_energy"] == "0.7000"  # (10.5 - 10.0) + 0.2 reset
    assert ov_data["today_cost"] == "2100.00"
    assert ov_data["today_max_power"] == "440.00"
    assert ov_data["today_usage_seconds"] == 1200
    assert ov_data["today_activation_count"] == 1

    # Re-running daily report must remain idempotent (no double-counting)
    d1 = e2e_client.get("/api/v1/reports/daily").json()["data"]
    d2 = e2e_client.get("/api/v1/reports/daily").json()["data"]
    assert d1["total_energy"] == "0.7000"
    assert d2["total_energy"] == "0.7000"
