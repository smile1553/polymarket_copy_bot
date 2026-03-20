from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import ORMBaseModel


class SimulationRunRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    mode: str = "fixed_latency"
    fixed_latency_ms: int = Field(default=500, ge=0, le=60000)
    default_slippage_bps: int = Field(default=25, ge=0, le=5000)
    signal_ids: list[int] | None = None
    trader_id: int | None = None
    market_id: int | None = None


class SimulationRunResponse(ORMBaseModel):
    id: int
    name: str
    description: str | None
    mode: str
    fixed_latency_ms: int | None
    default_slippage_bps: int
    enabled: bool
    config_json: str | None
    started_at: datetime | None
    finished_at: datetime | None
    status: str
    created_at: datetime
    updated_at: datetime


class SimulatedTradeResponse(ORMBaseModel):
    id: int
    simulation_run_id: int | None
    signal_id_ref: int | None
    trader_id_ref: int | None
    market_id_ref: int | None
    outcome_id_ref: int | None
    source_trade_id_ref: int | None
    source_trade_time: datetime | None
    signal_generated_time: datetime | None
    simulated_entry_time: datetime | None
    latency_ms: int | None
    entry_price: float | None
    source_price: float | None
    estimated_slippage_pct: float | None
    quantity: float | None
    side: str | None
    exit_price: float | None
    pnl: float | None
    pnl_pct: float | None
    status: str
    simulation_mode: str
    notes: str | None
    created_at: datetime
    updated_at: datetime


class TraderSimulationSummary(BaseModel):
    trader_id: int
    trader_name: str | None
    total_simulated_trades: int
    exited_trades: int
    invalid_trades: int
    total_pnl: float
    average_pnl_pct: float
    win_rate: float
    last_simulated_at: datetime | None


class SimulationRunExecutionResponse(BaseModel):
    run: SimulationRunResponse
    results: list[SimulatedTradeResponse]
