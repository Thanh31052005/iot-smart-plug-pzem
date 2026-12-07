from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.device_setting import DeviceSetting


class SettingRepository:
    """Data access layer for device_settings."""

    @staticmethod
    def get_by_device_id(db: Session, device_id: int) -> DeviceSetting | None:
        """Fetch settings for a given device_id."""
        stmt = select(DeviceSetting).where(DeviceSetting.device_id == device_id)
        return db.scalar(stmt)

    @staticmethod
    def upsert_setting(
        db: Session,
        *,
        device_id: int,
        max_power: Decimal,
        daily_budget: Decimal,
        electricity_price: Decimal,
        continuous_alert_minutes: int,
    ) -> DeviceSetting:
        """Create or update settings for a device."""
        setting = SettingRepository.get_by_device_id(db, device_id)
        if setting is None:
            setting = DeviceSetting(
                device_id=device_id,
                max_power=max_power,
                daily_budget=daily_budget,
                electricity_price=electricity_price,
                continuous_alert_minutes=continuous_alert_minutes,
            )
            db.add(setting)
        else:
            setting.max_power = max_power
            setting.daily_budget = daily_budget
            setting.electricity_price = electricity_price
            setting.continuous_alert_minutes = continuous_alert_minutes
            db.add(setting)

        db.commit()
        db.refresh(setting)
        return setting
