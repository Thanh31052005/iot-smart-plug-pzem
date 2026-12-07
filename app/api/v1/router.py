from fastapi import APIRouter

from app.api.v1 import (
    alerts,
    dashboard,
    devices,
    health,
    history,
    reports,
    schedules,
    settings,
    telemetry,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(telemetry.router)
api_router.include_router(devices.router)
api_router.include_router(alerts.router)
api_router.include_router(history.router)
api_router.include_router(settings.router)
api_router.include_router(schedules.router)
api_router.include_router(dashboard.router)
api_router.include_router(reports.router)
