"""Issue short-lived RS256 tokens for the logged-in user (the API verifies them)."""

from functools import cache
from pathlib import Path

from django.conf import settings
from django.core.exceptions import PermissionDenied

from holidayops_bo.accounts.models import User
from holidayops_core.auth.tokens import TokenConfig, issue_user_token
from holidayops_core.domain.enums import Role


@cache
def _private_key(path: Path) -> bytes:
    return path.read_bytes()


def token_config() -> TokenConfig:
    return TokenConfig(
        issuer=settings.JWT_ISSUER,
        audience=settings.JWT_AUDIENCE,
        ttl_seconds=settings.JWT_TTL_SECONDS,
    )


def issue_for(user: User) -> str:
    if not user.is_active:
        raise PermissionDenied("Deactivated accounts cannot obtain tokens.")
    return issue_user_token(
        private_key_pem=_private_key(Path(settings.JWT_PRIVATE_KEY_PATH)),
        config=token_config(),
        subject=user.username,
        role=Role(user.role),
        camps=user.camps,
    )
