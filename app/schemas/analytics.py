from datetime import datetime

from pydantic import BaseModel

from app.schemas.common import ORMBaseModel


class PortfolioSnapshotResponse(ORMBaseModel):
    id: int
    snapshot_time: datetime
    total_realized_pnl: float
    total_unrealized_pnl: float
    total_exposure: float
    open_position_count: int
    closed_position_count: int
    win_rate: float
    avg_return_pct: float
    max_drawdown: float
    sharpe_like_ratio: float
    created_at: datetime


class PortfolioSummaryResponse(BaseModel):
    total_realized_pnl: float
    total_unrealized_pnl: float
    total_exposure: float
    open_position_count: int
    closed_position_count: int
    win_rate: float
    avg_return_pct: float
    max_drawdown: float
    sharpe_like_ratio: float
    last_snapshot_time: datetime | None


class DrawdownResponse(BaseModel):
    max_drawdown: float
    latest_equity: float
    peak_equity: float
    trough_equity: float


class StrategyDiagnosticResponse(ORMBaseModel):
    id: int
    diagnostic_time: datetime
    trader_id_ref: int | None
    market_id_ref: int | None
    category: str
    metric_name: str
    metric_value: float
    metric_json: str | None
    notes: str | None
    created_at: datetime


class PerformanceAttributionResponse(ORMBaseModel):
    id: int
    attribution_time: datetime
    attribution_type: str
    reference_id: str
    pnl_contribution: float
    trade_count: int
    win_rate: float
    avg_return_pct: float
    metric_json: str | None
    created_at: datetime


class PaperPerformanceSummary(BaseModel):
    total_orders: int
    filled_orders: int
    total_pnl: float
    avg_return_pct: float
    win_rate: float
    last_fill_time: datetime | None
