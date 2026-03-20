from fastapi import APIRouter, HTTPException

from app.api.deps import DbSession
from app.demo.demo_scenarios import DemoScenarioService
from app.schemas.demo import DemoOverviewResponse, DemoScenarioResponse, DemoScenarioSummary

router = APIRouter(prefix="/api/demo", tags=["demo"])


@router.get("/scenarios", response_model=list[DemoScenarioSummary], summary="List deterministic demo scenarios")
def list_demo_scenarios(db: DbSession) -> list[DemoScenarioSummary]:
    return DemoScenarioService(db).list_scenarios()


@router.get("/scenarios/{name}", response_model=DemoScenarioResponse, summary="Get a specific demo scenario")
def get_demo_scenario(name: str, db: DbSession) -> DemoScenarioResponse:
    result = DemoScenarioService(db).get_scenario(name)
    if result is None:
        raise HTTPException(status_code=404, detail="Demo scenario not found.")
    return result


@router.get("/overview", response_model=DemoOverviewResponse, summary="Get a review-friendly seeded demo overview")
def get_demo_overview(db: DbSession) -> DemoOverviewResponse:
    return DemoScenarioService(db).overview()
