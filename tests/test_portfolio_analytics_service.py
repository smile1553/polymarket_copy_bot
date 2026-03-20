from app.core.enums import AttributionType
from app.services.portfolio_analytics_service import PortfolioAnalyticsService


def test_portfolio_analytics_service_computes_summary_and_drawdown(db_session, analytics_dataset):
    service = PortfolioAnalyticsService(db_session)

    summary = service.compute_portfolio_summary()
    drawdown = service.get_drawdown_summary()

    assert summary.total_exposure > 0
    assert summary.open_position_count == 1
    assert summary.avg_return_pct != 0 or summary.total_unrealized_pnl != 0
    assert drawdown.max_drawdown >= 0
    assert drawdown.latest_equity != 0


def test_portfolio_analytics_service_builds_attributions(db_session, analytics_dataset):
    service = PortfolioAnalyticsService(db_session)
    attributions = service.list_attributions()

    assert len(attributions) >= 4
    assert {item.attribution_type for item in attributions}.issuperset(
        {AttributionType.TRADER, AttributionType.MARKET, AttributionType.CATEGORY, AttributionType.SIGNAL_RULE}
    )


def test_portfolio_analytics_service_handles_empty_history(db_session):
    service = PortfolioAnalyticsService(db_session)

    summary = service.compute_portfolio_summary()
    drawdown = service.get_drawdown_summary()
    snapshots = service.list_snapshots()

    assert summary.total_realized_pnl == 0.0
    assert summary.total_unrealized_pnl == 0.0
    assert summary.open_position_count == 0
    assert drawdown.max_drawdown == 0.0
    assert snapshots == []
