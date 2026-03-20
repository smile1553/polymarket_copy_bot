from __future__ import annotations

import json
from datetime import UTC, datetime

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.core.enums import (
    AuditEventLevel,
    BoundaryExecutionMode,
    ExecutionRequestStatus,
    ExecutionRequestedAction,
    VenueOrderActionType,
    VenueOrderStatus,
)
from app.models.execution import ExecutionAuditLog, ExecutionRequest, SignerProfile
from app.models.market import MarketOutcome
from app.models.paper import PaperOrder
from app.models.trade_signal import TradeSignal
from app.models.venue import VenueOrder, VenueOrderEvent
from app.schemas.execution import (
    ConnectorHealthResponse,
    ExecutionRequestCreateRequest,
    ExecutionRequestDetailResponse,
    ExecutionRequestResponse,
    ExecutionValidationResponse,
    SignerProfileCreateRequest,
    SignerProfileResponse,
    SignerProfileUpdateRequest,
    VenueOrderDetailResponse,
    VenueOrderResponse,
)
from app.services.execution.adapters import (
    PolymarketStubAdapter,
    StubStateTransitionError,
    UnsupportedActionError,
    VenueAdapterError,
    VenueCancelRequest,
    VenueOrderRequest,
    VenueStatusRequest,
)
from app.services.execution.capability_registry import CapabilityRegistry
from app.services.execution.deployment_checklist_service import DeploymentChecklistService
from app.services.execution.dry_run_connector import DryRunConnector
from app.services.execution.preflight_service import ExecutionPreflightService
from app.services.execution.readiness_service import ReadinessService
from app.services.execution.runbook_service import RunbookService
from app.services.execution.security_review_service import SecurityReviewService
from app.services.execution.threat_model_service import ThreatModelService


class ExecutionService:
    """Owns the non-live execution boundary and venue adapter lifecycle."""

    def __init__(self, db: Session):
        self.db = db
        self.readiness = ReadinessService(db)
        self.capabilities = CapabilityRegistry()
        self.threats = ThreatModelService(db)
        self.checklists = DeploymentChecklistService(db)
        self.security_reviews = SecurityReviewService(db)
        self.runbooks = RunbookService(db)
        self.preflight = ExecutionPreflightService(db)
        self.dry_run_connector = DryRunConnector()
        self.stub_adapter = PolymarketStubAdapter()

    def create_request(self, payload: ExecutionRequestCreateRequest) -> ExecutionRequestResponse:
        signal = self.db.get(TradeSignal, payload.signal_id_ref) if payload.signal_id_ref else None
        paper_order = self.db.get(PaperOrder, payload.paper_order_id_ref) if payload.paper_order_id_ref else None
        outcome = self.db.get(MarketOutcome, payload.outcome_id_ref) if payload.outcome_id_ref else None

        request = ExecutionRequest(
            signal_id_ref=payload.signal_id_ref,
            paper_order_id_ref=payload.paper_order_id_ref,
            execution_mode=payload.execution_mode,
            requested_action=payload.requested_action,
            trader_id_ref=payload.trader_id_ref or (signal.trader_id if signal else paper_order.trader_id_ref if paper_order else None),
            market_id_ref=payload.market_id_ref or (signal.market_id if signal else paper_order.market_id_ref if paper_order else None),
            outcome_id_ref=payload.outcome_id_ref or (paper_order.outcome_id_ref if paper_order else None),
            side=payload.side or (paper_order.side if paper_order else signal.source_trade.side if signal and signal.source_trade else None),
            requested_price=payload.requested_price or (paper_order.effective_price if paper_order else outcome.price if outcome else None),
            requested_quantity=payload.requested_quantity or (paper_order.requested_quantity if paper_order else None),
            status=ExecutionRequestStatus.PENDING,
            request_payload_json=json.dumps(payload.model_dump()),
        )
        self.db.add(request)
        self.db.flush()
        self._audit(request, "request_created", AuditEventLevel.INFO, "Execution request created.")
        self.db.commit()
        self.db.refresh(request)
        return ExecutionRequestResponse.model_validate(request)

    def list_requests(
        self,
        status: str | None = None,
        execution_mode: str | None = None,
        trader_id: int | None = None,
        market_id: int | None = None,
        started_from: datetime | None = None,
        started_to: datetime | None = None,
    ) -> list[ExecutionRequestResponse]:
        stmt: Select[tuple[ExecutionRequest]] = select(ExecutionRequest).order_by(ExecutionRequest.created_at.desc())
        if status is not None:
            stmt = stmt.where(ExecutionRequest.status == status)
        if execution_mode is not None:
            stmt = stmt.where(ExecutionRequest.execution_mode == execution_mode)
        if trader_id is not None:
            stmt = stmt.where(ExecutionRequest.trader_id_ref == trader_id)
        if market_id is not None:
            stmt = stmt.where(ExecutionRequest.market_id_ref == market_id)
        if started_from is not None:
            stmt = stmt.where(ExecutionRequest.created_at >= started_from)
        if started_to is not None:
            stmt = stmt.where(ExecutionRequest.created_at <= started_to)
        rows = self.db.scalars(stmt).all()
        return [ExecutionRequestResponse.model_validate(item) for item in rows]

    def get_request(self, request_id: int) -> ExecutionRequestDetailResponse | None:
        request = self.db.get(ExecutionRequest, request_id)
        if request is None:
            return None
        return self._request_detail_response(request)

    def validate_request(self, request_id: int) -> ExecutionValidationResponse | None:
        request = self.db.get(ExecutionRequest, request_id)
        if request is None:
            return None
        result = self.preflight.validate_request(request)
        request.validation_summary_json = json.dumps(result.summary)
        request.failure_reason = result.failure_reason
        request.status = ExecutionRequestStatus.VALIDATED if result.valid else ExecutionRequestStatus.REJECTED
        self.db.add(request)
        self._audit(
            request,
            "preflight_validation",
            AuditEventLevel.INFO if result.valid else AuditEventLevel.WARNING,
            "Execution preflight completed." if result.valid else result.failure_reason or "Execution preflight rejected.",
            metadata=result.summary,
        )
        self.db.commit()
        return ExecutionValidationResponse(
            execution_request_id=request.id,
            status=request.status,
            valid=result.valid,
            summary=result.summary,
            failure_reason=result.failure_reason,
        )

    def execute_request(self, request_id: int) -> ExecutionRequestDetailResponse | None:
        request = self.db.get(ExecutionRequest, request_id)
        if request is None:
            return None
        if request.execution_mode == BoundaryExecutionMode.CONNECTOR_STUB:
            return self.submit_to_stub(request_id)

        self._ensure_validated(request)
        connector_result = self.dry_run_connector.submit(request)
        request.status = connector_result.status
        request.response_payload_json = json.dumps(connector_result.payload)
        request.failure_reason = connector_result.failure_reason
        self.db.add(request)
        self._audit(
            request,
            "execution_submitted",
            AuditEventLevel.INFO if connector_result.accepted else AuditEventLevel.ERROR,
            "Execution request processed by dry-run connector boundary.",
            metadata=connector_result.payload,
        )
        self.db.commit()
        return self._request_detail_response(request)

    def submit_to_stub(self, request_id: int) -> ExecutionRequestDetailResponse | None:
        request = self.db.get(ExecutionRequest, request_id)
        if request is None:
            return None
        self.readiness.ensure_stub_execution_allowed()
        connector_profile = self.readiness.default_connector_for_venue(self.stub_adapter.venue_name)
        self.readiness.ensure_connector_profile_executable(connector_profile)
        self._ensure_validated(request)
        try:
            venue_request = self._build_venue_order_request(request)
            if venue_request.action_type == VenueOrderActionType.CLOSE:
                adapter_response = self.stub_adapter.close_position(venue_request)
            else:
                adapter_response = self.stub_adapter.place_order(venue_request)

            venue_order = VenueOrder(
                execution_request_id_ref=request.id,
                venue_name=adapter_response.venue_name,
                venue_order_id=adapter_response.venue_order_id,
                client_order_id=adapter_response.client_order_id,
                action_type=adapter_response.action_type,
                status=adapter_response.status,
                request_payload_json=json.dumps(self._venue_request_payload(venue_request)),
                response_payload_json=json.dumps(adapter_response.payload),
            )
            self.db.add(venue_order)
            self.db.flush()
            self._record_venue_event(
                venue_order,
                event_type="submitted",
                message=adapter_response.message,
                metadata=adapter_response.payload,
            )
            request.status = ExecutionRequestStatus.STUB_SUBMITTED
            request.response_payload_json = json.dumps(
                {
                    "mode": request.execution_mode,
                    "request_id": request.id,
                    "venue_name": adapter_response.venue_name,
                    "venue_order_id": adapter_response.venue_order_id,
                    "status": adapter_response.status,
                }
            )
            request.failure_reason = None
            self.db.add(request)
            self._audit(
                request,
                "stub_submission",
                AuditEventLevel.INFO,
                "Execution request routed through venue stub adapter.",
                metadata={"venue_order_id": adapter_response.venue_order_id, "status": adapter_response.status},
            )
            self.db.commit()
            self.db.refresh(request)
            return self._request_detail_response(request)
        except VenueAdapterError as exc:
            self._handle_adapter_error(request, exc, "stub_submission_failed")
            raise

    def cancel_request(self, request_id: int) -> ExecutionRequestDetailResponse | None:
        request = self.db.get(ExecutionRequest, request_id)
        if request is None:
            return None
        venue_order = self._latest_venue_order(request)
        if venue_order is None:
            raise UnsupportedActionError(
                message="Execution request has no venue order to cancel.",
                details={"execution_request_id": request.id},
            )
        try:
            adapter_response = self.stub_adapter.cancel_order(
                VenueCancelRequest(
                    execution_request_id=request.id,
                    venue_order_id=venue_order.venue_order_id,
                    client_order_id=venue_order.client_order_id,
                    current_status=venue_order.status,
                )
            )
            venue_order.status = adapter_response.status
            venue_order.response_payload_json = json.dumps(adapter_response.payload)
            self.db.add(venue_order)
            self._record_venue_event(
                venue_order,
                event_type="cancelled",
                message=adapter_response.message,
                metadata=adapter_response.payload,
            )
            request.response_payload_json = json.dumps(
                {
                    "mode": request.execution_mode,
                    "request_id": request.id,
                    "venue_order_id": venue_order.venue_order_id,
                    "status": venue_order.status,
                }
            )
            request.failure_reason = None
            self.db.add(request)
            self._audit(
                request,
                "stub_cancel",
                AuditEventLevel.INFO,
                "Venue stub cancellation completed.",
                metadata={"venue_order_id": venue_order.venue_order_id, "status": venue_order.status},
            )
            self.db.commit()
            return self._request_detail_response(request)
        except VenueAdapterError as exc:
            self._handle_adapter_error(request, exc, "stub_cancel_failed")
            raise

    def sync_request_status(self, request_id: int) -> ExecutionRequestDetailResponse | None:
        request = self.db.get(ExecutionRequest, request_id)
        if request is None:
            return None
        venue_order = self._latest_venue_order(request)
        if venue_order is None:
            raise UnsupportedActionError(
                message="Execution request has no venue order status to query.",
                details={"execution_request_id": request.id},
            )
        try:
            status_response = self.stub_adapter.get_order_status(
                VenueStatusRequest(
                    venue_order_id=venue_order.venue_order_id,
                    client_order_id=venue_order.client_order_id,
                    current_status=venue_order.status,
                )
            )
            previous_status = venue_order.status
            venue_order.status = status_response.status
            venue_order.response_payload_json = json.dumps(status_response.payload)
            self.db.add(venue_order)
            self._record_venue_event(
                venue_order,
                event_type="status_update",
                message=status_response.message,
                metadata={
                    **status_response.payload,
                    "previous_status": previous_status,
                    "status": status_response.status,
                },
            )
            if status_response.status == VenueOrderStatus.REJECTED:
                request.status = ExecutionRequestStatus.FAILED
                request.failure_reason = "Venue adapter reported a rejected order."
            self.db.add(request)
            self._audit(
                request,
                "stub_status_sync",
                AuditEventLevel.INFO,
                "Venue stub status sync completed.",
                metadata={"previous_status": previous_status, "status": status_response.status},
            )
            self.db.commit()
            return self._request_detail_response(request)
        except VenueAdapterError as exc:
            self._handle_adapter_error(request, exc, "stub_status_sync_failed")
            raise

    def connector_health(self) -> list[ConnectorHealthResponse]:
        health = self.stub_adapter.health_check()
        return [
            ConnectorHealthResponse(
                venue_name=health.venue_name,
                ok=health.ok,
                mode=health.mode,
                message=health.message,
                payload=health.payload,
            )
        ]

    def list_venue_orders(
        self,
        status: str | None = None,
        venue_name: str | None = None,
        action_type: str | None = None,
        execution_request_id: int | None = None,
        started_from: datetime | None = None,
        started_to: datetime | None = None,
    ) -> list[VenueOrderResponse]:
        stmt: Select[tuple[VenueOrder]] = select(VenueOrder).order_by(VenueOrder.created_at.desc())
        if status is not None:
            stmt = stmt.where(VenueOrder.status == status)
        if venue_name is not None:
            stmt = stmt.where(VenueOrder.venue_name == venue_name)
        if action_type is not None:
            stmt = stmt.where(VenueOrder.action_type == action_type)
        if execution_request_id is not None:
            stmt = stmt.where(VenueOrder.execution_request_id_ref == execution_request_id)
        if started_from is not None:
            stmt = stmt.where(VenueOrder.created_at >= started_from)
        if started_to is not None:
            stmt = stmt.where(VenueOrder.created_at <= started_to)
        rows = self.db.scalars(stmt).all()
        return [VenueOrderResponse.model_validate(item) for item in rows]

    def get_venue_order(self, venue_order_id: int) -> VenueOrderDetailResponse | None:
        venue_order = self.db.get(VenueOrder, venue_order_id)
        if venue_order is None:
            return None
        return VenueOrderDetailResponse(
            **VenueOrderResponse.model_validate(venue_order).model_dump(),
            events=[self._venue_event_response(item) for item in venue_order.events],
        )

    def list_signers(self) -> list[SignerProfileResponse]:
        signers = list(self.db.scalars(select(SignerProfile).order_by(SignerProfile.created_at.desc())).all())
        return [SignerProfileResponse.model_validate(item) for item in signers]

    def create_signer(self, payload: SignerProfileCreateRequest) -> SignerProfileResponse:
        if payload.is_active:
            self._deactivate_all_signers()
        signer = SignerProfile(
            name=payload.name,
            mode=payload.mode,
            is_active=payload.is_active,
            description=payload.description,
        )
        self.db.add(signer)
        self.db.commit()
        self.db.refresh(signer)
        return SignerProfileResponse.model_validate(signer)

    def update_signer(self, signer_id: int, payload: SignerProfileUpdateRequest) -> SignerProfileResponse | None:
        signer = self.db.get(SignerProfile, signer_id)
        if signer is None:
            return None
        if payload.mode is not None:
            signer.mode = payload.mode
        if payload.description is not None:
            signer.description = payload.description
        if payload.is_active is not None:
            if payload.is_active:
                self._deactivate_all_signers()
            signer.is_active = payload.is_active
        self.db.add(signer)
        self.db.commit()
        self.db.refresh(signer)
        return SignerProfileResponse.model_validate(signer)

    def _request_detail_response(self, request: ExecutionRequest) -> ExecutionRequestDetailResponse:
        connector_profile = None
        readiness_summary = None
        capability_summary = None
        linked_runbooks = self.runbooks.summaries_for_types({"emergency_stop", "connector_review", "config_change"})
        if request.execution_mode == BoundaryExecutionMode.CONNECTOR_STUB:
            connector_profile = self.readiness.connector_summary_for_venue(self.stub_adapter.venue_name)
            connector_entity = self.readiness.default_connector_for_venue(self.stub_adapter.venue_name)
            if connector_profile is not None:
                readiness_summary = self.readiness.latest_readiness_for_connector(connector_profile.id)
            capability_summary = self.capabilities.capabilities_for_profile(connector_entity)
        return ExecutionRequestDetailResponse(
            **ExecutionRequestResponse.model_validate(request).model_dump(),
            audit_logs=[self._audit_response(log) for log in sorted(request.audit_logs, key=lambda item: item.created_at)],
            venue_orders=[VenueOrderResponse.model_validate(item) for item in sorted(request.venue_orders, key=lambda item: item.created_at)],
            connector_profile=connector_profile,
            readiness_status_summary=readiness_summary,
            active_environment_guardrail=self.readiness.active_guardrail_summary(),
            capability_summary=capability_summary or None,
            latest_threat_summary=self.threats.latest_summary(),
            latest_checklist_summary=self.checklists.latest_summary(),
            latest_security_review_summary=self.security_reviews.latest_summary(),
            linked_runbooks=linked_runbooks,
        )

    def _ensure_validated(self, request: ExecutionRequest) -> None:
        if request.status == ExecutionRequestStatus.VALIDATED:
            return
        validation = self.preflight.validate_request(request)
        request.validation_summary_json = json.dumps(validation.summary)
        request.failure_reason = validation.failure_reason
        if not validation.valid:
            request.status = ExecutionRequestStatus.REJECTED
            self.db.add(request)
            self._audit(
                request,
                "execution_blocked",
                AuditEventLevel.WARNING,
                validation.failure_reason or "Execution blocked.",
                metadata=validation.summary,
            )
            self.db.commit()
            raise UnsupportedActionError(
                message=validation.failure_reason or "Execution request failed preflight validation.",
                details=validation.summary,
            )
        request.status = ExecutionRequestStatus.VALIDATED
        self.db.add(request)
        self._audit(
            request,
            "preflight_validation",
            AuditEventLevel.INFO,
            "Execution preflight completed.",
            metadata=validation.summary,
        )
        self.db.flush()

    def _build_venue_order_request(self, request: ExecutionRequest) -> VenueOrderRequest:
        action_type = self._map_requested_action(request.requested_action)
        return VenueOrderRequest(
            execution_request_id=request.id,
            client_order_id=self._client_order_id(request),
            market_id=request.market_id_ref,
            outcome_id=request.outcome_id_ref,
            side=request.side,
            price=request.requested_price,
            quantity=request.requested_quantity,
            action_type=action_type,
            metadata={
                "execution_mode": request.execution_mode,
                "signal_id_ref": request.signal_id_ref,
                "paper_order_id_ref": request.paper_order_id_ref,
            },
        )

    def _map_requested_action(self, requested_action: str) -> str:
        if requested_action == ExecutionRequestedAction.PLACE_ORDER:
            return VenueOrderActionType.PLACE
        if requested_action == ExecutionRequestedAction.CLOSE_POSITION:
            return VenueOrderActionType.CLOSE
        raise UnsupportedActionError(
            message="Requested action is not supported for stub submission.",
            details={"requested_action": requested_action},
        )

    def _client_order_id(self, request: ExecutionRequest) -> str:
        return f"exec-{request.id}-{len(request.venue_orders) + 1}"

    def _latest_venue_order(self, request: ExecutionRequest) -> VenueOrder | None:
        if not request.venue_orders:
            return None
        return sorted(request.venue_orders, key=lambda item: item.created_at)[-1]

    def _record_venue_event(
        self,
        venue_order: VenueOrder,
        event_type: str,
        message: str,
        metadata: dict[str, object] | None = None,
    ) -> None:
        self.db.add(
            VenueOrderEvent(
                venue_order_id_ref=venue_order.id,
                event_type=event_type,
                event_message=message,
                metadata_json=json.dumps(metadata) if metadata is not None else None,
            )
        )

    def _handle_adapter_error(self, request: ExecutionRequest, exc: VenueAdapterError, event_type: str) -> None:
        request.status = ExecutionRequestStatus.FAILED
        request.failure_reason = exc.message
        request.response_payload_json = json.dumps(exc.to_dict())
        self.db.add(request)
        level = AuditEventLevel.WARNING if isinstance(exc, StubStateTransitionError) else AuditEventLevel.ERROR
        self._audit(request, event_type, level, exc.message, metadata=exc.to_dict())
        self.db.commit()

    def _deactivate_all_signers(self) -> None:
        for signer in self.db.scalars(select(SignerProfile).where(SignerProfile.is_active.is_(True))).all():
            signer.is_active = False
            self.db.add(signer)
        self.db.flush()

    def _audit(
        self,
        request: ExecutionRequest,
        event_type: str,
        level: str,
        message: str,
        metadata: dict[str, object] | None = None,
    ) -> None:
        self.db.add(
            ExecutionAuditLog(
                execution_request_id_ref=request.id,
                event_type=event_type,
                event_level=level,
                message=message,
                metadata_json=json.dumps(metadata) if metadata is not None else None,
            )
        )

    def _audit_response(self, log: ExecutionAuditLog):
        from app.schemas.execution import ExecutionAuditLogResponse

        return ExecutionAuditLogResponse.model_validate(log)

    def _venue_event_response(self, event: VenueOrderEvent):
        from app.schemas.execution import VenueOrderEventResponse

        return VenueOrderEventResponse.model_validate(event)

    def _venue_request_payload(self, request: VenueOrderRequest) -> dict[str, object]:
        return {
            "execution_request_id": request.execution_request_id,
            "client_order_id": request.client_order_id,
            "market_id": request.market_id,
            "outcome_id": request.outcome_id,
            "side": request.side,
            "price": request.price,
            "quantity": request.quantity,
            "action_type": request.action_type,
            "metadata": request.metadata,
        }
