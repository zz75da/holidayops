"""Service-account API keys: `sok_<prefix>.<secret>`. Only an argon2id hash is stored."""

import secrets
from dataclasses import dataclass

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

KEY_SCHEME = "sok"
_hasher = PasswordHasher()


@dataclass(frozen=True, slots=True)
class NewApiKey:
    prefix: str
    plaintext: str  # shown once to the operator, never stored
    key_hash: str


def generate_api_key() -> NewApiKey:
    prefix = secrets.token_hex(6)
    secret = secrets.token_urlsafe(32)
    return NewApiKey(
        prefix=prefix,
        plaintext=f"{KEY_SCHEME}_{prefix}.{secret}",
        key_hash=_hasher.hash(secret),
    )


def split_api_key(raw: str) -> tuple[str, str] | None:
    """Return (prefix, secret) or None when the key is malformed."""
    scheme, _, rest = raw.partition("_")
    prefix, dot, secret = rest.partition(".")
    if scheme != KEY_SCHEME or not dot or not prefix or not secret:
        return None
    return prefix, secret


def verify_secret(secret: str, key_hash: str) -> bool:
    try:
        return _hasher.verify(key_hash, secret)
    except (VerificationError, InvalidHashError):
        return False
