from datetime import UTC, datetime

from app.integrations.polymarket.clob_client import CLOBClient
from app.integrations.polymarket.data_client import DataClient
from app.integrations.polymarket.gamma_client import GammaClient
from app.integrations.polymarket.ingestion_service import PolymarketIngestionService
from app.models.market import Market, MarketOutcome
from app.models.trader import Trader, TraderTrade


def test_polymarket_clients_parse_public_payloads():
    gamma = GammaClient(
        requester=lambda url: [
            {
                "conditionId": "cond-1",
                "slug": "test-market",
                "question": "Test question?",
                "category": "test",
                "active": True,
                "tokens": [{"token_id": "tok-1", "outcome": "Yes", "price": 0.55, "probability": 0.55}],
            }
        ]
    )
    data = DataClient(
        requester=lambda url: (
            [{"tradeId": "t-1", "conditionId": "cond-1", "marketSlug": "test-market", "outcome": "Yes", "side": "BUY", "size": 10, "price": 0.52, "fee": 0.1, "timestamp": "2026-03-20T00:00:00Z"}]
            if "/activity" in url
            else [{"conditionId": "cond-1", "tokenId": "tok-1", "marketSlug": "test-market", "outcome": "Yes", "size": 10, "avgPrice": 0.5, "currentPrice": 0.55}]
        )
    )
    clob = CLOBClient(
        requester=lambda url: {"asset_id": "tok-1", "bids": [{"price": 0.54, "size": 100}], "asks": [{"price": 0.56, "size": 120}]}
    )

    market = gamma.list_active_markets(limit=1)[0]
    activity = data.list_wallet_activity("0xabc", limit=1)[0]
    position = data.list_wallet_positions("0xabc")[0]
    orderbook = clob.get_orderbook("tok-1")

    assert market.condition_id == "cond-1"
    assert activity.trade_id == "t-1"
    assert activity.side == "BUY"
    assert position.token_id == "tok-1"
    assert orderbook.bids[0].price == 0.54


def test_polymarket_ingestion_avoids_duplicate_trades(db_session):
    now = datetime.now(UTC)
    trader = Trader(
        wallet_address="0xdup",
        display_name="Dup Trader",
        tracking_enabled=True,
        last_trade_at=now,
    )
    market = Market(
        polymarket_market_id="cond-dup",
        slug="dup-market",
        question="Dup market?",
        category="test",
        status="active",
        end_time=now,
    )
    db_session.add_all([trader, market])
    db_session.flush()
    db_session.add(MarketOutcome(market_id=market.id, outcome_name="Yes", price=0.51, probability=0.51, notes='{"token_id":"tok-dup"}'))
    db_session.commit()

    data = DataClient(
        requester=lambda url: (
            [{"tradeId": "dup-trade-1", "conditionId": "cond-dup", "marketSlug": "dup-market", "outcome": "Yes", "side": "BUY", "size": 12, "price": 0.5, "fee": 0.0, "timestamp": "2026-03-20T00:00:00Z"}]
            if "/activity" in url
            else [{"conditionId": "cond-dup", "tokenId": "tok-dup", "marketSlug": "dup-market", "outcome": "Yes", "size": 12, "avgPrice": 0.5, "currentPrice": 0.51}]
        )
    )
    service = PolymarketIngestionService(db_session, gamma_client=GammaClient(requester=lambda url: []), data_client=data, clob_client=CLOBClient(requester=lambda url: {}))

    first = service.sync_wallet(trader)
    second = service.sync_wallet(trader)

    assert first["trades"] == 1
    assert second["trades"] == 0
    assert db_session.query(TraderTrade).count() == 1
