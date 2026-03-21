from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.enums import LegacyExitMode, PositionExitEventType, PositionLifecycleStateType
from app.models.paper import PaperOrder, PaperPosition
from app.models.position_lifecycle import ExitPolicyConfig, PositionExitEvent, PositionLifecycleState
from app.models.trader_selection import TraderSelectionState
from app.schemas.paper import PaperPositionResponse
from app.schemas.shadow import (
    ExitPolicyConfigResponse,
    ExitPolicyConfigUpdateRequest,
    PositionExitEventResponse,
    PositionLifecycleStateDetailResponse,
    PositionLifecycleStateResponse,
)


class PositionLifecycleService:
    """Tracks active-follow vs legacy paper positions and exposes explainable lifecycle state."""

    DEFAULT_POLICY_NAME = "default-exit-policy"

    def __init__(self, db: Session):
        self.db = db

    def get_exit_policy(self) -> ExitPolicyConfigResponse:
        return ExitPolicyConfigResponse.model_validate(self._active_policy())

    def update_exit_policy(self, payload: ExitPolicyConfigUpdateRequest) -> ExitPolicyConfigResponse:
        policy = self._active_policy()
        for field, value in payload.model_dump(exclude_unset=True).items():
            setattr(policy, field, value)
        self.db.add(policy)
        self.db.commit()
        self.db.refresh(policy)
        return ExitPolicyConfigResponse.model_validate(policy)

    def ensure_position_state(self, position: PaperPosition, source_trader_id: int | None, selection_state_at_open: str | None) -> PositionLifecycleState:
        state = self.db.scalar(
            select(PositionLifecycleState).where(PositionLifecycleState.paper_position_id_ref == position.id)
        )
        if state is None:
            state = PositionLifecycleState(
                paper_position_id_ref=position.id,
                lifecycle_state=PositionLifecycleStateType.ACTIVE_FOLLOW,
                source_trader_id_ref=source_trader_id,
                selection_state_at_open=selection_state_at_open,
                managed_by_exit_policy=True,
            )
        else:
            if state.source_trader_id_ref is None:
                state.source_trader_id_ref = source_trader_id
            if state.selection_state_at_open is None:
                state.selection_state_at_open = selection_state_at_open
        self.db.add(state)
        self.db.flush()
        return state

    def list_states(self, state: str | None = None, legacy_only: bool = False) -> list[PositionLifecycleStateDetailResponse]:
        stmt = select(PositionLifecycleState).order_by(PositionLifecycleState.updated_at.desc(), PositionLifecycleState.id.desc())
        if state is not None:
            stmt = stmt.where(PositionLifecycleState.lifecycle_state == state)
        if legacy_only:
            stmt = stmt.where(PositionLifecycleState.lifecycle_state == PositionLifecycleStateType.LEGACY)
        rows = list(self.db.scalars(stmt).all())
        return [self._detail_response(item) for item in rows]

    def get_state(self, position_id: int) -> PositionLifecycleStateDetailResponse | None:
        state = self.db.scalar(select(PositionLifecycleState).where(PositionLifecycleState.paper_position_id_ref == position_id))
        if state is None:
            return None
        return self._detail_response(state)

    def list_exit_events(self, position_id: int | None = None) -> list[PositionExitEventResponse]:
        stmt = select(PositionExitEvent).order_by(PositionExitEvent.created_at.desc(), PositionExitEvent.id.desc())
        if position_id is not None:
            stmt = stmt.where(PositionExitEvent.paper_position_id_ref == position_id)
        rows = list(self.db.scalars(stmt).all())
        return [
            PositionExitEventResponse(
                id=item.id,
                paper_position_id_ref=item.paper_position_id_ref,
                event_type=item.event_type,
                reason=item.reason,
                details_json=self._loads(item.details_json) or None,
                created_at=item.created_at,
            )
            for item in rows
        ]

    def sync_lifecycle_states(self, now: datetime | None = None) -> dict[str, int]:
        now = self._normalize_dt(now or datetime.now(UTC))
        transitioned = 0
        rows = list(
            self.db.scalars(
                select(PositionLifecycleState)
                .where(
                    PositionLifecycleState.lifecycle_state == PositionLifecycleStateType.ACTIVE_FOLLOW,
                    PositionLifecycleState.managed_by_exit_policy.is_(True),
                )
                .order_by(PositionLifecycleState.updated_at.desc(), PositionLifecycleState.id.desc())
            ).all()
        )
        for state in rows:
            position = self.db.get(PaperPosition, state.paper_position_id_ref)
            if position is None or position.status != "open" or state.source_trader_id_ref is None:
                continue
            selection = self.db.scalar(
                select(TraderSelectionState).where(TraderSelectionState.trader_id_ref == state.source_trader_id_ref)
            )
            if selection is None:
                continue
            if selection.state == "active":
                continue
            state.lifecycle_state = PositionLifecycleStateType.LEGACY
            state.became_legacy_at = now
            state.close_policy_reason = "trader_rotated_out"
            self.db.add(state)
            self.record_event(
                position.id,
                PositionExitEventType.MARKED_LEGACY,
                "來源 trader 已不在 active follow set，這筆部位轉成 legacy。",
                {"source_trader_id": state.source_trader_id_ref, "selection_state": selection.state if selection else None},
                created_at=now,
            )
            transitioned += 1
        self.db.commit()
        return {
            "active_follow_count": self._count_states(PositionLifecycleStateType.ACTIVE_FOLLOW),
            "legacy_count": self._count_states(PositionLifecycleStateType.LEGACY),
            "transitioned_to_legacy": transitioned,
        }

    def metrics_snapshot(self) -> dict[str, float]:
        rows = list(self.db.scalars(select(PositionLifecycleState)).all())
        active_pnl = 0.0
        legacy_pnl = 0.0
        legacy_count = 0
        forced_close_count = 0
        legacy_hold_count = 0
        for state in rows:
            position = self.db.get(PaperPosition, state.paper_position_id_ref)
            total_pnl = 0.0
            if position is not None:
                total_pnl = float(position.realized_pnl + position.unrealized_pnl)
            if state.lifecycle_state == PositionLifecycleStateType.ACTIVE_FOLLOW:
                active_pnl += total_pnl
            else:
                legacy_pnl += total_pnl
            if state.lifecycle_state == PositionLifecycleStateType.LEGACY:
                legacy_count += 1
                legacy_hold_count += 1
            if state.lifecycle_state == PositionLifecycleStateType.FORCED_CLOSED:
                forced_close_count += 1
        return {
            "active_follow_pnl": round(active_pnl, 6),
            "legacy_position_pnl": round(legacy_pnl, 6),
            "legacy_position_count": float(legacy_count),
            "forced_close_count": float(forced_close_count),
            "legacy_hold_count": float(legacy_hold_count),
        }

    def has_legacy_position(self, trader_id: int, market_id: int, outcome_id: int, side: str) -> bool:
        rows = list(
            self.db.scalars(
                select(PositionLifecycleState)
                .where(
                    PositionLifecycleState.source_trader_id_ref == trader_id,
                    PositionLifecycleState.lifecycle_state == PositionLifecycleStateType.LEGACY,
                )
            ).all()
        )
        for state in rows:
            position = self.db.get(PaperPosition, state.paper_position_id_ref)
            if (
                position is not None
                and position.status == "open"
                and position.market_id_ref == market_id
                and position.outcome_id_ref == outcome_id
                and position.side == side
            ):
                return True
        return False

    def active_position_for_context(self, trader_id: int, market_id: int, outcome_id: int, side: str) -> PaperPosition | None:
        rows = list(
            self.db.scalars(
                select(PositionLifecycleState)
                .where(
                    PositionLifecycleState.source_trader_id_ref == trader_id,
                    PositionLifecycleState.lifecycle_state == PositionLifecycleStateType.ACTIVE_FOLLOW,
                )
            ).all()
        )
        for state in rows:
            position = self.db.get(PaperPosition, state.paper_position_id_ref)
            if (
                position is not None
                and position.status == "open"
                and position.market_id_ref == market_id
                and position.outcome_id_ref == outcome_id
                and position.side == side
            ):
                return position
        return None

    def record_event(
        self,
        position_id: int,
        event_type: str,
        reason: str,
        details: dict[str, Any] | None = None,
        created_at: datetime | None = None,
    ) -> PositionExitEvent:
        event = PositionExitEvent(
            paper_position_id_ref=position_id,
            event_type=event_type,
            reason=reason,
            details_json=json.dumps(details or {}),
            created_at=self._normalize_dt(created_at or datetime.now(UTC)),
        )
        self.db.add(event)
        self.db.flush()
        return event

    def _active_policy(self) -> ExitPolicyConfig:
        policy = self.db.scalar(select(ExitPolicyConfig).where(ExitPolicyConfig.is_active.is_(True)))
        if policy is None:
            policy = ExitPolicyConfig(
                name=self.DEFAULT_POLICY_NAME,
                is_active=True,
                legacy_exit_mode=LegacyExitMode.HOLD_UNTIL_RESOLUTION,
                timed_exit_hours=24,
                profit_take_pct=0.1,
                stop_loss_pct=0.05,
                max_legacy_positions=3,
                force_close_on_rotation=False,
                force_close_on_halt=True,
                force_close_on_market_disable=True,
            )
            self.db.add(policy)
            self.db.commit()
            self.db.refresh(policy)
        return policy

    def _count_states(self, lifecycle_state: str) -> int:
        return self.db.query(PositionLifecycleState).filter(PositionLifecycleState.lifecycle_state == lifecycle_state).count()

    def _detail_response(self, state: PositionLifecycleState) -> PositionLifecycleStateDetailResponse:
        position = self.db.get(PaperPosition, state.paper_position_id_ref)
        return PositionLifecycleStateDetailResponse(
            **PositionLifecycleStateResponse.model_validate(state).model_dump(),
            position=PaperPositionResponse.model_validate(position).model_dump() if position is not None else {},
        )

    def _loads(self, value: str | None) -> dict[str, Any]:
        if not value:
            return {}
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return {}

    def _normalize_dt(self, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value
