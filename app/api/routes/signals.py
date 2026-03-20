from fastapi import APIRouter, HTTPException

from app.api.deps import DbSession
from app.schemas.paper import SignalApprovalRequest, SignalApprovalResponse
from app.schemas.signal import SignalDetailResponse, SignalResponse
from app.services.signal_service import SignalService

router = APIRouter(prefix="/api/signals", tags=["signals"])


@router.get("", response_model=list[SignalResponse])
def list_signals(db: DbSession) -> list[SignalResponse]:
    return SignalService(db).list_signal_responses()


@router.get("/{signal_id}", response_model=SignalDetailResponse)
def get_signal(signal_id: int, db: DbSession) -> SignalDetailResponse:
    signal = SignalService(db).get_signal_detail(signal_id)
    if signal is None:
        raise HTTPException(status_code=404, detail="Signal not found.")
    return signal


@router.post("/{signal_id}/approve", response_model=SignalApprovalResponse)
def approve_signal(signal_id: int, payload: SignalApprovalRequest, db: DbSession) -> SignalApprovalResponse:
    result = SignalService(db).approve_signal(signal_id, payload)
    if result is None:
        raise HTTPException(status_code=404, detail="Signal not found.")
    if not result.approval_recorded and result.workflow_status in {"rejected", "paper_executed"}:
        raise HTTPException(status_code=409, detail=result.message)
    return result


@router.post("/{signal_id}/reject", response_model=SignalApprovalResponse)
def reject_signal(signal_id: int, payload: SignalApprovalRequest, db: DbSession) -> SignalApprovalResponse:
    result = SignalService(db).reject_signal(signal_id, payload)
    if result is None:
        raise HTTPException(status_code=404, detail="Signal not found.")
    return result
