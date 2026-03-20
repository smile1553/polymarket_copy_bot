from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.enums import RiskSeverity
from app.models.risk import RiskEvent
from app.schemas.risk import RiskStatusResponse


class RiskService:
    def __init__(self, db: Session):
        self.db = db

    def get_status(self) -> RiskStatusResponse:
        total_events = self.db.scalar(select(func.count()).select_from(RiskEvent)) or 0
        critical_events = self.db.scalar(
            select(func.count()).select_from(RiskEvent).where(RiskEvent.severity == RiskSeverity.CRITICAL)
        ) or 0
        latest = self.db.scalar(select(RiskEvent).order_by(RiskEvent.created_at.desc()).limit(1))
        return RiskStatusResponse(
            total_events=total_events,
            critical_open_events=critical_events,
            latest_event_at=latest.created_at if latest else None,
            latest_severity=latest.severity if latest else None,
        )
