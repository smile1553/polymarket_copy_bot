from datetime import datetime

from pydantic import BaseModel


class SystemHealthResponse(BaseModel):
    status: str
    database: str
    control_status: str
    latest_health_log_at: datetime | None


class SystemStatusResponse(BaseModel):
    control_status: str
    tracked_traders: int
    active_markets: int
    pending_signals: int
    last_risk_event_at: datetime | None
