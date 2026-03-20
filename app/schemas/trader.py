from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.analytics import PaperPerformanceSummary, StrategyDiagnosticResponse
from app.schemas.common import ORMBaseModel


class TraderCreateRequest(BaseModel):
    wallet_address: str = Field(min_length=3, max_length=128)
    display_name: str = Field(min_length=1, max_length=255)
    notes: str | None = None
    tracking_enabled: bool = True


class TraderResponse(ORMBaseModel):
    id: int
    wallet_address: str
    display_name: str
    status: str
    tracking_enabled: bool
    notes: str | None
    score: float
    total_volume: float
    win_rate: float
    last_trade_at: datetime | None
    created_at: datetime
    updated_at: datetime


class TraderRankingResponse(BaseModel):
    id: int
    display_name: str
    wallet_address: str
    score: float
    total_volume: float
    win_rate: float


class TraderDetailResponse(TraderResponse):
    paper_performance_summary: PaperPerformanceSummary
    recent_diagnostics: list[StrategyDiagnosticResponse]
