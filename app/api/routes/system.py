from fastapi import APIRouter

from app.api.deps import DbSession
from app.schemas.system import SystemHealthResponse, SystemStatusResponse
from app.services.system_service import SystemService

router = APIRouter(prefix="/api/system", tags=["system"])


@router.get("/health", response_model=SystemHealthResponse)
def get_health(db: DbSession) -> SystemHealthResponse:
    return SystemService(db).get_health()


@router.get("/status", response_model=SystemStatusResponse)
def get_status(db: DbSession) -> SystemStatusResponse:
    return SystemService(db).get_status()
