from __future__ import annotations

from typing import Protocol

from app.services.execution.adapters.types import (
    VenueCancelRequest,
    VenueConnectorHealth,
    VenueOrderRequest,
    VenueOrderResponse,
    VenueStatusRequest,
    VenueStatusResponse,
)


class VenueAdapter(Protocol):
    """Normalized non-live venue connector contract."""

    venue_name: str

    def place_order(self, request: VenueOrderRequest) -> VenueOrderResponse:
        ...

    def cancel_order(self, request: VenueCancelRequest) -> VenueOrderResponse:
        ...

    def get_order_status(self, request: VenueStatusRequest) -> VenueStatusResponse:
        ...

    def close_position(self, request: VenueOrderRequest) -> VenueOrderResponse:
        ...

    def health_check(self) -> VenueConnectorHealth:
        ...
