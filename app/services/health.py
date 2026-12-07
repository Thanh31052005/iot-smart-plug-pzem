import logging
from datetime import datetime, timezone

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.repositories.health import HealthRepository
from app.schemas.health import DatabaseHealthResponse, HealthResponse

logger = logging.getLogger(__name__)


class HealthService:
    """Business logic for application and database health checks."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def check_app_health(self) -> HealthResponse:
        """Return current backend service status."""
        return HealthResponse(
            status="ok",
            service=self.settings.APP_NAME,
            version=self.settings.APP_VERSION,
            environment=self.settings.APP_ENV,
            timestamp=datetime.now(timezone.utc),
        )

    def check_db_health(self, db: Session) -> tuple[bool, DatabaseHealthResponse]:
        """Verify database connectivity and return status payload."""
        now = datetime.now(timezone.utc)
        try:
            is_connected = HealthRepository.ping_database(db)
            if is_connected:
                return True, DatabaseHealthResponse(
                    status="ok",
                    database="connected",
                    detail="Database connection is healthy.",
                    timestamp=now,
                )
            logger.warning("Database ping returned unexpected result.")
            return False, DatabaseHealthResponse(
                status="unhealthy",
                database="disconnected",
                detail="Database ping did not return expected result.",
                timestamp=now,
            )
        except SQLAlchemyError as exc:
            logger.error("Database health check failed: %s", exc)
            return False, DatabaseHealthResponse(
                status="unhealthy",
                database="disconnected",
                detail="Unable to connect to the database.",
                timestamp=now,
            )
