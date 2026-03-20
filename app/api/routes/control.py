from fastapi import APIRouter

from app.api.deps import DbSession
from app.schemas.control import ControlActionResponse
from app.services.control_service import ControlService

router = APIRouter(prefix="/api/control", tags=["control"])


@router.post("/pause", response_model=ControlActionResponse)
def pause_system(db: DbSession) -> ControlActionResponse:
    config = ControlService(db).pause()
    return ControlActionResponse(
        status=config.config_value,
        message="System paused. Analytics remains readable; execution stays disabled.",
        updated_at=config.updated_at,
    )


@router.post("/resume", response_model=ControlActionResponse)
def resume_system(db: DbSession) -> ControlActionResponse:
    config = ControlService(db).resume()
    return ControlActionResponse(
        status=config.config_value,
        message="System resumed for monitoring workflows.",
        updated_at=config.updated_at,
    )


@router.post("/emergency-stop", response_model=ControlActionResponse)
def emergency_stop(db: DbSession) -> ControlActionResponse:
    config = ControlService(db).emergency_stop()
    return ControlActionResponse(
        status=config.config_value,
        message="Emergency stop engaged. Future execution integration must respect this flag.",
        updated_at=config.updated_at,
    )
