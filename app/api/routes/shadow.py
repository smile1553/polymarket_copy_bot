from fastapi import APIRouter, HTTPException, status

from app.api.deps import DbSession
from app.core.config import get_settings
from app.integrations.polymarket.ingestion_service import PolymarketIngestionService
from app.schemas.shadow import (
    CompareConfigsRequest,
    CompareReplayRunsRequest,
    ConfigComparisonRunResponse,
    CopyTradeConfigResponse,
    CopyTradeConfigUpdateRequest,
    EvaluationLatestResponse,
    EvaluationReportDetailResponse,
    EvaluationReportResponse,
    ExitPolicyConfigResponse,
    ExitPolicyConfigUpdateRequest,
    ExternalSyncStateResponse,
    MarketOverrideResponse,
    MarketOverrideUpdateRequest,
    PortfolioConfigResponse,
    PortfolioConfigUpdateRequest,
    ReplayEvaluationSummaryRequest,
    ReplayEventResponse,
    ReplayResultResponse,
    ReplayRunCreateRequest,
    ReplayRunDetailResponse,
    ReplayRunResponse,
    RiskConfigResponse,
    RiskConfigUpdateRequest,
    ShadowPeriodSummaryRequest,
    ShadowConfigBundleResponse,
    PositionExitEventResponse,
    PositionLifecycleStateDetailResponse,
    PositionLifecycleSyncResponse,
    ShadowRunnerControlResponse,
    ShadowRunnerCycleResponse,
    ShadowRunnerEventResponse,
    ShadowRunnerStatusResponse,
    ShadowSyncRunResponse,
    TraderRotationEventResponse,
    TraderSelectionEvaluationResponse,
    TraderSelectionProfileResponse,
    TraderSelectionProfileUpdateRequest,
    TraderSelectionStateDetailResponse,
    TraderOverrideResponse,
    TraderOverrideUpdateRequest,
    VirtualAccountResponse,
    VirtualAccountSnapshotResponse,
    VirtualLedgerEntryResponse,
)
from app.services.config_comparison_service import ConfigComparisonService
from app.services.evaluation_service import EvaluationService
from app.services.exit_policy_service import ExitPolicyService
from app.services.position_lifecycle_service import PositionLifecycleService
from app.schemas.trader import TraderResponse
from app.services.replay_service import ReplayService
from app.services.live_shadow_runner import LiveShadowRunnerService
from app.services.shadow_scheduler import shadow_scheduler
from app.services.shadow_trading_service import ShadowTradingService
from app.services.trader_selection_service import TraderSelectionService

router = APIRouter(prefix="/api/shadow", tags=["shadow"])


@router.get("/account", response_model=VirtualAccountResponse)
def get_shadow_account(db: DbSession) -> VirtualAccountResponse:
    return ShadowTradingService(db).get_account()


@router.get("/account/snapshots", response_model=list[VirtualAccountSnapshotResponse])
def get_shadow_account_snapshots(db: DbSession) -> list[VirtualAccountSnapshotResponse]:
    return ShadowTradingService(db).list_snapshots()


@router.get("/account/ledger", response_model=list[VirtualLedgerEntryResponse])
def get_shadow_account_ledger(db: DbSession) -> list[VirtualLedgerEntryResponse]:
    return ShadowTradingService(db).list_ledger()


@router.get("/config", response_model=ShadowConfigBundleResponse)
def get_shadow_config(db: DbSession) -> ShadowConfigBundleResponse:
    return ShadowTradingService(db).get_config_bundle()


@router.patch("/config/portfolio", response_model=PortfolioConfigResponse)
def patch_portfolio_config(payload: PortfolioConfigUpdateRequest, db: DbSession) -> PortfolioConfigResponse:
    return ShadowTradingService(db).update_portfolio_config(payload)


@router.patch("/config/risk", response_model=RiskConfigResponse)
def patch_risk_config(payload: RiskConfigUpdateRequest, db: DbSession) -> RiskConfigResponse:
    return ShadowTradingService(db).update_risk_config(payload)


@router.patch("/config/copytrade", response_model=CopyTradeConfigResponse)
def patch_copytrade_config(payload: CopyTradeConfigUpdateRequest, db: DbSession) -> CopyTradeConfigResponse:
    return ShadowTradingService(db).update_copytrade_config(payload)


@router.get("/config/trader-overrides", response_model=list[TraderOverrideResponse])
def list_trader_overrides(db: DbSession) -> list[TraderOverrideResponse]:
    return ShadowTradingService(db).list_trader_overrides()


@router.patch("/config/trader-overrides/{override_id}", response_model=TraderOverrideResponse)
def patch_trader_override(override_id: int, payload: TraderOverrideUpdateRequest, db: DbSession) -> TraderOverrideResponse:
    result = ShadowTradingService(db).update_trader_override(override_id, payload)
    if result is None:
        raise HTTPException(status_code=404, detail="Trader override not found.")
    return result


@router.get("/config/market-overrides", response_model=list[MarketOverrideResponse])
def list_market_overrides(db: DbSession) -> list[MarketOverrideResponse]:
    return ShadowTradingService(db).list_market_overrides()


@router.patch("/config/market-overrides/{override_id}", response_model=MarketOverrideResponse)
def patch_market_override(override_id: int, payload: MarketOverrideUpdateRequest, db: DbSession) -> MarketOverrideResponse:
    result = ShadowTradingService(db).update_market_override(override_id, payload)
    if result is None:
        raise HTTPException(status_code=404, detail="Market override not found.")
    return result


@router.get("/sync/status", response_model=list[ExternalSyncStateResponse])
def get_sync_status(db: DbSession) -> list[ExternalSyncStateResponse]:
    return ShadowTradingService(db).sync_status()


@router.post("/sync/run", response_model=ShadowSyncRunResponse, status_code=status.HTTP_200_OK)
def run_shadow_sync(db: DbSession) -> ShadowSyncRunResponse:
    settings = get_settings()
    if not settings.polymarket_ingestion_enabled:
        raise HTTPException(status_code=409, detail="Polymarket ingestion is disabled by configuration.")
    ingestion = PolymarketIngestionService(db)
    synced = ingestion.sync_all()
    TraderSelectionService(db).evaluate_all()
    shadow_orders_created = ShadowTradingService(db).process_unhandled_trades()
    ExitPolicyService(db).evaluate()
    account = ShadowTradingService(db).get_account()
    return ShadowSyncRunResponse(
        synced_markets=synced["markets"],
        synced_wallets=synced["wallets"],
        ingested_trades=synced["trades"],
        ingested_positions=synced["positions"],
        shadow_orders_created=shadow_orders_created,
        account_halted=account.is_halted,
    )


@router.get("/tracked-wallets", response_model=list[TraderResponse])
def get_tracked_wallets(db: DbSession) -> list[TraderResponse]:
    traders = PolymarketIngestionService(db).tracked_wallets()
    return [TraderResponse.model_validate(item) for item in traders]


@router.get("/selection/profile", response_model=TraderSelectionProfileResponse)
def get_selection_profile(db: DbSession) -> TraderSelectionProfileResponse:
    return TraderSelectionService(db).get_profile()


@router.patch("/selection/profile", response_model=TraderSelectionProfileResponse)
def patch_selection_profile(payload: TraderSelectionProfileUpdateRequest, db: DbSession) -> TraderSelectionProfileResponse:
    return TraderSelectionService(db).update_profile(payload)


@router.get("/selection/states", response_model=list[TraderSelectionStateDetailResponse])
def list_selection_states(
    db: DbSession,
    state: str | None = None,
    trader_id: int | None = None,
    score_min: float | None = None,
) -> list[TraderSelectionStateDetailResponse]:
    return TraderSelectionService(db).list_states(state=state, trader_id=trader_id, score_min=score_min)


@router.get("/selection/states/{trader_id}", response_model=TraderSelectionStateDetailResponse)
def get_selection_state(trader_id: int, db: DbSession) -> TraderSelectionStateDetailResponse:
    state = TraderSelectionService(db).get_state(trader_id)
    if state is None:
        raise HTTPException(status_code=404, detail="Trader selection state not found.")
    return state


@router.get("/selection/events", response_model=list[TraderRotationEventResponse])
def list_selection_events(
    db: DbSession,
    trader_id: int | None = None,
    state: str | None = None,
) -> list[TraderRotationEventResponse]:
    return TraderSelectionService(db).list_events(trader_id=trader_id, state=state)


@router.post("/selection/evaluate", response_model=TraderSelectionEvaluationResponse)
def evaluate_selection(db: DbSession) -> TraderSelectionEvaluationResponse:
    return TraderSelectionService(db).evaluate_all()


@router.post("/replay/run", response_model=ReplayRunDetailResponse, status_code=status.HTTP_201_CREATED)
def run_replay(payload: ReplayRunCreateRequest, db: DbSession) -> ReplayRunDetailResponse:
    return ReplayService(db).create_and_run(payload)


@router.get("/replay/runs", response_model=list[ReplayRunResponse])
def list_replay_runs(db: DbSession) -> list[ReplayRunResponse]:
    return ReplayService(db).list_runs()


@router.get("/replay/runs/{run_id}", response_model=ReplayRunDetailResponse)
def get_replay_run(run_id: int, db: DbSession) -> ReplayRunDetailResponse:
    run = ReplayService(db).get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Replay run not found.")
    return run


@router.get("/replay/runs/{run_id}/events", response_model=list[ReplayEventResponse])
def get_replay_events(run_id: int, db: DbSession) -> list[ReplayEventResponse]:
    return ReplayService(db).list_events(run_id)


@router.get("/replay/runs/{run_id}/results", response_model=ReplayResultResponse)
def get_replay_results(run_id: int, db: DbSession) -> ReplayResultResponse:
    result = ReplayService(db).get_result(run_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Replay result not found.")
    return result


@router.post("/evaluation/replay-summary", response_model=EvaluationReportDetailResponse, status_code=status.HTTP_201_CREATED)
def create_replay_evaluation(payload: ReplayEvaluationSummaryRequest, db: DbSession) -> EvaluationReportDetailResponse:
    try:
        return EvaluationService(db).summarize_replay_run(payload)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/evaluation/shadow-summary", response_model=EvaluationReportDetailResponse, status_code=status.HTTP_201_CREATED)
def create_shadow_summary(payload: ShadowPeriodSummaryRequest, db: DbSession) -> EvaluationReportDetailResponse:
    return EvaluationService(db).summarize_shadow_period(payload)


@router.post("/evaluation/compare-runs", response_model=EvaluationReportDetailResponse, status_code=status.HTTP_201_CREATED)
def compare_replay_runs(payload: CompareReplayRunsRequest, db: DbSession) -> EvaluationReportDetailResponse:
    try:
        return EvaluationService(db).compare_replay_runs(payload)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/evaluation/compare-configs", response_model=ConfigComparisonRunResponse, status_code=status.HTTP_201_CREATED)
def compare_configs(payload: CompareConfigsRequest, db: DbSession) -> ConfigComparisonRunResponse:
    return ConfigComparisonService(db).compare(payload)


@router.get("/evaluation/reports", response_model=list[EvaluationReportResponse])
def list_evaluation_reports(db: DbSession) -> list[EvaluationReportResponse]:
    return EvaluationService(db).list_reports()


@router.get("/evaluation/reports/{report_id}", response_model=EvaluationReportDetailResponse)
def get_evaluation_report(report_id: int, db: DbSession) -> EvaluationReportDetailResponse:
    report = EvaluationService(db).get_report(report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Evaluation report not found.")
    return report


@router.get("/evaluation/latest", response_model=EvaluationLatestResponse)
def get_latest_evaluation(db: DbSession) -> EvaluationLatestResponse:
    return EvaluationService(db).latest()


@router.get("/exit-policy", response_model=ExitPolicyConfigResponse)
def get_exit_policy(db: DbSession) -> ExitPolicyConfigResponse:
    return PositionLifecycleService(db).get_exit_policy()


@router.patch("/exit-policy", response_model=ExitPolicyConfigResponse)
def patch_exit_policy(payload: ExitPolicyConfigUpdateRequest, db: DbSession) -> ExitPolicyConfigResponse:
    return PositionLifecycleService(db).update_exit_policy(payload)


@router.get("/positions/lifecycle", response_model=list[PositionLifecycleStateDetailResponse])
def list_position_lifecycle(db: DbSession, state: str | None = None) -> list[PositionLifecycleStateDetailResponse]:
    return PositionLifecycleService(db).list_states(state=state)


@router.get("/positions/lifecycle/{position_id}", response_model=PositionLifecycleStateDetailResponse)
def get_position_lifecycle(position_id: int, db: DbSession) -> PositionLifecycleStateDetailResponse:
    state = PositionLifecycleService(db).get_state(position_id)
    if state is None:
        raise HTTPException(status_code=404, detail="Position lifecycle state not found.")
    return state


@router.get("/positions/legacy", response_model=list[PositionLifecycleStateDetailResponse])
def list_legacy_positions(db: DbSession) -> list[PositionLifecycleStateDetailResponse]:
    return PositionLifecycleService(db).list_states(legacy_only=True)


@router.get("/positions/exit-events", response_model=list[PositionExitEventResponse])
def list_position_exit_events(db: DbSession, position_id: int | None = None) -> list[PositionExitEventResponse]:
    return PositionLifecycleService(db).list_exit_events(position_id=position_id)


@router.post("/positions/evaluate-exit-policy", response_model=PositionLifecycleSyncResponse)
def evaluate_exit_policy(db: DbSession) -> PositionLifecycleSyncResponse:
    return ExitPolicyService(db).evaluate()


@router.get("/runner/status", response_model=ShadowRunnerStatusResponse)
def get_runner_status(db: DbSession) -> ShadowRunnerStatusResponse:
    return LiveShadowRunnerService(db).get_state()


@router.post("/runner/run-once", response_model=ShadowRunnerControlResponse)
def run_runner_once() -> ShadowRunnerControlResponse:
    status_response = shadow_scheduler.run_once()
    return ShadowRunnerControlResponse(message="Shadow runner cycle completed.", **status_response.model_dump())


@router.post("/runner/start", response_model=ShadowRunnerControlResponse)
def start_runner(db: DbSession) -> ShadowRunnerControlResponse:
    status_response = shadow_scheduler.start()
    latest_cycle = LiveShadowRunnerService(db).get_state().latest_cycle
    return ShadowRunnerControlResponse(message="Shadow runner loop started.", state=status_response.state, latest_cycle=latest_cycle)


@router.post("/runner/pause", response_model=ShadowRunnerControlResponse)
def pause_runner(db: DbSession) -> ShadowRunnerControlResponse:
    state = shadow_scheduler.pause()
    latest_cycle = LiveShadowRunnerService(db).get_state().latest_cycle
    return ShadowRunnerControlResponse(message="Shadow runner paused.", state=state, latest_cycle=latest_cycle)


@router.post("/runner/resume", response_model=ShadowRunnerControlResponse)
def resume_runner(db: DbSession) -> ShadowRunnerControlResponse:
    state = shadow_scheduler.resume()
    latest_cycle = LiveShadowRunnerService(db).get_state().latest_cycle
    return ShadowRunnerControlResponse(message="Shadow runner resumed.", state=state, latest_cycle=latest_cycle)


@router.get("/runner/cycles", response_model=list[ShadowRunnerCycleResponse])
def list_runner_cycles(db: DbSession) -> list[ShadowRunnerCycleResponse]:
    return LiveShadowRunnerService(db).list_cycles()


@router.get("/runner/cycles/{cycle_id}", response_model=ShadowRunnerCycleResponse)
def get_runner_cycle(cycle_id: int, db: DbSession) -> ShadowRunnerCycleResponse:
    cycle = LiveShadowRunnerService(db).get_cycle(cycle_id)
    if cycle is None:
        raise HTTPException(status_code=404, detail="Runner cycle not found.")
    return cycle


@router.get("/runner/events", response_model=list[ShadowRunnerEventResponse])
def list_runner_events(db: DbSession) -> list[ShadowRunnerEventResponse]:
    return LiveShadowRunnerService(db).list_events()
