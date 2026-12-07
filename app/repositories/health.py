from sqlalchemy import text
from sqlalchemy.orm import Session


class HealthRepository:
    """Data access layer for health checks."""

    @staticmethod
    def ping_database(db: Session) -> bool:
        """Execute a lightweight query to verify database connectivity."""
        result = db.execute(text("SELECT 1")).scalar()
        return result == 1
