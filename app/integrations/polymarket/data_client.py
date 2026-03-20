from __future__ import annotations

import json
from collections.abc import Callable
from urllib import parse, request

from app.core.config import get_settings
from app.integrations.polymarket.models import WalletActivityPayload, WalletPositionPayload


class PolymarketHTTPError(RuntimeError):
    pass


class PolymarketBaseClient:
    """Minimal read-only HTTP client for public Polymarket endpoints."""

    def __init__(
        self,
        base_url: str,
        requester: Callable[[str], object] | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.settings = get_settings()
        self.requester = requester or self._default_requester

    def _get_json(self, path: str, params: dict[str, object] | None = None) -> object:
        query = f"?{parse.urlencode(params or {}, doseq=True)}" if params else ""
        url = f"{self.base_url}{path}{query}"
        return self.requester(url)

    def _default_requester(self, url: str) -> object:
        req = request.Request(url, method="GET")
        try:
            with request.urlopen(req, timeout=self.settings.polymarket_http_timeout_seconds) as response:
                return json.loads(response.read().decode("utf-8"))
        except Exception as exc:
            raise PolymarketHTTPError(str(exc)) from exc


class DataClient(PolymarketBaseClient):
    """Read-only wallet and market data client."""

    def __init__(self, requester: Callable[[str], object] | None = None):
        super().__init__(get_settings().polymarket_data_base_url, requester=requester)

    def list_wallet_positions(self, wallet_address: str) -> list[WalletPositionPayload]:
        payload = self._get_json("/positions", {"user": wallet_address})
        if not isinstance(payload, list):
            return []
        return [WalletPositionPayload.model_validate(item) for item in payload]

    def list_wallet_activity(self, wallet_address: str, limit: int = 25) -> list[WalletActivityPayload]:
        payload = self._get_json("/activity", {"user": wallet_address, "limit": limit})
        if not isinstance(payload, list):
            return []
        return [WalletActivityPayload.model_validate(item) for item in payload]
