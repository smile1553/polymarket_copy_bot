from datetime import datetime

from fastapi import APIRouter, HTTPException, Query, status

from app.api.deps import DbSession
from app.schemas.simulation import (
    SimulatedTradeResponse,
    SimulationRunExecutionResponse,
    SimulationRunRequest,
    SimulationRunResponse,
    TraderSimulationSummary,
)
from app.services.simulation_service import SimulationService

router = APIRouter(prefix="/api/simulation", tags=["simulation"])


@router.get("/results", response_model=list[SimulatedTradeResponse])
def list_simulation_results(
    db: DbSession,
    trader_id: int | None = None,
    market_id: int | None = None,
    status: str | None = None,
    simulation_run_id: int | None = None,
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
) -> list[SimulatedTradeResponse]:
    return SimulationService(db).list_results(
        trader_id=trader_id,
        market_id=market_id,
        status=status,
        simulation_run_id=simulation_run_id,
        started_from=start_date,
        started_to=end_date,
    )


@router.get("/results/{result_id}", response_model=SimulatedTradeResponse)
def get_simulation_result(result_id: int, db: DbSession) -> SimulatedTradeResponse:
    result = SimulationService(db).get_result(result_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Simulation result not found.")
    return result


@router.get("/trader/{trader_id}", response_model=TraderSimulationSummary)
def get_trader_simulation_summary(trader_id: int, db: DbSession) -> TraderSimulationSummary:
    summary = SimulationService(db).get_trader_summary(trader_id)
    if summary is None:
        raise HTTPException(status_code=404, detail="Trader not found.")
    return summary


@router.post("/run", response_model=SimulationRunExecutionResponse, status_code=status.HTTP_201_CREATED)
def run_simulation(payload: SimulationRunRequest, db: DbSession) -> SimulationRunExecutionResponse:
    run, results = SimulationService(db).run_batch(payload)
    return SimulationRunExecutionResponse(
        run=SimulationRunResponse.model_validate(run),
        results=[SimulatedTradeResponse.model_validate(item) for item in results],
    )
