from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.schemas.health import DatabaseHealthResponse, HealthResponse
from app.services.health import HealthService

router = APIRouter(prefix="/health", tags=["Health"])


@router.get(
    "",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Check backend service health",
)
def get_health(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Return basic health status of the FastAPI backend."""
    service = HealthService(settings)
    return service.check_app_health()


@router.get(
    "/db",
    response_model=DatabaseHealthResponse,
    summary="Check database connection health",
    responses={
        status.HTTP_200_OK: {"description": "Database connection is healthy"},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"description": "Database connection failed"},
    },
)
def get_db_health(
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DatabaseHealthResponse:
    """Check connectivity to MySQL database."""
    service = HealthService(settings)
    is_healthy, payload = service.check_db_health(db)
    if not is_healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return payload
