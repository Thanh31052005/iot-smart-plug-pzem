from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.security import verify_telegram_api_key
from app.db.session import get_db
from app.schemas.common import ApiResponse
from app.schemas.device import (
    DeviceEventCreate,
    DeviceEventResponse,
    DeviceStatusResponse,
    DeviceStatusUpdate,
)
from app.services.device import DeviceService

router = APIRouter(
    prefix="/devices",
    tags=["Devices"],
    dependencies=[Depends(verify_telegram_api_key)],
)


@router.post(
    "/status",
    response_model=ApiResponse[DeviceStatusResponse],
    status_code=status.HTTP_200_OK,
    summary="Update smart plug device status",
)
def update_device_status(
    payload: DeviceStatusUpdate,
    db: Session = Depends(get_db),
) -> ApiResponse[DeviceStatusResponse]:
    """Update relay, Wi-Fi, and PZEM status flags for a smart plug."""
    updated = DeviceService.update_status(db, payload)
    return ApiResponse(
        success=True,
        message="Device status updated successfully.",
        data=updated,
    )


@router.post(
    "/events",
    response_model=ApiResponse[DeviceEventResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Record device event with idempotency support",
)
def create_device_event(
    payload: DeviceEventCreate,
    response: Response,
    db: Session = Depends(get_db),
) -> ApiResponse[DeviceEventResponse]:
    """Record a device event, deduplicating by (device_code, event_id) when provided."""
    created, event_data = DeviceService.record_event(db, payload)
    if not created:
        response.status_code = status.HTTP_200_OK
        return ApiResponse(
            success=True,
            message="Duplicate event ignored (idempotent).",
            data=event_data,
        )
    return ApiResponse(
        success=True,
        message="Device event recorded successfully.",
        data=event_data,
    )
