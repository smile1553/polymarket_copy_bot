from __future__ import annotations

from app.core.enums import (
    VenueName,
    VenueOrderActionType,
    VenueOrderStatus,
)
from app.services.execution.adapters.base import VenueAdapter
from app.services.execution.adapters.errors import (
    PricingUnavailableError,
    StubStateTransitionError,
    UnsupportedActionError,
    ValidationError,
)
from app.services.execution.adapters.types import (
    VenueCancelRequest,
    VenueConnectorHealth,
    VenueOrderRequest,
    VenueOrderResponse,
    VenueStatusRequest,
    VenueStatusResponse,
)


class PolymarketStubAdapter(VenueAdapter):
    """Deterministic Polymarket-style adapter that never makes external calls."""

    venue_name = VenueName.POLYMARKET_STUB

    def place_order(self, request: VenueOrderRequest) -> VenueOrderResponse:
        self._validate_order_request(request)
        return VenueOrderResponse(
            venue_name=self.venue_name,
            venue_order_id=self._venue_order_id(request.client_order_id),
            client_order_id=request.client_order_id,
            action_type=VenueOrderActionType.PLACE,
            status=VenueOrderStatus.ACCEPTED,
            accepted=True,
            message="Stub venue accepted normalized order request.",
            payload={
                "external_call": False,
                "market_id": request.market_id,
                "outcome_id": request.outcome_id,
                "side": request.side,
                "price": request.price,
                "quantity": request.quantity,
            },
        )

    def cancel_order(self, request: VenueCancelRequest) -> VenueOrderResponse:
        if request.current_status not in {VenueOrderStatus.ACCEPTED, VenueOrderStatus.WORKING}:
            raise StubStateTransitionError(
                message="Stub cancellation is only allowed for accepted or working orders.",
                details={
                    "current_status": request.current_status,
                    "venue_order_id": request.venue_order_id,
                },
            )
        return VenueOrderResponse(
            venue_name=self.venue_name,
            venue_order_id=request.venue_order_id,
            client_order_id=request.client_order_id,
            action_type=VenueOrderActionType.CANCEL,
            status=VenueOrderStatus.CANCELLED,
            accepted=True,
            message="Stub venue cancelled the order deterministically.",
            payload={"external_call": False},
        )

    def get_order_status(self, request: VenueStatusRequest) -> VenueStatusResponse:
        next_status = self._next_status(request.current_status)
        return VenueStatusResponse(
            venue_name=self.venue_name,
            venue_order_id=request.venue_order_id,
            client_order_id=request.client_order_id,
            status=next_status,
            message="Stub venue returned deterministic order status.",
            payload={
                "external_call": False,
                "previous_status": request.current_status,
            },
        )

    def close_position(self, request: VenueOrderRequest) -> VenueOrderResponse:
        self._validate_order_request(request)
        return VenueOrderResponse(
            venue_name=self.venue_name,
            venue_order_id=self._venue_order_id(request.client_order_id),
            client_order_id=request.client_order_id,
            action_type=VenueOrderActionType.CLOSE,
            status=VenueOrderStatus.ACCEPTED,
            accepted=True,
            message="Stub venue accepted close-position request.",
            payload={
                "external_call": False,
                "market_id": request.market_id,
                "outcome_id": request.outcome_id,
                "side": request.side,
                "price": request.price,
                "quantity": request.quantity,
            },
        )

    def health_check(self) -> VenueConnectorHealth:
        return VenueConnectorHealth(
            venue_name=self.venue_name,
            ok=True,
            mode="stub_only",
            message="Polymarket stub connector is available for deterministic non-live testing.",
            payload={"external_call": False},
        )

    def _validate_order_request(self, request: VenueOrderRequest) -> None:
        if request.quantity is None or request.quantity <= 0:
            raise ValidationError(
                message="Positive quantity is required for venue submission.",
                details={"quantity": request.quantity},
            )
        if request.price is None:
            raise PricingUnavailableError(
                message="Venue submission requires a normalized price.",
                details={"price": request.price},
            )
        if request.action_type not in {VenueOrderActionType.PLACE, VenueOrderActionType.CLOSE}:
            raise UnsupportedActionError(
                message="Stub adapter only supports place and close submission requests.",
                details={"action_type": request.action_type},
            )

    def _next_status(self, current_status: str) -> str:
        transitions = {
            VenueOrderStatus.ACCEPTED: VenueOrderStatus.WORKING,
            VenueOrderStatus.WORKING: VenueOrderStatus.FILLED,
            VenueOrderStatus.FILLED: VenueOrderStatus.FILLED,
            VenueOrderStatus.CANCELLED: VenueOrderStatus.CANCELLED,
            VenueOrderStatus.REJECTED: VenueOrderStatus.REJECTED,
            VenueOrderStatus.EXPIRED: VenueOrderStatus.EXPIRED,
        }
        if current_status not in transitions:
            raise StubStateTransitionError(
                message="Unsupported stub venue status transition.",
                details={"current_status": current_status},
            )
        return transitions[current_status]

    def _venue_order_id(self, client_order_id: str) -> str:
        return f"pmstub-{client_order_id}"
