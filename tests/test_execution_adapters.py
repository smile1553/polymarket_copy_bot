import pytest

from app.services.execution.adapters import PolymarketStubAdapter, StubStateTransitionError
from app.services.execution.adapters.types import VenueCancelRequest, VenueOrderRequest, VenueStatusRequest


def test_polymarket_stub_adapter_place_and_status_flow():
    adapter = PolymarketStubAdapter()
    placed = adapter.place_order(
        VenueOrderRequest(
            execution_request_id=1,
            client_order_id="exec-1-1",
            market_id=10,
            outcome_id=11,
            side="buy",
            price=0.61,
            quantity=20.0,
            action_type="place",
        )
    )
    assert placed.status == "accepted"
    assert placed.venue_order_id == "pmstub-exec-1-1"

    working = adapter.get_order_status(
        VenueStatusRequest(
            venue_order_id=placed.venue_order_id,
            client_order_id=placed.client_order_id,
            current_status=placed.status,
        )
    )
    assert working.status == "working"

    filled = adapter.get_order_status(
        VenueStatusRequest(
            venue_order_id=placed.venue_order_id,
            client_order_id=placed.client_order_id,
            current_status=working.status,
        )
    )
    assert filled.status == "filled"


def test_polymarket_stub_adapter_rejects_invalid_cancel_transition():
    adapter = PolymarketStubAdapter()

    with pytest.raises(StubStateTransitionError):
        adapter.cancel_order(
            VenueCancelRequest(
                execution_request_id=1,
                venue_order_id="pmstub-exec-1-1",
                client_order_id="exec-1-1",
                current_status="filled",
            )
        )
