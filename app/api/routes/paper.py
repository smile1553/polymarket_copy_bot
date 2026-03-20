from datetime import datetime

from fastapi import APIRouter, HTTPException, Query

from app.api.deps import DbSession
from app.schemas.paper import (
    AssociatedExecutionRequestResponse,
    ApprovalEventResponse,
    PaperOrderDetailResponse,
    PaperOrderResponse,
    PaperPositionResponse,
    PaperPositionSummary,
)
from app.services.paper_execution_service import PaperExecutionService
from app.schemas.execution import ExecutionRequestResponse, VenueOrderEventResponse, VenueOrderResponse

paper_router = APIRouter(prefix="/api/paper", tags=["paper"])
approval_router = APIRouter(prefix="/api/approvals", tags=["approvals"])


@paper_router.get("/orders", response_model=list[PaperOrderResponse])
def list_paper_orders(
    db: DbSession,
    trader_id: int | None = None,
    market_id: int | None = None,
    status: str | None = None,
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
) -> list[PaperOrderResponse]:
    return PaperExecutionService(db).list_orders(
        trader_id=trader_id,
        market_id=market_id,
        status=status,
        started_from=start_date,
        started_to=end_date,
    )


@paper_router.get("/orders/{order_id}", response_model=PaperOrderDetailResponse)
def get_paper_order(order_id: int, db: DbSession) -> PaperOrderDetailResponse:
    order = PaperExecutionService(db).get_order_entity(order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Paper order not found.")
    base = PaperOrderResponse.model_validate(order)
    venue_orders = [
        VenueOrderResponse.model_validate(item)
        for request in order.execution_requests
        for item in sorted(request.venue_orders, key=lambda row: row.created_at)
    ]
    recent_events = [
        VenueOrderEventResponse.model_validate(event)
        for request in order.execution_requests
        for venue_order in request.venue_orders
        for event in sorted(venue_order.events, key=lambda row: row.created_at, reverse=True)[:2]
    ]
    recent_events = sorted(recent_events, key=lambda row: row.created_at, reverse=True)[:5]
    return PaperOrderDetailResponse(
        **base.model_dump(),
        associated_execution_requests=[
            AssociatedExecutionRequestResponse(
                **ExecutionRequestResponse.model_validate(item).model_dump(),
                relationship_type="shared_paper_order_reference",
            )
            for item in order.execution_requests
        ],
        related_venue_orders=venue_orders,
        recent_venue_order_events=recent_events,
        latest_venue_order_status=venue_orders[-1].status if venue_orders else None,
    )


@paper_router.get("/positions", response_model=list[PaperPositionResponse])
def list_paper_positions(
    db: DbSession,
    market_id: int | None = None,
    status: str | None = None,
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    ) -> list[PaperPositionResponse]:
    return PaperExecutionService(db).list_positions(
        market_id=market_id,
        status=status,
        started_from=start_date,
        started_to=end_date,
    )


@paper_router.get("/positions/summary", response_model=PaperPositionSummary)
def get_paper_position_summary(db: DbSession) -> PaperPositionSummary:
    return PaperPositionSummary(**PaperExecutionService(db).get_position_summary())


@paper_router.get("/positions/{position_id}", response_model=PaperPositionResponse)
def get_paper_position(position_id: int, db: DbSession) -> PaperPositionResponse:
    position = PaperExecutionService(db).get_position(position_id)
    if position is None:
        raise HTTPException(status_code=404, detail="Paper position not found.")
    return position


@approval_router.get("", response_model=list[ApprovalEventResponse])
def list_approval_events(
    db: DbSession,
    trader_id: int | None = None,
    market_id: int | None = None,
    decision_type: str | None = None,
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
) -> list[ApprovalEventResponse]:
    events = PaperExecutionService(db).list_approval_events(
        trader_id=trader_id,
        market_id=market_id,
        decision_type=decision_type,
        started_from=start_date,
        started_to=end_date,
    )
    return [ApprovalEventResponse.model_validate(item) for item in events]
