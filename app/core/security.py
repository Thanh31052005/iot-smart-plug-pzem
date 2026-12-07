import secrets

from fastapi import Depends, Security, status
from fastapi.security import APIKeyHeader

from app.core.config import Settings, get_settings
from app.core.exceptions import AppException

api_key_header = APIKeyHeader(
    name="X-API-Key",
    description="API Key for Telegram Bot IoT data ingestion",
    auto_error=False,
)


def verify_telegram_api_key(
    api_key: str | None = Security(api_key_header),
    settings: Settings = Depends(get_settings),
) -> str:
    """Validate the X-API-Key header against TELEGRAM_API_KEY."""
    configured_key = settings.TELEGRAM_API_KEY
    if not configured_key:
        raise AppException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            message="API key authentication is not configured",
            detail="TELEGRAM_API_KEY environment variable is not set.",
        )

    if not api_key or not secrets.compare_digest(api_key, configured_key):
        raise AppException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            message="Unauthorized",
            detail="Invalid or missing X-API-Key header.",
        )

    return api_key
