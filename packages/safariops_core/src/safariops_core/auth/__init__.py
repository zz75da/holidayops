"""Authentication primitives shared by the back-office (issuer) and the API (verifier)."""

from safariops_core.auth.principal import Principal, PrincipalKind

__all__ = ["Principal", "PrincipalKind"]
