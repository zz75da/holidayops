"""Liveness/readiness, identity and reference data."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError

from safariops_api.models import Camp
from safariops_api.schemas import CampOut, MeOut
from safariops_api.security.deps import PrincipalDep, SessionDep, get_principal

router = APIRouter()


@router.get("/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/ready", tags=["system"])
def ready(request: Request) -> dict[str, str]:
    try:
        with request.app.state.engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "database unavailable") from exc
    return {"status": "ready"}


@router.get("/me", response_model=MeOut, tags=["system"])
def me(principal: PrincipalDep) -> MeOut:
    return MeOut(
        subject=principal.subject,
        kind=principal.kind.value,
        role=principal.role,
        camps=sorted(principal.camps),
        scopes=sorted(s.value for s in principal.scopes),
    )


@router.get(
    "/camps",
    response_model=list[CampOut],
    tags=["reference"],
    dependencies=[Depends(get_principal)],
)
def list_camps(session: SessionDep) -> list[Camp]:
    return list(session.scalars(select(Camp).order_by(Camp.code)))
