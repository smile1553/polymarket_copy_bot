from __future__ import annotations

from app.core.enums import SignerProfileMode
from app.models.execution import SignerProfile


class MockSignerBoundary:
    """Validates signer profile configuration without touching secrets or signing material."""

    def validate_profile(self, signer_profile: SignerProfile | None) -> tuple[bool, str]:
        if signer_profile is None:
            return False, "No active signer profile is configured."
        if signer_profile.mode == SignerProfileMode.DISABLED:
            return False, "Active signer profile is disabled."
        if signer_profile.mode != SignerProfileMode.MOCK:
            return False, "Signer profile mode is not allowed for execution boundary validation."
        return True, "Signer profile validation passed."
