from __future__ import annotations

from datetime import UTC, datetime

from app.core.enums import ExecutionRequestStatus
from app.models.execution import ExecutionRequest
from app.services.execution.interfaces import ConnectorResult, ExecutionConnector


class ConnectorStub(ExecutionConnector):
    """Connector stub that records submission semantics without any external interaction."""

    def submit(self, request: ExecutionRequest) -> ConnectorResult:
        return ConnectorResult(
            accepted=True,
            status=ExecutionRequestStatus.STUB_SUBMITTED,
            payload={
                "mode": request.execution_mode,
                "request_id": request.id,
                "timestamp": datetime.now(UTC).isoformat(),
                "result": "stub_submitted",
                "external_call": False,
            },
        )
