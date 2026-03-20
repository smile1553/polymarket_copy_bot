from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.api.deps import DbSession
from app.models.trader import Trader
from app.schemas.trader import TraderCreateRequest, TraderDetailResponse, TraderRankingResponse, TraderResponse
from app.services.portfolio_analytics_service import PortfolioAnalyticsService
from app.services.scoring_service import TraderScoringService
from app.services.signal_service import SignalService

router = APIRouter(prefix="/api/traders", tags=["traders"])


@router.get("", response_model=list[TraderResponse])
def list_traders(db: DbSession) -> list[TraderResponse]:
    traders = db.scalars(select(Trader).order_by(Trader.created_at.desc())).all()
    return [TraderResponse.model_validate(item) for item in traders]


@router.post("", response_model=TraderResponse, status_code=status.HTTP_201_CREATED)
def create_trader(payload: TraderCreateRequest, db: DbSession) -> TraderResponse:
    existing = db.scalar(select(Trader).where(Trader.wallet_address == payload.wallet_address))
    if existing:
        raise HTTPException(status_code=409, detail="Trader with this wallet address already exists.")

    trader = Trader(
        wallet_address=payload.wallet_address,
        display_name=payload.display_name,
        notes=payload.notes,
        tracking_enabled=payload.tracking_enabled,
    )
    db.add(trader)
    db.commit()
    db.refresh(trader)

    trader = TraderScoringService(db).refresh_score(trader)
    SignalService(db).generate_for_trader(trader)
    return TraderResponse.model_validate(trader)


@router.get("/rankings", response_model=list[TraderRankingResponse])
def get_rankings(db: DbSession) -> list[TraderRankingResponse]:
    traders = db.scalars(select(Trader).order_by(Trader.score.desc(), Trader.total_volume.desc())).all()
    return [
        TraderRankingResponse(
            id=item.id,
            display_name=item.display_name,
            wallet_address=item.wallet_address,
            score=item.score,
            total_volume=item.total_volume,
            win_rate=item.win_rate,
        )
        for item in traders
    ]


@router.get("/{trader_id}", response_model=TraderDetailResponse)
def get_trader(trader_id: int, db: DbSession) -> TraderDetailResponse:
    trader = db.get(Trader, trader_id)
    if trader is None:
        raise HTTPException(status_code=404, detail="Trader not found.")
    base = TraderResponse.model_validate(trader)
    analytics = PortfolioAnalyticsService(db)
    return TraderDetailResponse(
        **base.model_dump(),
        paper_performance_summary=analytics.get_trader_performance_summary(trader.id),
        recent_diagnostics=analytics.recent_trader_diagnostics(trader.id),
    )
