from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.common import ApiResponse
from app.schemas.report import DashboardOverviewResponse
from app.services.report import ReportService

router = APIRouter(
    prefix="/dashboard",
    tags=["Dashboard"],
)


@router.get(
    "/overview",
    response_model=ApiResponse[DashboardOverviewResponse],
    status_code=status.HTTP_200_OK,
    summary="Get real-time device status and today's summary",
)
def get_dashboard_overview(
    device_id: int | None = Query(default=None, ge=1, description="Target device ID"),
    device_code: str | None = Query(
        default=None, min_length=1, max_length=64, description="Target device code"
    ),
    db: Session = Depends(get_db),
) -> ApiResponse[DashboardOverviewResponse]:
    """Return current hardware status, latest electrical metrics, and today's summary."""
    overview = ReportService.get_dashboard_overview(
        db,
        device_id=device_id,
        device_code=device_code.strip() if device_code else None,
    )
    return ApiResponse(
        success=True,
        message="Dashboard overview retrieved successfully.",
        data=overview,
    )
