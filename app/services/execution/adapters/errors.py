from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class VenueAdapterError(Exception):
    """Base error for deterministic, structured adapter failures."""

    message: str
    details: dict[str, object] = field(default_factory=dict)

    @property
    def error_type(self) -> str:
        return self.__class__.__name__

    def to_dict(self) -> dict[str, object]:
        return {
            "error_type": self.error_type,
            "message": self.message,
            "details": self.details,
        }


class ValidationError(VenueAdapterError):
    pass


class RiskRejectedError(VenueAdapterError):
    pass


class UnsupportedActionError(VenueAdapterError):
    pass


class ConnectorRejectedError(VenueAdapterError):
    pass


class ConnectorUnavailableError(VenueAdapterError):
    pass


class StubStateTransitionError(VenueAdapterError):
    pass


class PricingUnavailableError(VenueAdapterError):
    pass
