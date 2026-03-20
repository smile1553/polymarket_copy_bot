from __future__ import annotations

from collections.abc import Callable

from app.core.config import get_settings
from app.integrations.polymarket.data_client import PolymarketBaseClient
from app.integrations.polymarket.models import OrderBookPayload, PriceHistoryPointPayload


class CLOBClient(PolymarketBaseClient):
    """Read-only CLOB client for orderbook summaries and price history."""

    def __init__(self, requester: Callable[[str], object] | None = None):
        super().__init__(get_settings().polymarket_clob_base_url, requester=requester)

    def get_orderbook(self, token_id: str) -> OrderBookPayload:
        payload = self._get_json("/book", {"token_id": token_id})
        if not isinstance(payload, dict):
            return OrderBookPayload(asset_id=token_id)
        return OrderBookPayload.model_validate(payload)

    def get_price_history(self, token_id: str, interval: str = "1h", fidelity: int = 50) -> list[PriceHistoryPointPayload]:
        payload = self._get_json("/prices-history", {"market": token_id, "interval": interval, "fidelity": fidelity})
        if not isinstance(payload, list):
            return []
        return [PriceHistoryPointPayload.model_validate(item) for item in payload]
