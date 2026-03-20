from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class VenueOrderRequest:
    """Normalized venue order payload used by adapter implementations."""

    execution_request_id: int
    client_order_id: str
    market_id: int | None
    outcome_id: int | None
    side: str | None
    price: float | None
    quantity: float | None
    action_type: str
    metadata: dict[str, object] = field(default_factory=dict)


@dataclass(slots=True)
class VenueCancelRequest:
    """Cancellation payload for an existing venue order."""

    execution_request_id: int
    venue_order_id: str
    client_order_id: str
    current_status: str
    metadata: dict[str, object] = field(default_factory=dict)


@dataclass(slots=True)
class VenueStatusRequest:
    """Status lookup payload for an existing venue order."""

    venue_order_id: str
    client_order_id: str
    current_status: str


@dataclass(slots=True)
class VenueOrderResponse:
    """Adapter response for place/cancel/close order actions."""

    venue_name: str
    venue_order_id: str
    client_order_id: str
    action_type: str
    status: str
    accepted: bool
    message: str
    payload: dict[str, object] = field(default_factory=dict)


@dataclass(slots=True)
class VenueStatusResponse:
    """Adapter response for a status query."""

    venue_name: str
    venue_order_id: str
    client_order_id: str
    status: str
    message: str
    payload: dict[str, object] = field(default_factory=dict)


@dataclass(slots=True)
class VenueConnectorHealth:
    """Deterministic connector health response for non-live adapters."""

    venue_name: str
    ok: bool
    mode: str
    message: str
    payload: dict[str, object] = field(default_factory=dict)


@dataclass(slots=True)
class VenueErrorResponse:
    """Structured error payload returned by adapter-facing services."""

    error_type: str
    message: str
    details: dict[str, object] = field(default_factory=dict)
