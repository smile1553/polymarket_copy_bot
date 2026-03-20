from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.enums import ControlStatus, HealthStatus
from app.models.market import Market
from app.models.risk import RiskEvent
from app.models.system import SystemHealthLog
from app.models.trade_signal import TradeSignal
from app.models.trader import Trader
from app.schemas.system import SystemHealthResponse, SystemStatusResponse
from app.services.control_service import ControlService


class SystemService:
    def __init__(self, db: Session):
        self.db = db
        self.control = ControlService(db)

    def get_health(self) -> SystemHealthResponse:
        database = HealthStatus.OK
        status = HealthStatus.OK
        try:
            self.db.execute(text("SELECT 1"))
        except Exception:
            database = HealthStatus.FAILED
            status = HealthStatus.FAILED

        control_status = self.control.get_status().config_value
        latest_log = self.db.scalar(select(SystemHealthLog).order_by(SystemHealthLog.created_at.desc()).limit(1))

        self.db.add(
            SystemHealthLog(
                component="api",
                status=status,
                message="Health endpoint check completed.",
                details_json=f'{{"database": "{database}", "control_status": "{control_status}"}}',
            )
        )
        self.db.commit()

        return SystemHealthResponse(
            status=status,
            database=database,
            control_status=control_status,
            latest_health_log_at=latest_log.created_at if latest_log else None,
        )

    def get_status(self) -> SystemStatusResponse:
        tracked_traders = self.db.scalar(
            select(func.count()).select_from(Trader).where(Trader.tracking_enabled.is_(True))
        ) or 0
        active_markets = self.db.scalar(
            select(func.count()).select_from(Market).where(Market.status == "active")
        ) or 0
        pending_signals = self.db.scalar(
            select(func.count()).select_from(TradeSignal).where(TradeSignal.status.in_(["pending", "active"]))
        ) or 0
        latest_risk = self.db.scalar(select(RiskEvent).order_by(RiskEvent.created_at.desc()).limit(1))

        return SystemStatusResponse(
            control_status=self.control.get_status().config_value,
            tracked_traders=tracked_traders,
            active_markets=active_markets,
            pending_signals=pending_signals,
            last_risk_event_at=latest_risk.created_at if latest_risk else None,
        )
