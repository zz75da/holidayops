"""Authentication primitives shared by the back-office (issuer) and the API (verifier)."""

from holidayops_core.auth.principal import Principal, PrincipalKind

__all__ = ["Principal", "PrincipalKind"]
