from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.security import verify_telegram_api_key
from app.db.session import get_db
from app.schemas.common import ApiResponse
from app.schemas.telemetry import PowerReadingCreate, PowerReadingResponse
from app.services.telemetry import TelemetryService

router = APIRouter(
    prefix="/telemetry",
    tags=["Telemetry"],
    dependencies=[Depends(verify_telegram_api_key)],
)


@router.post(
    "/readings",
    response_model=ApiResponse[PowerReadingResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Ingest PZEM electrical telemetry reading",
)
def create_power_reading(
    payload: PowerReadingCreate,
    db: Session = Depends(get_db),
) -> ApiResponse[PowerReadingResponse]:
    """Receive and store voltage, current, power, and energy readings from Telegram Bot."""
    reading = TelemetryService.record_reading(db, payload)
    return ApiResponse(
        success=True,
        message="Power reading recorded successfully.",
        data=reading,
    )
