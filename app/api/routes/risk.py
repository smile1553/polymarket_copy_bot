from fastapi import APIRouter

from app.api.deps import DbSession
from app.schemas.risk import RiskStatusResponse
from app.services.risk_service import RiskService

router = APIRouter(prefix="/api/risk", tags=["risk"])


@router.get("/status", response_model=RiskStatusResponse)
def get_risk_status(db: DbSession) -> RiskStatusResponse:
    return RiskService(db).get_status()
