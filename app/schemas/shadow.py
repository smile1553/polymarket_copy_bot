from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.common import ORMBaseModel
from app.schemas.trader import TraderResponse


class VirtualAccountResponse(ORMBaseModel):
    id: int
    name: str
    base_currency: str
    starting_capital: float
    cash_balance: float
    reserved_balance: float
    equity: float
    realized_pnl: float
    unrealized_pnl: float
    max_drawdown_pct: float
    daily_pnl: float
    is_halted: bool
    halt_reason: str | None
    created_at: datetime
    updated_at: datetime


class VirtualAccountSnapshotResponse(ORMBaseModel):
    id: int
    virtual_account_id_ref: int
    snapshot_time: datetime
    cash_balance: float
    reserved_balance: float
    equity: float
    realized_pnl: float
    unrealized_pnl: float
    drawdown_pct: float
    daily_pnl: float
    open_positions_count: int
    created_at: datetime


class VirtualLedgerEntryResponse(ORMBaseModel):
    id: int
    virtual_account_id_ref: int
    entry_type: str
    reference_type: str | None
    reference_id: int | None
    amount: float
    balance_after: float
    metadata_json: str | None
    created_at: datetime


class PortfolioConfigResponse(ORMBaseModel):
    id: int
    name: str
    is_active: bool
    starting_capital: float
    max_total_exposure: float
    max_open_positions: int
    max_exposure_per_market: float
    max_exposure_per_trader: float
    created_at: datetime
    updated_at: datetime


class PortfolioConfigUpdateRequest(BaseModel):
    name: str | None = None
    is_active: bool | None = None
    starting_capital: float | None = None
    max_total_exposure: float | None = None
    max_open_positions: int | None = None
    max_exposure_per_market: float | None = None
    max_exposure_per_trader: float | None = None


class RiskConfigResponse(ORMBaseModel):
    id: int
    name: str
    is_active: bool
    daily_loss_limit: float
    max_drawdown_limit: float
    max_consecutive_losses: int
    halt_on_security_warning: bool
    halt_on_readiness_fail: bool
    halt_on_connector_health_fail: bool
    auto_stop_on_limit_breach: bool
    created_at: datetime
    updated_at: datetime


class RiskConfigUpdateRequest(BaseModel):
    name: str | None = None
    is_active: bool | None = None
    daily_loss_limit: float | None = None
    max_drawdown_limit: float | None = None
    max_consecutive_losses: int | None = None
    halt_on_security_warning: bool | None = None
    halt_on_readiness_fail: bool | None = None
    halt_on_connector_health_fail: bool | None = None
    auto_stop_on_limit_breach: bool | None = None


class CopyTradeConfigResponse(ORMBaseModel):
    id: int
    name: str
    is_active: bool
    sizing_mode: str
    fixed_order_amount: float | None
    portfolio_pct_per_trade: float | None
    source_position_pct: float | None
    max_order_amount: float | None
    min_order_amount: float | None
    slippage_buffer_pct: float
    follow_delay_ms: int
    created_at: datetime
    updated_at: datetime


class CopyTradeConfigUpdateRequest(BaseModel):
    name: str | None = None
    is_active: bool | None = None
    sizing_mode: str | None = None
    fixed_order_amount: float | None = None
    portfolio_pct_per_trade: float | None = None
    source_position_pct: float | None = None
    max_order_amount: float | None = None
    min_order_amount: float | None = None
    slippage_buffer_pct: float | None = None
    follow_delay_ms: int | None = None


class TraderOverrideResponse(ORMBaseModel):
    id: int
    trader_id_ref: int
    is_enabled: bool
    sizing_multiplier: float
    max_order_amount_override: float | None
    disable_following: bool
    notes: str | None
    created_at: datetime
    updated_at: datetime


class TraderOverrideUpdateRequest(BaseModel):
    is_enabled: bool | None = None
    sizing_multiplier: float | None = None
    max_order_amount_override: float | None = None
    disable_following: bool | None = None
    notes: str | None = None


class MarketOverrideResponse(ORMBaseModel):
    id: int
    market_id_ref: int
    is_enabled: bool
    disable_following: bool
    max_order_amount_override: float | None
    notes: str | None
    created_at: datetime
    updated_at: datetime


class MarketOverrideUpdateRequest(BaseModel):
    is_enabled: bool | None = None
    disable_following: bool | None = None
    max_order_amount_override: float | None = None
    notes: str | None = None


class ShadowConfigBundleResponse(BaseModel):
    portfolio: PortfolioConfigResponse
    risk: RiskConfigResponse
    copytrade: CopyTradeConfigResponse


class ExternalSyncStateResponse(ORMBaseModel):
    id: int
    source_name: str
    entity_type: str
    entity_key: str
    last_synced_at: datetime | None
    cursor_json: str | None
    updated_at: datetime


class ShadowSyncRunResponse(BaseModel):
    synced_markets: int
    synced_wallets: int
    ingested_trades: int
    ingested_positions: int
    shadow_orders_created: int
    account_halted: bool


class ShadowSizingDecisionResponse(BaseModel):
    eligible: bool
    reason: str
    order_amount: float
    quantity: float
    price: float


class TraderSelectionProfileResponse(ORMBaseModel):
    id: int
    name: str
    is_active: bool
    min_score_to_follow: float
    min_recent_trades: int
    min_win_rate_7d: float
    min_roi_7d: float
    max_drawdown_threshold: float
    max_allowed_staleness_hours: int
    max_active_traders: int
    rotation_cooldown_hours: int
    prefer_shadow_performance: bool
    created_at: datetime
    updated_at: datetime


class TraderSelectionProfileUpdateRequest(BaseModel):
    name: str | None = None
    is_active: bool | None = None
    min_score_to_follow: float | None = None
    min_recent_trades: int | None = None
    min_win_rate_7d: float | None = None
    min_roi_7d: float | None = None
    max_drawdown_threshold: float | None = None
    max_allowed_staleness_hours: int | None = None
    max_active_traders: int | None = None
    rotation_cooldown_hours: int | None = None
    prefer_shadow_performance: bool | None = None


class TraderSelectionStateResponse(ORMBaseModel):
    id: int
    trader_id_ref: int
    profile_id_ref: int
    state: str
    score: float
    score_components_json: str | None
    selection_reason: str | None
    last_evaluated_at: datetime | None
    last_state_changed_at: datetime | None
    cooldown_until: datetime | None
    created_at: datetime
    updated_at: datetime


class TraderSelectionStateDetailResponse(TraderSelectionStateResponse):
    trader: TraderResponse


class TraderRotationEventResponse(ORMBaseModel):
    id: int
    trader_id_ref: int
    profile_id_ref: int
    previous_state: str | None
    new_state: str
    trigger_type: str
    reason: str
    details_json: str | None
    created_at: datetime


class TraderSelectionEvaluationResponse(BaseModel):
    profile: TraderSelectionProfileResponse
    active_count: int
    watchlist_count: int
    disabled_count: int
    ignored_count: int
    changed_count: int
    active_trader_ids: list[int]


class ReplayRunCreateRequest(BaseModel):
    from_time: datetime
    to_time: datetime
    tracked_wallets: list[str] | None = None
    trader_ids: list[int] | None = None
    selection_profile_id: int | None = None
    portfolio_config_id: int | None = None
    risk_config_id: int | None = None
    copytrade_config_id: int | None = None
    starting_capital_override: float | None = None
    reset_virtual_account_before_run: bool = True
    run_name: str | None = None
    notes: str | None = None


class ReplayRunResponse(ORMBaseModel):
    id: int
    name: str
    status: str
    started_at: datetime | None
    finished_at: datetime | None
    from_time: datetime
    to_time: datetime
    tracked_wallets_json: str | None
    profile_config_json: str | None
    result_summary_json: str | None
    notes: str | None
    created_at: datetime
    updated_at: datetime


class ReplayEventResponse(ORMBaseModel):
    id: int
    replay_run_id_ref: int
    event_time: datetime
    event_type: str
    source_type: str
    source_id: int | None
    payload_json: str | None
    created_at: datetime


class ReplayResultResponse(ORMBaseModel):
    id: int
    replay_run_id_ref: int
    final_equity: float
    realized_pnl: float
    unrealized_pnl: float
    max_drawdown_pct: float
    total_followed_trades: int
    total_skipped_trades: int
    total_rejected_by_risk: int
    total_rotation_events: int
    halt_triggered: bool
    halt_reason: str | None
    result_json: str | None
    created_at: datetime


class ReplayRunDetailResponse(ReplayRunResponse):
    latest_result: ReplayResultResponse | None = None


class ShadowRunnerStateResponse(ORMBaseModel):
    id: int
    runner_name: str
    status: str
    last_started_at: datetime | None
    last_heartbeat_at: datetime | None
    last_completed_cycle_at: datetime | None
    current_cycle_started_at: datetime | None
    last_error_message: str | None
    metadata_json: str | None
    created_at: datetime
    updated_at: datetime


class ShadowRunnerCycleResponse(ORMBaseModel):
    id: int
    runner_state_id_ref: int
    cycle_started_at: datetime
    cycle_finished_at: datetime | None
    status: str
    ingestion_summary_json: str | None
    selection_summary_json: str | None
    shadow_summary_json: str | None
    notification_summary_json: str | None
    error_message: str | None
    created_at: datetime
    updated_at: datetime


class ShadowRunnerEventResponse(ORMBaseModel):
    id: int
    runner_state_id_ref: int
    event_time: datetime
    event_type: str
    severity: str
    message: str
    payload_json: str | None
    created_at: datetime


class ShadowRunnerStatusResponse(BaseModel):
    state: ShadowRunnerStateResponse
    latest_cycle: ShadowRunnerCycleResponse | None = None


class ShadowRunnerControlResponse(BaseModel):
    message: str
    state: ShadowRunnerStateResponse
    latest_cycle: ShadowRunnerCycleResponse | None = None


class EvaluationMetricResponse(ORMBaseModel):
    id: int
    metric_name: str
    metric_value: float
    metric_json: dict[str, Any] | None = None
    created_at: datetime


class EvaluationReportResponse(ORMBaseModel):
    id: int
    name: str
    report_type: str
    status: str
    from_time: datetime | None
    to_time: datetime | None
    subject_type: str | None
    subject_ids: list[int] | list[str] | list[Any]
    summary: dict[str, Any]
    notes: str | None
    created_at: datetime
    updated_at: datetime


class EvaluationReportDetailResponse(EvaluationReportResponse):
    metrics: list[EvaluationMetricResponse] = []


class ConfigComparisonRunResponse(ORMBaseModel):
    id: int
    name: str
    baseline_config: dict[str, Any]
    candidate_config: dict[str, Any]
    replay_run_ids: dict[str, list[int]]
    comparison_summary: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class ReplayEvaluationSummaryRequest(BaseModel):
    replay_run_id: int
    name: str | None = None
    notes: str | None = None


class ShadowPeriodSummaryRequest(BaseModel):
    from_time: datetime
    to_time: datetime
    name: str | None = None
    notes: str | None = None


class CompareReplayRunsRequest(BaseModel):
    replay_run_ids: list[int] = Field(min_length=2)
    name: str | None = None
    notes: str | None = None


class CompareConfigsRequest(BaseModel):
    baseline_config: dict[str, Any]
    candidate_config: dict[str, Any]
    baseline_run_ids: list[int] = Field(default_factory=list)
    candidate_run_ids: list[int] = Field(default_factory=list)
    name: str | None = None
    notes: str | None = None


class EvaluationLatestResponse(BaseModel):
    latest_report: EvaluationReportResponse | None = None
    latest_config_comparison: ConfigComparisonRunResponse | None = None


class ExitPolicyConfigResponse(ORMBaseModel):
    id: int
    name: str
    is_active: bool
    legacy_exit_mode: str
    timed_exit_hours: int | None
    profit_take_pct: float | None
    stop_loss_pct: float | None
    max_legacy_positions: int
    force_close_on_rotation: bool
    force_close_on_halt: bool
    force_close_on_market_disable: bool
    created_at: datetime
    updated_at: datetime


class ExitPolicyConfigUpdateRequest(BaseModel):
    name: str | None = None
    is_active: bool | None = None
    legacy_exit_mode: str | None = None
    timed_exit_hours: int | None = None
    profit_take_pct: float | None = None
    stop_loss_pct: float | None = None
    max_legacy_positions: int | None = None
    force_close_on_rotation: bool | None = None
    force_close_on_halt: bool | None = None
    force_close_on_market_disable: bool | None = None


class PositionLifecycleStateResponse(ORMBaseModel):
    id: int
    paper_position_id_ref: int
    lifecycle_state: str
    source_trader_id_ref: int | None
    selection_state_at_open: str | None
    became_legacy_at: datetime | None
    close_policy_reason: str | None
    managed_by_exit_policy: bool
    created_at: datetime
    updated_at: datetime


class PositionLifecycleStateDetailResponse(PositionLifecycleStateResponse):
    position: dict[str, Any]


class PositionExitEventResponse(ORMBaseModel):
    id: int
    paper_position_id_ref: int
    event_type: str
    reason: str
    details_json: dict[str, Any] | None = None
    created_at: datetime


class PositionLifecycleSyncResponse(BaseModel):
    active_follow_count: int
    legacy_count: int
    transitioned_to_legacy: int
    forced_close_count: int
    closed_count: int
    skipped_count: int
