import logging

from fastapi import status
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.repositories.setting import SettingRepository
from app.schemas.setting import DeviceSettingResponse, DeviceSettingUpdate
from app.services.device import DeviceService

logger = logging.getLogger(__name__)

DEFAULT_DEVICE_CODE = "SMART_PLUG_001"


class SettingService:
    """Business logic for reading and updating device settings."""

    @staticmethod
    def _resolve_target_device(
        db: Session, device_id: int | None, device_code: str | None
    ):
        target_code = device_code
        if device_id is None and target_code is None:
            target_code = DEFAULT_DEVICE_CODE
        return DeviceService.resolve_device(
            db, device_id=device_id, device_code=target_code
        )

    @classmethod
    def get_settings(
        cls,
        db: Session,
        *,
        device_id: int | None = None,
        device_code: str | None = None,
    ) -> DeviceSettingResponse:
        """Retrieve settings for the target device."""
        device = cls._resolve_target_device(db, device_id, device_code)
        setting = SettingRepository.get_by_device_id(db, device.id)
        if setting is None:
            raise AppException(
                status_code=status.HTTP_404_NOT_FOUND,
                message="Settings not found",
                detail=f"Settings for device '{device.device_code}' do not exist.",
            )

        return DeviceSettingResponse(
            id=setting.id,
            device_id=setting.device_id,
            device_code=device.device_code,
            max_power=setting.max_power,
            daily_budget=setting.daily_budget,
            electricity_price=setting.electricity_price,
            continuous_alert_minutes=setting.continuous_alert_minutes,
            updated_at=setting.updated_at,
        )

    @classmethod
    def update_settings(
        cls, db: Session, payload: DeviceSettingUpdate
    ) -> DeviceSettingResponse:
        """Update settings for the target device and return updated values."""
        device = cls._resolve_target_device(
            db, payload.device_id, payload.device_code
        )
        setting = SettingRepository.upsert_setting(
            db,
            device_id=device.id,
            max_power=payload.max_power,
            daily_budget=payload.daily_budget,
            electricity_price=payload.electricity_price,
            continuous_alert_minutes=payload.continuous_alert_minutes,
        )
        logger.info(
            "Updated settings for device=%s (max_power=%s, daily_budget=%s, price=%s, alert_min=%s)",
            device.device_code,
            setting.max_power,
            setting.daily_budget,
            setting.electricity_price,
            setting.continuous_alert_minutes,
        )
        return DeviceSettingResponse(
            id=setting.id,
            device_id=setting.device_id,
            device_code=device.device_code,
            max_power=setting.max_power,
            daily_budget=setting.daily_budget,
            electricity_price=setting.electricity_price,
            continuous_alert_minutes=setting.continuous_alert_minutes,
            updated_at=setting.updated_at,
        )
