from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.security import verify_telegram_api_key
from app.db.session import get_db
from app.schemas.alert import AlertCreate, AlertResponse
from app.schemas.common import ApiResponse
from app.services.alert import AlertService

router = APIRouter(
    prefix="/alerts",
    tags=["Alerts"],
    dependencies=[Depends(verify_telegram_api_key)],
)


@router.post(
    "",
    response_model=ApiResponse[AlertResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Ingest IoT smart plug alert",
)
def create_alert(
    payload: AlertCreate,
    response: Response,
    db: Session = Depends(get_db),
) -> ApiResponse[AlertResponse]:
    """Receive and store an alert from Telegram Bot with event_id deduplication."""
    created, alert_data = AlertService.record_alert(db, payload)
    if not created:
        response.status_code = status.HTTP_200_OK
        return ApiResponse(
            success=True,
            message="Duplicate alert ignored (idempotent).",
            data=alert_data,
        )
    return ApiResponse(
        success=True,
        message="Alert recorded successfully.",
        data=alert_data,
    )
