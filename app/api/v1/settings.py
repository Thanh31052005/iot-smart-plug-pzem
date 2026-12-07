from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.common import ApiResponse
from app.schemas.setting import DeviceSettingResponse, DeviceSettingUpdate
from app.services.setting import SettingService

router = APIRouter(
    prefix="/settings",
    tags=["Settings"],
)


@router.get(
    "",
    response_model=ApiResponse[DeviceSettingResponse],
    status_code=status.HTTP_200_OK,
    summary="Get device configuration settings",
)
def get_device_settings(
    device_id: int | None = Query(default=None, ge=1, description="Target device ID"),
    device_code: str | None = Query(
        default=None, min_length=1, max_length=64, description="Target device code"
    ),
    db: Session = Depends(get_db),
) -> ApiResponse[DeviceSettingResponse]:
    """Retrieve threshold and billing configuration for a smart plug."""
    data = SettingService.get_settings(
        db,
        device_id=device_id,
        device_code=device_code.strip() if device_code else None,
    )
    return ApiResponse(
        success=True,
        message="Device settings retrieved successfully.",
        data=data,
    )


@router.put(
    "",
    response_model=ApiResponse[DeviceSettingResponse],
    status_code=status.HTTP_200_OK,
    summary="Update device configuration settings",
)
def update_device_settings(
    payload: DeviceSettingUpdate,
    db: Session = Depends(get_db),
) -> ApiResponse[DeviceSettingResponse]:
    """Update threshold and billing configuration for a smart plug."""
    data = SettingService.update_settings(db, payload)
    return ApiResponse(
        success=True,
        message="Device settings updated successfully.",
        data=data,
    )
