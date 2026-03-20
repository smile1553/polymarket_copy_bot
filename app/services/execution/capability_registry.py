from __future__ import annotations

import json

from app.core.enums import ConnectorProfileMode, VenueName
from app.models.readiness import ConnectorProfile


class CapabilityRegistry:
    """Deterministic capability registry for inspection and planning only."""

    DEFAULTS: dict[tuple[str, str], dict[str, bool]] = {
        (
            VenueName.POLYMARKET_STUB,
            ConnectorProfileMode.STUB,
        ): {
            "place_order": True,
            "cancel_order": True,
            "get_order_status": True,
            "close_position": True,
            "health_check": True,
            "supports_partial_fill": False,
            "supports_market_close": True,
            "requires_signer": False,
            "requires_api_auth": False,
        },
    }

    def capabilities_for_profile(self, profile: ConnectorProfile | None) -> dict[str, bool]:
        if profile is None:
            return {}
        capabilities = self.DEFAULTS.get((profile.venue_name, profile.mode), {}).copy()
        if profile.capabilities_json:
            try:
                parsed = json.loads(profile.capabilities_json)
            except json.JSONDecodeError:
                parsed = {}
            for key, value in parsed.items():
                capabilities[str(key)] = bool(value)
        return capabilities
