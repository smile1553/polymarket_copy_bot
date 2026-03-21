from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.enums import RiskSeverity, ShadowRunnerCycleStatus, ShadowRunnerStatus
from app.integrations.polymarket.ingestion_service import PolymarketIngestionService
from app.integrations.telegram.alerts import TelegramAlertRunner
from app.models.shadow import VirtualAccount
from app.models.shadow_runner import ShadowRunnerCycle, ShadowRunnerEvent, ShadowRunnerState
from app.schemas.shadow import ShadowRunnerCycleResponse, ShadowRunnerEventResponse, ShadowRunnerStateResponse, ShadowRunnerStatusResponse
from app.services.exit_policy_service import ExitPolicyService
from app.services.shadow_trading_service import ShadowTradingService
from app.services.trader_selection_service import TraderSelectionService


@dataclass(slots=True)
class RunnerCycleResult:
    state: ShadowRunnerState
    cycle: ShadowRunnerCycle


class LiveShadowRunnerService:
    """Runs a single non-live shadow cycle over real public data and existing services."""

    DEFAULT_RUNNER_NAME = "default-live-shadow-runner"

    def __init__(self, db: Session):
        self.db = db
        self.settings = get_settings()
        self.ingestion = PolymarketIngestionService(db)
        self.selection = TraderSelectionService(db)
        self.shadow = ShadowTradingService(db)
        self.exit_policy = ExitPolicyService(db)

    def get_state(self, runner_name: str = DEFAULT_RUNNER_NAME) -> ShadowRunnerStatusResponse:
        state = self._state(runner_name)
        latest_cycle = self.db.scalar(
            select(ShadowRunnerCycle)
            .where(ShadowRunnerCycle.runner_state_id_ref == state.id)
            .order_by(ShadowRunnerCycle.cycle_started_at.desc(), ShadowRunnerCycle.id.desc())
        )
        return ShadowRunnerStatusResponse(
            state=ShadowRunnerStateResponse.model_validate(state),
            latest_cycle=ShadowRunnerCycleResponse.model_validate(latest_cycle) if latest_cycle else None,
        )

    def list_cycles(self, runner_name: str = DEFAULT_RUNNER_NAME) -> list[ShadowRunnerCycleResponse]:
        state = self._state(runner_name)
        rows = list(
            self.db.scalars(
                select(ShadowRunnerCycle)
                .where(ShadowRunnerCycle.runner_state_id_ref == state.id)
                .order_by(ShadowRunnerCycle.cycle_started_at.desc(), ShadowRunnerCycle.id.desc())
            ).all()
        )
        return [ShadowRunnerCycleResponse.model_validate(item) for item in rows]

    def get_cycle(self, cycle_id: int) -> ShadowRunnerCycleResponse | None:
        cycle = self.db.get(ShadowRunnerCycle, cycle_id)
        if cycle is None:
            return None
        return ShadowRunnerCycleResponse.model_validate(cycle)

    def list_events(self, runner_name: str = DEFAULT_RUNNER_NAME) -> list[ShadowRunnerEventResponse]:
        state = self._state(runner_name)
        rows = list(
            self.db.scalars(
                select(ShadowRunnerEvent)
                .where(ShadowRunnerEvent.runner_state_id_ref == state.id)
                .order_by(ShadowRunnerEvent.event_time.desc(), ShadowRunnerEvent.id.desc())
            ).all()
        )
        return [ShadowRunnerEventResponse.model_validate(item) for item in rows]

    def run_cycle(self, runner_name: str = DEFAULT_RUNNER_NAME, continuous: bool = False) -> RunnerCycleResult:
        state = self._state(runner_name)
        now = datetime.now(UTC)
        if state.status == ShadowRunnerStatus.PAUSED:
            raise RuntimeError("Shadow runner is paused.")
        if state.current_cycle_started_at is not None and state.status == ShadowRunnerStatus.RUNNING:
            raise RuntimeError("Shadow runner already has a running cycle.")
        if not self.settings.polymarket_ingestion_enabled:
            raise RuntimeError("Polymarket ingestion is disabled by configuration.")

        state.status = ShadowRunnerStatus.RUNNING
        state.last_started_at = now
        state.last_heartbeat_at = now
        state.current_cycle_started_at = now
        self._bump_cycle_counter(state)
        cycle = ShadowRunnerCycle(
            runner_state_id_ref=state.id,
            cycle_started_at=now,
            status=ShadowRunnerCycleStatus.RUNNING,
        )
        self.db.add_all([state, cycle])
        self.db.commit()
        self.db.refresh(state)
        self.db.refresh(cycle)
        self._event(state, now, "cycle_started", RiskSeverity.INFO, "shadow runner 開始跑一輪了。", {"cycle_id": cycle.id})
        self.db.commit()

        try:
            ingestion_summary = self.ingestion.sync_all()
            cycle.ingestion_summary_json = json.dumps(ingestion_summary)
            selection_summary = None
            shadow_count = 0
            if self._should_run_selection(state):
                selection = self.selection.evaluate_all()
                selection_summary = selection.model_dump()
                cycle.selection_summary_json = json.dumps(selection_summary, default=str)
            shadow_count = self.shadow.process_unhandled_trades()
            exit_summary = self.exit_policy.evaluate()
            shadow_summary = {
                "shadow_orders_created": shadow_count,
                "account_halted": self.shadow.get_account().is_halted,
                "legacy_count": exit_summary.legacy_count,
                "closed_count": exit_summary.closed_count,
                "forced_close_count": exit_summary.forced_close_count,
            }
            cycle.shadow_summary_json = json.dumps(shadow_summary)
            if self._should_snapshot(state):
                self.shadow.create_snapshot()

            notification_summary = {"sent": 0}
            if self.settings.telegram_alerts_enabled and self.settings.telegram_bot_token:
                notification_summary["sent"] = TelegramAlertRunner().run_once()
            cycle.notification_summary_json = json.dumps(notification_summary)

            state.last_heartbeat_at = datetime.now(UTC)
            state.last_completed_cycle_at = datetime.now(UTC)
            state.current_cycle_started_at = None
            account = self.db.scalar(select(VirtualAccount).order_by(VirtualAccount.created_at.asc()))
            if account is not None and account.is_halted:
                state.status = ShadowRunnerStatus.HALTED
                cycle.status = ShadowRunnerCycleStatus.PARTIAL
                self._event(
                    state,
                    datetime.now(UTC),
                    "runner_halted",
                    RiskSeverity.CRITICAL,
                    account.halt_reason or "shadow runner 因 account halt 停住了。",
                    {"cycle_id": cycle.id},
                )
            else:
                state.status = ShadowRunnerStatus.RUNNING if continuous else ShadowRunnerStatus.IDLE
                cycle.status = ShadowRunnerCycleStatus.COMPLETED
                self._event(
                    state,
                    datetime.now(UTC),
                    "cycle_completed",
                    RiskSeverity.INFO,
                    "shadow runner 這一輪已經跑完。",
                    {
                        "cycle_id": cycle.id,
                        "ingested_trades": ingestion_summary["trades"],
                        "shadow_orders_created": shadow_count,
                    },
                )
            cycle.cycle_finished_at = datetime.now(UTC)
            state.metadata_json = json.dumps(
                {
                    "cycle_counter": self._cycle_counter(state),
                    "latest_cycle_id": cycle.id,
                    "selection_interval_cycles": self.settings.shadow_runner_selection_interval_cycles,
                    "snapshot_interval_cycles": self.settings.shadow_runner_snapshot_interval_cycles,
                }
            )
            self.db.add_all([state, cycle])
            self.db.commit()
            self.db.refresh(state)
            self.db.refresh(cycle)
            return RunnerCycleResult(state=state, cycle=cycle)
        except Exception as exc:
            state.status = ShadowRunnerStatus.ERROR
            state.last_error_message = str(exc)
            state.last_heartbeat_at = datetime.now(UTC)
            state.current_cycle_started_at = None
            cycle.status = ShadowRunnerCycleStatus.FAILED
            cycle.error_message = str(exc)
            cycle.cycle_finished_at = datetime.now(UTC)
            self.db.add_all([state, cycle])
            self._event(
                state,
                datetime.now(UTC),
                "cycle_failed",
                RiskSeverity.CRITICAL,
                f"shadow runner 這輪失敗了：{exc}",
                {"cycle_id": cycle.id, "error": str(exc)},
            )
            self.db.commit()
            raise

    def pause(self, runner_name: str = DEFAULT_RUNNER_NAME) -> ShadowRunnerStateResponse:
        state = self._state(runner_name)
        state.status = ShadowRunnerStatus.PAUSED
        state.last_heartbeat_at = datetime.now(UTC)
        self.db.add(state)
        self._event(state, datetime.now(UTC), "runner_paused", RiskSeverity.WARNING, "shadow runner 已暫停。", {})
        self.db.commit()
        self.db.refresh(state)
        return ShadowRunnerStateResponse.model_validate(state)

    def resume(self, runner_name: str = DEFAULT_RUNNER_NAME) -> ShadowRunnerStateResponse:
        state = self._state(runner_name)
        state.status = ShadowRunnerStatus.IDLE
        state.last_heartbeat_at = datetime.now(UTC)
        self.db.add(state)
        self._event(state, datetime.now(UTC), "runner_resumed", RiskSeverity.INFO, "shadow runner 可以繼續跑了。", {})
        self.db.commit()
        self.db.refresh(state)
        return ShadowRunnerStateResponse.model_validate(state)

    def _state(self, runner_name: str) -> ShadowRunnerState:
        state = self.db.scalar(select(ShadowRunnerState).where(ShadowRunnerState.runner_name == runner_name))
        if state is None:
            state = ShadowRunnerState(
                runner_name=runner_name,
                status=ShadowRunnerStatus.IDLE,
                metadata_json=json.dumps({"cycle_counter": 0}),
            )
            self.db.add(state)
            self.db.commit()
            self.db.refresh(state)
        return state

    def _event(self, state: ShadowRunnerState, event_time: datetime, event_type: str, severity: str, message: str, payload: dict[str, object]) -> None:
        self.db.add(
            ShadowRunnerEvent(
                runner_state_id_ref=state.id,
                event_time=event_time,
                event_type=event_type,
                severity=severity,
                message=message,
                payload_json=json.dumps(payload),
            )
        )

    def _cycle_counter(self, state: ShadowRunnerState) -> int:
        if not state.metadata_json:
            return 0
        try:
            return int(json.loads(state.metadata_json).get("cycle_counter", 0))
        except (json.JSONDecodeError, TypeError, ValueError):
            return 0

    def _bump_cycle_counter(self, state: ShadowRunnerState) -> None:
        counter = self._cycle_counter(state) + 1
        payload = {}
        if state.metadata_json:
            try:
                payload = json.loads(state.metadata_json)
            except json.JSONDecodeError:
                payload = {}
        payload["cycle_counter"] = counter
        state.metadata_json = json.dumps(payload)

    def _should_run_selection(self, state: ShadowRunnerState) -> bool:
        interval = max(self.settings.shadow_runner_selection_interval_cycles, 1)
        return self._cycle_counter(state) % interval == 0

    def _should_snapshot(self, state: ShadowRunnerState) -> bool:
        interval = max(self.settings.shadow_runner_snapshot_interval_cycles, 1)
        return self._cycle_counter(state) % interval == 0
