from datetime import datetime

from pydantic import BaseModel


class RiskStatusResponse(BaseModel):
    total_events: int
    critical_open_events: int
    latest_event_at: datetime | None
    latest_severity: str | None
