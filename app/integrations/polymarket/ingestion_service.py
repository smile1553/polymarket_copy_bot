from __future__ import annotations

import json
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.integrations.polymarket.clob_client import CLOBClient
from app.integrations.polymarket.data_client import DataClient
from app.integrations.polymarket.gamma_client import GammaClient
from app.integrations.polymarket.models import GammaMarketPayload, WalletActivityPayload
from app.models.market import Market, MarketOutcome
from app.models.shadow import ExternalSyncState
from app.models.trader import Trader, TraderTrade


class PolymarketIngestionService:
    """Read-only real-data ingestion for markets and tracked wallet activity."""

    def __init__(
        self,
        db: Session,
        gamma_client: GammaClient | None = None,
        data_client: DataClient | None = None,
        clob_client: CLOBClient | None = None,
    ):
        self.db = db
        self.gamma = gamma_client or GammaClient()
        self.data = data_client or DataClient()
        self.clob = clob_client or CLOBClient()

    def sync_all(self) -> dict[str, int]:
        market_count = self.sync_markets()
        wallets = self.tracked_wallets()
        trade_count = 0
        position_count = 0
        for trader in wallets:
            counts = self.sync_wallet(trader)
            trade_count += counts["trades"]
            position_count += counts["positions"]
        return {"markets": market_count, "trades": trade_count, "positions": position_count, "wallets": len(wallets)}

    def sync_markets(self, limit: int = 25) -> int:
        created_or_updated = 0
        for remote_market in self.gamma.list_active_markets(limit=limit):
            market = self._upsert_market(remote_market)
            self._sync_market_prices(market)
            created_or_updated += 1
        self._mark_sync("polymarket", "markets", "active", {"limit": limit})
        self.db.commit()
        return created_or_updated

    def sync_wallet(self, trader: Trader) -> dict[str, int]:
        trade_count = 0
        for activity in self.data.list_wallet_activity(trader.wallet_address):
            if self._upsert_trade(trader, activity):
                trade_count += 1
        position_count = len(self.data.list_wallet_positions(trader.wallet_address))
        self._mark_sync(
            "polymarket",
            "wallet",
            trader.wallet_address.lower(),
            {"trade_count": trade_count, "position_count": position_count},
        )
        self.db.commit()
        return {"trades": trade_count, "positions": position_count}

    def tracked_wallets(self) -> list[Trader]:
        return list(
            self.db.scalars(select(Trader).where(Trader.tracking_enabled.is_(True)).order_by(Trader.created_at.asc())).all()
        )

    def sync_status(self) -> list[ExternalSyncState]:
        return list(self.db.scalars(select(ExternalSyncState).order_by(ExternalSyncState.updated_at.desc())).all())

    def _upsert_market(self, remote_market: GammaMarketPayload) -> Market:
        market_key = remote_market.condition_id or (str(remote_market.id) if remote_market.id is not None else remote_market.slug)
        market = self.db.scalar(select(Market).where(Market.polymarket_market_id == market_key))
        if market is None:
            market = Market(
                polymarket_market_id=market_key,
                slug=remote_market.slug,
                question=remote_market.question,
                category=remote_market.category,
                status="active" if remote_market.active is not False else "inactive",
            )
        else:
            market.slug = remote_market.slug
            market.question = remote_market.question
            market.category = remote_market.category
            market.status = "active" if remote_market.active is not False else "inactive"
        self.db.add(market)
        self.db.flush()
        existing_outcomes = {item.outcome_name: item for item in market.outcomes}
        for token in remote_market.tokens:
            outcome_name = token.outcome or "Unknown"
            outcome = existing_outcomes.get(outcome_name)
            if outcome is None:
                outcome = MarketOutcome(market_id=market.id, outcome_name=outcome_name)
            outcome.price = token.price
            outcome.probability = token.probability
            outcome.notes = json.dumps({"token_id": token.token_id})
            self.db.add(outcome)
        return market

    def _sync_market_prices(self, market: Market) -> None:
        for outcome in market.outcomes:
            token_id = self._token_id_from_notes(outcome.notes)
            if not token_id:
                continue
            orderbook = self.clob.get_orderbook(token_id)
            best_bid = orderbook.bids[0].price if orderbook.bids else None
            best_ask = orderbook.asks[0].price if orderbook.asks else None
            if best_bid is not None and best_ask is not None:
                outcome.price = round((best_bid + best_ask) / 2.0, 6)
                self.db.add(outcome)

    def _upsert_trade(self, trader: Trader, activity: WalletActivityPayload) -> bool:
        external_trade_id = activity.trade_id or activity.transaction_hash
        if not external_trade_id:
            return False
        existing = self.db.scalar(select(TraderTrade).where(TraderTrade.external_trade_id == external_trade_id))
        if existing is not None:
            return False
        market = self._find_market(activity)
        if market is None:
            return False
        executed_at = self._parse_timestamp(activity.timestamp)
        price = float(activity.price or 0.0)
        quantity = float(activity.size or 0.0)
        trade = TraderTrade(
            trader_id=trader.id,
            market_id=market.id,
            side=activity.side.lower(),
            outcome_name=activity.outcome or "Unknown",
            quantity=quantity,
            price=price,
            notional_value=round(price * quantity, 6),
            fee_amount=float(activity.fee or 0.0),
            realized_pnl=None,
            external_trade_id=external_trade_id,
            executed_at=executed_at,
            raw_payload=activity.model_dump_json(),
        )
        trader.last_trade_at = executed_at
        trader.total_volume = round((trader.total_volume or 0.0) + trade.notional_value, 6)
        self.db.add(trader)
        self.db.add(trade)
        self.db.flush()
        return True

    def _find_market(self, activity: WalletActivityPayload) -> Market | None:
        if activity.condition_id:
            market = self.db.scalar(select(Market).where(Market.polymarket_market_id == activity.condition_id))
            if market is not None:
                return market
        if activity.market_slug:
            return self.db.scalar(select(Market).where(Market.slug == activity.market_slug))
        return None

    def _mark_sync(self, source_name: str, entity_type: str, entity_key: str, cursor_payload: dict[str, object]) -> None:
        sync_state = self.db.scalar(
            select(ExternalSyncState).where(
                ExternalSyncState.source_name == source_name,
                ExternalSyncState.entity_type == entity_type,
                ExternalSyncState.entity_key == entity_key,
            )
        )
        if sync_state is None:
            sync_state = ExternalSyncState(source_name=source_name, entity_type=entity_type, entity_key=entity_key)
        sync_state.last_synced_at = datetime.now(UTC)
        sync_state.cursor_json = json.dumps(cursor_payload)
        self.db.add(sync_state)

    def _parse_timestamp(self, value: str | None) -> datetime:
        if not value:
            return datetime.now(UTC)
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        return parsed

    def _token_id_from_notes(self, notes: str | None) -> str | None:
        if not notes:
            return None
        try:
            payload = json.loads(notes)
        except json.JSONDecodeError:
            return None
        token_id = payload.get("token_id")
        return str(token_id) if token_id else None
