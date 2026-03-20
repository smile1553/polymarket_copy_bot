from __future__ import annotations

from collections.abc import Callable

from app.core.config import get_settings
from app.integrations.polymarket.data_client import PolymarketBaseClient
from app.integrations.polymarket.models import GammaMarketPayload


class GammaClient(PolymarketBaseClient):
    """Read-only client for public Gamma market metadata."""

    def __init__(self, requester: Callable[[str], object] | None = None):
        super().__init__(get_settings().polymarket_gamma_base_url, requester=requester)

    def list_active_markets(self, limit: int = 25) -> list[GammaMarketPayload]:
        payload = self._get_json("/markets", {"active": "true", "closed": "false", "limit": limit})
        if not isinstance(payload, list):
            return []
        return [GammaMarketPayload.model_validate(item) for item in payload]
