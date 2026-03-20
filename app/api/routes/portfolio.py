from datetime import datetime

from fastapi import APIRouter, Query

from app.api.deps import DbSession
from app.schemas.analytics import (
    DrawdownResponse,
    PerformanceAttributionResponse,
    PortfolioSnapshotResponse,
    PortfolioSummaryResponse,
    StrategyDiagnosticResponse,
)
from app.services.portfolio_analytics_service import PortfolioAnalyticsService

portfolio_router = APIRouter(prefix="/api/portfolio", tags=["portfolio"])
diagnostics_router = APIRouter(prefix="/api/diagnostics", tags=["diagnostics"])


@portfolio_router.get("/summary", response_model=PortfolioSummaryResponse)
def get_portfolio_summary(db: DbSession) -> PortfolioSummaryResponse:
    return PortfolioAnalyticsService(db).compute_portfolio_summary()


@portfolio_router.get("/snapshots", response_model=list[PortfolioSnapshotResponse])
def list_portfolio_snapshots(
    db: DbSession,
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
) -> list[PortfolioSnapshotResponse]:
    return PortfolioAnalyticsService(db).list_snapshots(started_from=start_date, started_to=end_date)


@portfolio_router.get("/drawdown", response_model=DrawdownResponse)
def get_portfolio_drawdown(db: DbSession) -> DrawdownResponse:
    return PortfolioAnalyticsService(db).get_drawdown_summary()


@portfolio_router.get("/attribution", response_model=list[PerformanceAttributionResponse])
def list_portfolio_attribution(
    db: DbSession,
    attribution_type: str | None = None,
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
) -> list[PerformanceAttributionResponse]:
    return PortfolioAnalyticsService(db).list_attributions(
        attribution_type=attribution_type,
        started_from=start_date,
        started_to=end_date,
    )


@diagnostics_router.get("/traders", response_model=list[StrategyDiagnosticResponse])
def list_trader_diagnostics(
    db: DbSession,
    trader_id: int | None = None,
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
) -> list[StrategyDiagnosticResponse]:
    return PortfolioAnalyticsService(db).list_diagnostics(
        category="traders",
        trader_id=trader_id,
        started_from=start_date,
        started_to=end_date,
    )


@diagnostics_router.get("/markets", response_model=list[StrategyDiagnosticResponse])
def list_market_diagnostics(
    db: DbSession,
    market_id: int | None = None,
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
) -> list[StrategyDiagnosticResponse]:
    return PortfolioAnalyticsService(db).list_diagnostics(
        category="markets",
        market_id=market_id,
        started_from=start_date,
        started_to=end_date,
    )


@diagnostics_router.get("/categories", response_model=list[StrategyDiagnosticResponse])
def list_category_diagnostics(
    db: DbSession,
    category: str | None = None,
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
) -> list[StrategyDiagnosticResponse]:
    return PortfolioAnalyticsService(db).list_diagnostics(
        category_filter=category,
        metric_name_prefix="category_",
        started_from=start_date,
        started_to=end_date,
    )


@diagnostics_router.get("/signals", response_model=list[StrategyDiagnosticResponse])
def list_signal_diagnostics(
    db: DbSession,
    trader_id: int | None = None,
    market_id: int | None = None,
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
) -> list[StrategyDiagnosticResponse]:
    return PortfolioAnalyticsService(db).list_diagnostics(
        category="signals",
        trader_id=trader_id,
        market_id=market_id,
        started_from=start_date,
        started_to=end_date,
    )
