"""FastAPI dependencies: who is calling, and may they perform this action?"""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from holidayops_api.audit import record_event
from holidayops_api.db import get_session
from holidayops_api.models import ServiceAccount
from holidayops_api.security.api_keys import split_api_key, verify_secret
from holidayops_core.auth.principal import Principal
from holidayops_core.auth.tokens import TokenError, verify_token
from holidayops_core.permissions.actions import Action
from holidayops_core.permissions.policy import can

SessionDep = Annotated[Session, Depends(get_session)]

_UNAUTHORIZED = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Not authenticated",
    headers={"WWW-Authenticate": "Bearer"},
)


def _principal_from_api_key(session: Session, raw_key: str) -> Principal:
    parts = split_api_key(raw_key)
    if parts is None:
        raise _UNAUTHORIZED
    prefix, secret = parts
    account = session.scalar(select(ServiceAccount).where(ServiceAccount.key_prefix == prefix))
    if account is None or not account.active or not verify_secret(secret, account.key_hash):
        raise _UNAUTHORIZED
    account.last_used_at = datetime.now(UTC)
    scopes = {Action(s) for s in account.scopes if s in Action._value2member_map_}
    return Principal.service(subject=f"service:{account.name}", scopes=scopes)


def get_principal(
    request: Request,
    session: SessionDep,
    authorization: Annotated[str | None, Header()] = None,
    x_api_key: Annotated[str | None, Header()] = None,
) -> Principal:
    if x_api_key:
        return _principal_from_api_key(session, x_api_key)
    if authorization:
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token:
            raise _UNAUTHORIZED
        settings = request.app.state.settings
        try:
            return verify_token(
                token,
                public_key_pem=request.app.state.jwt_public_key,
                config=settings.token_config,
            )
        except TokenError:
            raise _UNAUTHORIZED from None
    raise _UNAUTHORIZED


PrincipalDep = Annotated[Principal, Depends(get_principal)]


def require(action: Action) -> Callable[[Principal, Session], Principal]:
    """Dependency factory: the principal must hold some grant for `action`.

    Camp/department checks on individual objects are done in the handlers with
    `is_allowed`, because they need the object.
    """

    def dependency(principal: PrincipalDep, session: SessionDep) -> Principal:
        if not can(principal, action):
            record_event(
                session,
                principal,
                action=action.value,
                entity_type="endpoint",
                outcome="denied",
            )
            session.commit()  # keep the denial in the audit log despite the 403
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail=f"Missing permission {action}")
        return principal

    return dependency


def deny(
    session: Session,
    principal: Principal,
    *,
    action: Action | str,
    entity_type: str,
    entity_id: str | None = None,
    camp_code: str | None = None,
) -> HTTPException:
    """Log an object-level denial (committed now, despite the error) and return the 403."""
    record_event(
        session,
        principal,
        action=str(action),
        entity_type=entity_type,
        entity_id=entity_id,
        camp_code=camp_code,
        outcome="denied",
    )
    session.commit()
    return HTTPException(
        status.HTTP_403_FORBIDDEN, detail="Not allowed for this camp or department"
    )
