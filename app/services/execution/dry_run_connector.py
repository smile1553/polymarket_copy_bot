from __future__ import annotations

from datetime import UTC, datetime

from app.core.enums import BoundaryExecutionMode, ExecutionRequestStatus
from app.models.execution import ExecutionRequest
from app.services.execution.interfaces import ConnectorResult, ExecutionConnector


class DryRunConnector(ExecutionConnector):
    """Deterministic connector that simulates execution locally and never leaves the process."""

    def submit(self, request: ExecutionRequest) -> ConnectorResult:
        timestamp = datetime.now(UTC).isoformat()
        if request.execution_mode == BoundaryExecutionMode.DRY_RUN:
            return ConnectorResult(
                accepted=True,
                status=ExecutionRequestStatus.DRY_RUN_COMPLETED,
                payload={
                    "mode": request.execution_mode,
                    "request_id": request.id,
                    "timestamp": timestamp,
                    "result": "dry_run_completed",
                },
            )
        return ConnectorResult(
            accepted=True,
            status=ExecutionRequestStatus.STUB_SUBMITTED,
            payload={
                "mode": request.execution_mode,
                "request_id": request.id,
                "timestamp": timestamp,
                "result": "stub_submitted",
            },
        )
