from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from app.models.execution import ExecutionRequest, SignerProfile


@dataclass
class ConnectorResult:
    accepted: bool
    status: str
    payload: dict[str, object]
    failure_reason: str | None = None


class ExecutionConnector(Protocol):
    """Non-live execution connector contract."""

    def submit(self, request: ExecutionRequest) -> ConnectorResult:
        ...


class SignerBoundary(Protocol):
    """Signer isolation contract. No private key handling is allowed in this phase."""

    def validate_profile(self, signer_profile: SignerProfile | None) -> tuple[bool, str]:
        ...
