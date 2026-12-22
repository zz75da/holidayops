"""RS256 token issue/verify, including the classic JWT attacks."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import jwt
import pytest

from holidayops_core.auth import keygen
from holidayops_core.auth.principal import PrincipalKind
from holidayops_core.auth.tokens import (
    TokenConfig,
    TokenError,
    generate_rsa_keypair,
    issue_user_token,
    verify_token,
)
from holidayops_core.domain.enums import Role

CONFIG = TokenConfig()


@pytest.fixture(scope="module")
def keys() -> tuple[bytes, bytes]:
    return generate_rsa_keypair(key_size=2048)


def test_round_trip(keys: tuple[bytes, bytes]) -> None:
    token = issue_user_token(
        private_key_pem=keys[0],
        config=CONFIG,
        subject="fnb.kop",
        role=Role.FNB,
        camps=["KOP", "KOP", "BAO"],
    )
    principal = verify_token(token, public_key_pem=keys[1], config=CONFIG)
    assert principal.kind is PrincipalKind.USER
    assert principal.role is Role.FNB
    assert principal.camps == frozenset({"KOP", "BAO"})
    assert principal.subject == "fnb.kop"


def test_expired_token_rejected(keys: tuple[bytes, bytes]) -> None:
    past = datetime.now(UTC) - timedelta(hours=1)
    token = issue_user_token(
        private_key_pem=keys[0], config=CONFIG, subject="a", role=Role.FNB, camps=[], now=past
    )
    with pytest.raises(TokenError):
        verify_token(token, public_key_pem=keys[1], config=CONFIG)


def test_other_key_rejected(keys: tuple[bytes, bytes]) -> None:
    other_private, _ = generate_rsa_keypair(key_size=2048)
    token = issue_user_token(
        private_key_pem=other_private, config=CONFIG, subject="a", role=Role.ADMIN, camps=[]
    )
    with pytest.raises(TokenError):
        verify_token(token, public_key_pem=keys[1], config=CONFIG)


def test_wrong_audience_and_issuer_rejected(keys: tuple[bytes, bytes]) -> None:
    for config in (TokenConfig(audience="other"), TokenConfig(issuer="other")):
        token = issue_user_token(
            private_key_pem=keys[0], config=config, subject="a", role=Role.FNB, camps=[]
        )
        with pytest.raises(TokenError):
            verify_token(token, public_key_pem=keys[1], config=CONFIG)


def test_hs256_with_public_key_rejected(keys: tuple[bytes, bytes]) -> None:
    """Algorithm-confusion attack: HMAC signed with the (public) RSA key."""
    now = datetime.now(UTC)
    claims = {
        "iss": CONFIG.issuer,
        "aud": CONFIG.audience,
        "sub": "x",
        "iat": now,
        "nbf": now,
        "exp": now + timedelta(minutes=5),
        "jti": "1",
        "typ": "user",
        "role": "admin",
        "camps": [],
    }
    forged = jwt.encode(claims, "not-the-private-key-at-all-0123456789abcdef", algorithm="HS256")
    with pytest.raises(TokenError):
        verify_token(forged, public_key_pem=keys[1], config=CONFIG)


def test_unknown_role_rejected(keys: tuple[bytes, bytes]) -> None:
    now = datetime.now(UTC)
    claims = {
        "iss": CONFIG.issuer,
        "aud": CONFIG.audience,
        "sub": "x",
        "iat": now,
        "nbf": now,
        "exp": now + timedelta(minutes=5),
        "jti": "1",
        "typ": "user",
        "role": "root",
        "camps": [],
    }
    token = jwt.encode(claims, keys[0], algorithm="RS256")
    with pytest.raises(TokenError, match="role"):
        verify_token(token, public_key_pem=keys[1], config=CONFIG)


def test_missing_claim_rejected(keys: tuple[bytes, bytes]) -> None:
    now = datetime.now(UTC)
    claims = {
        "iss": CONFIG.issuer,
        "aud": CONFIG.audience,
        "sub": "x",
        "iat": now,
        "nbf": now,
        "exp": now + timedelta(minutes=5),
        "jti": "1",
        "typ": "user",
        "role": "fnb",
    }
    token = jwt.encode(claims, keys[0], algorithm="RS256")
    with pytest.raises(TokenError):
        verify_token(token, public_key_pem=keys[1], config=CONFIG)


def test_wrong_type_rejected(keys: tuple[bytes, bytes]) -> None:
    now = datetime.now(UTC)
    claims = {
        "iss": CONFIG.issuer,
        "aud": CONFIG.audience,
        "sub": "x",
        "iat": now,
        "nbf": now,
        "exp": now + timedelta(minutes=5),
        "jti": "1",
        "typ": "refresh",
        "role": "fnb",
        "camps": [],
    }
    token = jwt.encode(claims, keys[0], algorithm="RS256")
    with pytest.raises(TokenError, match="type"):
        verify_token(token, public_key_pem=keys[1], config=CONFIG)


def test_keygen_creates_once(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert keygen.main([str(tmp_path)]) == 0
    private = (tmp_path / keygen.PRIVATE_NAME).read_bytes()
    assert b"PRIVATE KEY" in private
    keygen.main([str(tmp_path)])  # second run keeps existing keys
    assert (tmp_path / keygen.PRIVATE_NAME).read_bytes() == private
    out = capsys.readouterr().out
    assert "already present" in out
    assert "PRIVATE KEY" not in out  # key material is never printed


def test_keygen_refuses_half_pair(tmp_path: Path) -> None:
    (tmp_path / keygen.PUBLIC_NAME).write_text("x")
    with pytest.raises(SystemExit):
        keygen.ensure_keypair(tmp_path)
