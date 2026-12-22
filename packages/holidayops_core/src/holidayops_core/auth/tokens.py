"""RS256 JWT issued by the back-office (private key) and verified by the API (public key).

Claims: iss, aud, sub, iat, nbf, exp, jti, typ="user", role, camps.
Tokens are short-lived (10 minutes by default): deactivating an account in Django stops
new tokens, and an existing one expires quickly. See docs/adr/005-jwt-rs256.md.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from pydantic import ValidationError

from holidayops_core.auth.principal import Principal
from holidayops_core.domain.enums import Role

ALGORITHM = "RS256"
_REQUIRED_CLAIMS = ["iss", "aud", "sub", "iat", "nbf", "exp", "jti", "typ", "role", "camps"]


class TokenError(Exception):
    """The token is missing, malformed, expired or not signed by the back-office."""


@dataclass(frozen=True, slots=True)
class TokenConfig:
    issuer: str = "holidayops-backoffice"
    audience: str = "holidayops-api"
    ttl_seconds: int = 600
    leeway_seconds: int = 10


def issue_user_token(
    *,
    private_key_pem: bytes | str,
    config: TokenConfig,
    subject: str,
    role: Role,
    camps: set[str] | frozenset[str] | list[str],
    now: datetime | None = None,
) -> str:
    issued_at = now or datetime.now(UTC)
    payload = {
        "iss": config.issuer,
        "aud": config.audience,
        "sub": subject,
        "iat": issued_at,
        "nbf": issued_at,
        "exp": issued_at + timedelta(seconds=config.ttl_seconds),
        "jti": uuid.uuid4().hex,
        "typ": "user",
        "role": role.value,
        "camps": sorted(set(camps)),
    }
    return jwt.encode(payload, private_key_pem, algorithm=ALGORITHM)


def verify_token(token: str, *, public_key_pem: bytes | str, config: TokenConfig) -> Principal:
    try:
        claims = jwt.decode(
            token,
            public_key_pem,
            algorithms=[ALGORITHM],  # never accept "none" or HS256 with the public key
            audience=config.audience,
            issuer=config.issuer,
            leeway=config.leeway_seconds,
            options={"require": _REQUIRED_CLAIMS},
        )
    except jwt.PyJWTError as exc:
        raise TokenError(str(exc)) from exc
    if claims["typ"] != "user":
        raise TokenError("unexpected token type")
    try:
        return Principal.user(
            subject=str(claims["sub"]),
            role=Role(claims["role"]),
            camps=frozenset(str(c) for c in claims["camps"]),
        )
    except (ValueError, ValidationError, TypeError) as exc:
        raise TokenError("invalid role or camps claim") from exc


def generate_rsa_keypair(key_size: int = 3072) -> tuple[bytes, bytes]:
    """Return (private_pem, public_pem). Used by `tasks keys` and by tests."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=key_size)
    private_pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_pem = key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return private_pem, public_pem
