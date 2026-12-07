from datetime import datetime

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.db.session import get_db
from app.schemas.alert import AlertResponse, AlertSeverity, AlertType
from app.schemas.common import ApiResponse, PaginatedResponse
from app.schemas.device import DeviceEventResponse, DeviceEventType
from app.services.history import HistoryService

router = APIRouter(
    prefix="/history",
    tags=["History"],
)


def _validate_date_range(from_date: datetime | None, to_date: datetime | None) -> None:
    if from_date is not None and to_date is not None and from_date > to_date:
        raise AppException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            message="Invalid date range",
            detail="from_date must not be later than to_date.",
        )


@router.get(
    "/alerts",
    response_model=ApiResponse[PaginatedResponse[AlertResponse]],
    status_code=status.HTTP_200_OK,
    summary="Query paginated alert history",
)
def get_alerts_history(
    device_id: int | None = Query(default=None, ge=1, description="Filter by device ID"),
    device_code: str | None = Query(
        default=None, min_length=1, max_length=64, description="Filter by device code"
    ),
    alert_type: AlertType | None = Query(default=None, description="Filter by alert type"),
    severity: AlertSeverity | None = Query(default=None, description="Filter by severity"),
    from_date: datetime | None = Query(default=None, description="Start datetime (ISO 8601)"),
    to_date: datetime | None = Query(default=None, description="End datetime (ISO 8601)"),
    page: int = Query(default=1, ge=1, description="Page number"),
    page_size: int = Query(default=20, ge=1, le=100, description="Items per page"),
    db: Session = Depends(get_db),
) -> ApiResponse[PaginatedResponse[AlertResponse]]:
    """Return paginated alert history sorted newest first."""
    _validate_date_range(from_date, to_date)
    result = HistoryService.get_alerts_history(
        db,
        device_id=device_id,
        device_code=device_code.strip() if device_code else None,
        alert_type=alert_type.value if alert_type else None,
        severity=severity.value if severity else None,
        from_date=from_date,
        to_date=to_date,
        page=page,
        page_size=page_size,
    )
    return ApiResponse(
        success=True,
        message="Alert history retrieved successfully.",
        data=result,
    )


@router.get(
    "/events",
    response_model=ApiResponse[PaginatedResponse[DeviceEventResponse]],
    status_code=status.HTTP_200_OK,
    summary="Query paginated device event history",
)
def get_events_history(
    device_id: int | None = Query(default=None, ge=1, description="Filter by device ID"),
    device_code: str | None = Query(
        default=None, min_length=1, max_length=64, description="Filter by device code"
    ),
    event_type: DeviceEventType | None = Query(default=None, description="Filter by event type"),
    from_date: datetime | None = Query(default=None, description="Start datetime (ISO 8601)"),
    to_date: datetime | None = Query(default=None, description="End datetime (ISO 8601)"),
    page: int = Query(default=1, ge=1, description="Page number"),
    page_size: int = Query(default=20, ge=1, le=100, description="Items per page"),
    db: Session = Depends(get_db),
) -> ApiResponse[PaginatedResponse[DeviceEventResponse]]:
    """Return paginated device event history sorted newest first."""
    _validate_date_range(from_date, to_date)
    result = HistoryService.get_events_history(
        db,
        device_id=device_id,
        device_code=device_code.strip() if device_code else None,
        event_type=event_type.value if event_type else None,
        from_date=from_date,
        to_date=to_date,
        page=page,
        page_size=page_size,
    )
    return ApiResponse(
        success=True,
        message="Device event history retrieved successfully.",
        data=result,
    )
