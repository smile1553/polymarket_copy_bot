from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.enums import ControlStatus, RiskSeverity
from app.models.risk import RiskEvent
from app.models.strategy import StrategyConfig

CONTROL_STATUS_KEY = "system_control_status"


class ControlService:
    def __init__(self, db: Session):
        self.db = db

    def get_status(self) -> StrategyConfig:
        config = self.db.scalar(
            select(StrategyConfig).where(StrategyConfig.config_key == CONTROL_STATUS_KEY)
        )
        if config is None:
            config = StrategyConfig(
                config_key=CONTROL_STATUS_KEY,
                config_value=ControlStatus.RUNNING,
                description="Global control state for analytics and monitoring services.",
            )
            self.db.add(config)
            self.db.commit()
            self.db.refresh(config)
        return config

    def set_status(self, status: ControlStatus, message: str) -> StrategyConfig:
        config = self.get_status()
        config.config_value = status
        if config.description:
            config.description = f"{config.description.split(' Last update:')[0]} Last update: {message}"
        self.db.add(config)

        if status == ControlStatus.EMERGENCY_STOPPED:
            self.db.add(
                RiskEvent(
                    severity=RiskSeverity.CRITICAL,
                    event_type="emergency_stop",
                    message=message,
                    source="control_api",
                    metadata_json='{"requires_manual_reset": true}',
                )
            )

        self.db.commit()
        self.db.refresh(config)
        return config

    def pause(self) -> StrategyConfig:
        return self.set_status(ControlStatus.PAUSED, "System paused by operator.")

    def resume(self) -> StrategyConfig:
        return self.set_status(ControlStatus.RUNNING, "System resumed by operator.")

    def emergency_stop(self) -> StrategyConfig:
        return self.set_status(
            ControlStatus.EMERGENCY_STOPPED,
            f"Emergency stop triggered at {datetime.now(UTC).isoformat()}",
        )
