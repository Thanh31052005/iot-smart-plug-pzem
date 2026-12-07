from fastapi import APIRouter, Body, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.common import ApiResponse
from app.schemas.schedule import (
    ScheduleCreate,
    ScheduleResponse,
    ScheduleToggle,
    ScheduleUpdate,
)
from app.services.schedule import ScheduleService

router = APIRouter(
    prefix="/schedules",
    tags=["Schedules"],
)


@router.get(
    "",
    response_model=ApiResponse[list[ScheduleResponse]],
    status_code=status.HTTP_200_OK,
    summary="List smart plug schedules",
)
def list_schedules(
    device_id: int | None = Query(default=None, ge=1, description="Filter by device ID"),
    device_code: str | None = Query(
        default=None, min_length=1, max_length=64, description="Filter by device code"
    ),
    is_enabled: bool | None = Query(default=None, description="Filter by enabled status"),
    db: Session = Depends(get_db),
) -> ApiResponse[list[ScheduleResponse]]:
    """Return all schedules matching optional filters."""
    items = ScheduleService.list_schedules(
        db,
        device_id=device_id,
        device_code=device_code.strip() if device_code else None,
        is_enabled=is_enabled,
    )
    return ApiResponse(
        success=True,
        message="Schedules retrieved successfully.",
        data=items,
    )


@router.post(
    "",
    response_model=ApiResponse[ScheduleResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create a new smart plug schedule",
)
def create_schedule(
    payload: ScheduleCreate,
    db: Session = Depends(get_db),
) -> ApiResponse[ScheduleResponse]:
    """Create and persist a smart plug schedule (storage only)."""
    created = ScheduleService.create_schedule(db, payload)
    return ApiResponse(
        success=True,
        message="Schedule created successfully.",
        data=created,
    )


@router.get(
    "/{schedule_id}",
    response_model=ApiResponse[ScheduleResponse],
    status_code=status.HTTP_200_OK,
    summary="Get schedule by ID",
)
def get_schedule(
    schedule_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
) -> ApiResponse[ScheduleResponse]:
    """Retrieve a single schedule by its ID."""
    schedule = ScheduleService.get_schedule(db, schedule_id)
    return ApiResponse(
        success=True,
        message="Schedule retrieved successfully.",
        data=schedule,
    )


@router.put(
    "/{schedule_id}",
    response_model=ApiResponse[ScheduleResponse],
    status_code=status.HTTP_200_OK,
    summary="Update schedule by ID",
)
def update_schedule(
    payload: ScheduleUpdate,
    schedule_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
) -> ApiResponse[ScheduleResponse]:
    """Update an existing smart plug schedule."""
    updated = ScheduleService.update_schedule(db, schedule_id, payload)
    return ApiResponse(
        success=True,
        message="Schedule updated successfully.",
        data=updated,
    )


@router.delete(
    "/{schedule_id}",
    response_model=ApiResponse[dict[str, int]],
    status_code=status.HTTP_200_OK,
    summary="Delete schedule by ID",
)
def delete_schedule(
    schedule_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, int]]:
    """Delete an existing smart plug schedule."""
    deleted_id = ScheduleService.delete_schedule(db, schedule_id)
    return ApiResponse(
        success=True,
        message="Schedule deleted successfully.",
        data={"id": deleted_id},
    )


@router.patch(
    "/{schedule_id}/toggle",
    response_model=ApiResponse[ScheduleResponse],
    status_code=status.HTTP_200_OK,
    summary="Toggle or set schedule enabled status",
)
def toggle_schedule(
    schedule_id: int = Path(..., ge=1),
    payload: ScheduleToggle | None = Body(default=None),
    db: Session = Depends(get_db),
) -> ApiResponse[ScheduleResponse]:
    """Enable, disable, or invert a schedule's is_enabled flag."""
    updated = ScheduleService.toggle_schedule(db, schedule_id, payload)
    return ApiResponse(
        success=True,
        message="Schedule status updated successfully.",
        data=updated,
    )
