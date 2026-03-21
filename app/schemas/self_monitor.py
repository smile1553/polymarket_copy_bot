from datetime import datetime

from pydantic import BaseModel


class VirtualAccountSummaryResponse(BaseModel):
    id: int
    name: str
    cash_balance: float
    reserved_balance: float
    equity: float
    realized_pnl: float
    unrealized_pnl: float
    max_drawdown_pct: float
    daily_pnl: float
    is_halted: bool
    halt_reason: str | None


class SelfOverviewResponse(BaseModel):
    system_health_status: str
    control_status: str
    tracked_traders: int
    active_markets: int
    recent_signal_total: int
    recent_signal_status_counts: dict[str, int]
    open_position_count: int
    total_realized_pnl: float
    total_unrealized_pnl: float
    recent_execution_issue_count: int
    latest_readiness_status: str | None
    latest_security_review_status: str | None
    latest_checklist_status: str | None
    latest_replay_status: str | None = None
    latest_evaluation_status: str | None = None
    latest_evaluation_type: str | None = None
    best_recent_replay_pnl_pct: float | None = None
    latest_config_comparison_hint: str | None = None
    shadow_runner_status: str | None = None
    shadow_runner_last_heartbeat_at: datetime | None = None
    shadow_runner_last_completed_cycle_at: datetime | None = None
    latest_runner_cycle_status: str | None = None
    active_trader_count: int = 0
    watchlist_trader_count: int = 0
    legacy_position_count: int = 0
    recent_exit_policy_event_count: int = 0
    recent_forced_close_count: int = 0
    recent_rotation_event_count: int = 0
    active_follow_set_changed_recently: bool = False
    recent_issue_count: int
    requires_attention: bool
    virtual_account: VirtualAccountSummaryResponse | None = None
    last_updated_at: datetime


class RecentActivityItemResponse(BaseModel):
    source: str
    event_type: str
    severity: str
    title: str
    detail: str
    reference_id: int | None
    created_at: datetime


class RecentActivityResponse(BaseModel):
    items: list[RecentActivityItemResponse]
    total_items: int
    last_updated_at: datetime
