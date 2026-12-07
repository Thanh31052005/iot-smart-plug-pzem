from datetime import date

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.db.session import get_db
from app.schemas.common import ApiResponse
from app.schemas.report import (
    ActivationChartResponse,
    EnergyReportResponse,
    PowerChartResponse,
    UsageChartResponse,
)
from app.services.report import ReportService
from app.utils.datetime import vn_today

router = APIRouter(
    prefix="/reports",
    tags=["Reports"],
)

MAX_RANGE_DAYS = 366


def _validate_custom_dates(from_date: date | None, to_date: date | None) -> tuple[date, date]:
    today = vn_today()
    start = from_date or today
    end = to_date or today
    if start > end:
        raise AppException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            message="Invalid date range",
            detail="from_date must not be later than to_date.",
        )
    if (end - start).days > MAX_RANGE_DAYS:
        raise AppException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            message="Date range too large",
            detail=f"Date range must not exceed {MAX_RANGE_DAYS} days.",
        )
    return start, end


@router.get(
    "/daily",
    response_model=ApiResponse[EnergyReportResponse],
    status_code=status.HTTP_200_OK,
    summary="Get daily energy report",
)
def get_daily_report(
    report_date: date | None = Query(
        default=None, alias="date", description="Report date (YYYY-MM-DD, Asia/Ho_Chi_Minh)"
    ),
    device_id: int | None = Query(default=None, ge=1),
    device_code: str | None = Query(default=None, min_length=1, max_length=64),
    db: Session = Depends(get_db),
) -> ApiResponse[EnergyReportResponse]:
    """Return energy, cost, max power, usage duration, and activations for a day."""
    data = ReportService.get_daily_report(
        db,
        report_date=report_date,
        device_id=device_id,
        device_code=device_code.strip() if device_code else None,
    )
    return ApiResponse(success=True, message="Daily report retrieved successfully.", data=data)


@router.get(
    "/yesterday",
    response_model=ApiResponse[EnergyReportResponse],
    status_code=status.HTTP_200_OK,
    summary="Get yesterday's energy report",
)
def get_yesterday_report(
    device_id: int | None = Query(default=None, ge=1),
    device_code: str | None = Query(default=None, min_length=1, max_length=64),
    db: Session = Depends(get_db),
) -> ApiResponse[EnergyReportResponse]:
    """Return energy report for yesterday in Asia/Ho_Chi_Minh timezone."""
    data = ReportService.get_yesterday_report(
        db,
        device_id=device_id,
        device_code=device_code.strip() if device_code else None,
    )
    return ApiResponse(
        success=True, message="Yesterday report retrieved successfully.", data=data
    )


@router.get(
    "/monthly",
    response_model=ApiResponse[EnergyReportResponse],
    status_code=status.HTTP_200_OK,
    summary="Get monthly energy report with daily breakdown",
)
def get_monthly_report(
    year: int | None = Query(default=None, ge=2000, le=2100),
    month: int | None = Query(default=None, ge=1, le=12),
    device_id: int | None = Query(default=None, ge=1),
    device_code: str | None = Query(default=None, min_length=1, max_length=64),
    db: Session = Depends(get_db),
) -> ApiResponse[EnergyReportResponse]:
    """Return monthly energy report with daily breakdown."""
    today = vn_today()
    data = ReportService.get_monthly_report(
        db,
        year=year or today.year,
        month=month or today.month,
        device_id=device_id,
        device_code=device_code.strip() if device_code else None,
    )
    return ApiResponse(success=True, message="Monthly report retrieved successfully.", data=data)


@router.get(
    "/quarterly",
    response_model=ApiResponse[EnergyReportResponse],
    status_code=status.HTTP_200_OK,
    summary="Get quarterly energy report with daily breakdown",
)
def get_quarterly_report(
    year: int | None = Query(default=None, ge=2000, le=2100),
    quarter: int | None = Query(default=None, ge=1, le=4),
    device_id: int | None = Query(default=None, ge=1),
    device_code: str | None = Query(default=None, min_length=1, max_length=64),
    db: Session = Depends(get_db),
) -> ApiResponse[EnergyReportResponse]:
    """Return quarterly energy report with daily breakdown."""
    today = vn_today()
    current_quarter = ((today.month - 1) // 3) + 1
    data = ReportService.get_quarterly_report(
        db,
        year=year or today.year,
        quarter=quarter or current_quarter,
        device_id=device_id,
        device_code=device_code.strip() if device_code else None,
    )
    return ApiResponse(
        success=True, message="Quarterly report retrieved successfully.", data=data
    )


@router.get(
    "/yearly",
    response_model=ApiResponse[EnergyReportResponse],
    status_code=status.HTTP_200_OK,
    summary="Get yearly energy report with monthly breakdown",
)
def get_yearly_report(
    year: int | None = Query(default=None, ge=2000, le=2100),
    device_id: int | None = Query(default=None, ge=1),
    device_code: str | None = Query(default=None, min_length=1, max_length=64),
    db: Session = Depends(get_db),
) -> ApiResponse[EnergyReportResponse]:
    """Return yearly energy report aggregated by month."""
    today = vn_today()
    data = ReportService.get_yearly_report(
        db,
        year=year or today.year,
        device_id=device_id,
        device_code=device_code.strip() if device_code else None,
    )
    return ApiResponse(success=True, message="Yearly report retrieved successfully.", data=data)


@router.get(
    "/custom",
    response_model=ApiResponse[EnergyReportResponse],
    status_code=status.HTTP_200_OK,
    summary="Get custom date-range energy report",
)
def get_custom_report(
    from_date: date = Query(..., description="Start date (YYYY-MM-DD)"),
    to_date: date = Query(..., description="End date (YYYY-MM-DD)"),
    device_id: int | None = Query(default=None, ge=1),
    device_code: str | None = Query(default=None, min_length=1, max_length=64),
    db: Session = Depends(get_db),
) -> ApiResponse[EnergyReportResponse]:
    """Return energy report for a custom Asia/Ho_Chi_Minh date range."""
    start, end = _validate_custom_dates(from_date, to_date)
    data = ReportService.get_custom_report(
        db,
        from_date=start,
        to_date=end,
        device_id=device_id,
        device_code=device_code.strip() if device_code else None,
    )
    return ApiResponse(success=True, message="Custom report retrieved successfully.", data=data)


@router.get(
    "/power",
    response_model=ApiResponse[PowerChartResponse],
    status_code=status.HTTP_200_OK,
    summary="Get time-series power chart data",
)
def get_power_chart(
    from_date: date | None = Query(default=None, description="Start date (YYYY-MM-DD)"),
    to_date: date | None = Query(default=None, description="End date (YYYY-MM-DD)"),
    device_id: int | None = Query(default=None, ge=1),
    device_code: str | None = Query(default=None, min_length=1, max_length=64),
    db: Session = Depends(get_db),
) -> ApiResponse[PowerChartResponse]:
    """Return chronological power telemetry points for charting."""
    start, end = _validate_custom_dates(from_date, to_date)
    data = ReportService.get_power_chart(
        db,
        from_date=start,
        to_date=end,
        device_id=device_id,
        device_code=device_code.strip() if device_code else None,
    )
    return ApiResponse(success=True, message="Power chart data retrieved successfully.", data=data)


@router.get(
    "/usage",
    response_model=ApiResponse[UsageChartResponse],
    status_code=status.HTTP_200_OK,
    summary="Get daily usage duration chart data",
)
def get_usage_chart(
    from_date: date | None = Query(default=None, description="Start date (YYYY-MM-DD)"),
    to_date: date | None = Query(default=None, description="End date (YYYY-MM-DD)"),
    device_id: int | None = Query(default=None, ge=1),
    device_code: str | None = Query(default=None, min_length=1, max_length=64),
    db: Session = Depends(get_db),
) -> ApiResponse[UsageChartResponse]:
    """Return daily usage duration (seconds and hours) for charting."""
    start, end = _validate_custom_dates(from_date, to_date)
    data = ReportService.get_usage_chart(
        db,
        from_date=start,
        to_date=end,
        device_id=device_id,
        device_code=device_code.strip() if device_code else None,
    )
    return ApiResponse(success=True, message="Usage chart data retrieved successfully.", data=data)


@router.get(
    "/activations",
    response_model=ApiResponse[ActivationChartResponse],
    status_code=status.HTTP_200_OK,
    summary="Get daily relay activation count chart data",
)
def get_activations_chart(
    from_date: date | None = Query(default=None, description="Start date (YYYY-MM-DD)"),
    to_date: date | None = Query(default=None, description="End date (YYYY-MM-DD)"),
    device_id: int | None = Query(default=None, ge=1),
    device_code: str | None = Query(default=None, min_length=1, max_length=64),
    db: Session = Depends(get_db),
) -> ApiResponse[ActivationChartResponse]:
    """Return daily RELAY_ON activation counts for charting."""
    start, end = _validate_custom_dates(from_date, to_date)
    data = ReportService.get_activations_chart(
        db,
        from_date=start,
        to_date=end,
        device_id=device_id,
        device_code=device_code.strip() if device_code else None,
    )
    return ApiResponse(
        success=True, message="Activation chart data retrieved successfully.", data=data
    )
