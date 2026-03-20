from fastapi import APIRouter, Query

from app.api.deps import DbSession
from app.schemas.self_monitor import RecentActivityResponse, SelfOverviewResponse
from app.services.self_monitor_service import SelfMonitorService

router = APIRouter(prefix="/api/self", tags=["self-monitor"])


@router.get("/overview", response_model=SelfOverviewResponse)
def get_self_overview(db: DbSession) -> SelfOverviewResponse:
    return SelfMonitorService(db).get_overview()


@router.get("/recent", response_model=RecentActivityResponse)
def get_recent_activity(db: DbSession, limit: int = Query(default=10, ge=1, le=50)) -> RecentActivityResponse:
    return SelfMonitorService(db).get_recent_activity(limit=limit)
