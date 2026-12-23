"""Customer requests extracted from emails. Every request goes through human validation."""

import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from holidayops_api.audit import record_event
from holidayops_api.models import Camp, InboundEmail, Request, RequestHealth
from holidayops_api.schemas import (
    ClearanceIn,
    CorrectionIn,
    RequestCreate,
    RequestDetail,
    RequestOut,
    ReviewIn,
    ValidateIn,
)
from holidayops_api.security.deps import SessionDep, deny, require
from holidayops_core.auth.principal import Principal
from holidayops_core.domain.enums import RequestCategory, RequestStatus
from holidayops_core.extraction.payload import blockers, missing_category, uncleared_blockers
from holidayops_core.extraction.schema import FIELD_NAMES
from holidayops_core.permissions.actions import Action, HealthView
from holidayops_core.permissions.policy import is_allowed, request_health_view, visible_camps

router = APIRouter(prefix="/requests", tags=["requests"])

# Keys of an extraction payload that hold health data; stored in ops.request_health.
# Both are health data: items set aside by the health filter may be real needs (ADR 021).
# Kept items and set-aside ones (they carry a "reason") go to request_health, never to the
# extraction JSON, which the back-office role can read.
HEALTH_KEYS = ("health", "discarded_health")
# A blocker marked clear_requires_reason (R015: text aimed at an AI) needs a written reason.
MIN_CLEAR_REASON = 10


def _camp_code(req: Request) -> str | None:
    return req.camp.code if req.camp else None


def _summary(req: Request) -> RequestOut:
    return RequestOut(
        id=req.id,
        camp_code=_camp_code(req),
        category=req.category,
        category_missing=missing_category(req.extraction or {}),
        status=req.status,
        min_confidence=req.min_confidence,
        model=req.model,
        subject=req.email.subject if req.email else None,
        from_address=req.email.from_address if req.email else None,
        reviewed_by=req.reviewed_by,
        reviewed_at=req.reviewed_at,
        created_at=req.created_at,
    )


def _detail(session: Session, principal: Principal, req: Request) -> RequestDetail:
    view = request_health_view(principal, camp=_camp_code(req))
    health_row = session.get(RequestHealth, req.id)
    items = health_row.items if health_row else []
    if view is not HealthView.NONE:
        record_event(
            session,
            principal,
            action="health.view",
            entity_type="request",
            entity_id=str(req.id),
            camp_code=_camp_code(req),
            outcome=view.value,
            payload={"items": len(items)} if view is HealthView.FULL else {},
        )
    summary = _summary(req)
    return RequestDetail(
        **summary.model_dump(),
        body_text=req.email.body_text if (req.email and view is HealthView.FULL) else None,
        extraction=req.extraction if view is HealthView.FULL else _without_health_detail(req),
        health_view=view,
        health=items if view is HealthView.FULL else None,
        dietary_check_required=bool(items) if view is not HealthView.NONE else None,
        review_note=req.review_note,
    )


HEALTH_FINDING_MESSAGE = "health finding: details are visible to roles with the full health view"


def _without_health_detail(req: Request) -> dict[str, Any]:
    """The extraction as a role without the full health view may read it: findings about a
    health item keep their code and level, but not their message (R017 says the need is
    severe: health detail)."""
    extraction = dict(req.extraction or {})
    findings = extraction.get("findings")
    if isinstance(findings, list):
        extraction["findings"] = [
            {**f, "message": HEALTH_FINDING_MESSAGE}
            if isinstance(f, dict) and str(f.get("field") or "").startswith("health")
            else f
            for f in findings
        ]
    return extraction


def _load(session: Session, request_id: uuid.UUID) -> Request:
    req = session.scalar(
        select(Request)
        .options(joinedload(Request.camp), joinedload(Request.email))
        .where(Request.id == request_id)
    )
    if req is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "request not found")
    return req


def _split_health(extraction: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    clean = {k: v for k, v in extraction.items() if k not in HEALTH_KEYS}
    health: list[dict[str, Any]] = []
    for key in HEALTH_KEYS:
        value = extraction.get(key)
        if isinstance(value, list):
            health.extend(v for v in value if isinstance(v, dict))
    return clean, health


def already_ingested(session: Session, message_id: str) -> bool:
    return (
        session.scalar(select(InboundEmail.id).where(InboundEmail.message_id == message_id))
        is not None
    )


def store_request(
    session: Session, body: RequestCreate, camp: Camp | None
) -> tuple[Request, list[dict[str, Any]]]:
    """Insert the email and its request (status needs_review), health items apart."""
    extraction, health = _split_health(body.extraction)
    email = InboundEmail(**body.email.model_dump(mode="python"))
    req = Request(
        email=email,
        camp=camp,
        category=body.category,
        status=RequestStatus.NEEDS_REVIEW,  # no request is ever auto-validated
        extraction=extraction,
        min_confidence=body.min_confidence,
        model=body.model,
        latency_ms=body.latency_ms,
    )
    session.add(req)
    session.flush()
    if health:
        session.add(RequestHealth(request_id=req.id, items=health))
    return req, health


@router.post("", response_model=RequestDetail, status_code=status.HTTP_201_CREATED)
def create_request(
    body: RequestCreate,
    session: SessionDep,
    principal: Annotated[Principal, Depends(require(Action.REQUEST_CREATE))],
) -> RequestDetail:
    camp: Camp | None = None
    if body.camp_code:
        camp = session.scalar(select(Camp).where(Camp.code == body.camp_code))
        if camp is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "unknown camp_code")
    if not is_allowed(principal, Action.REQUEST_CREATE, camp=body.camp_code):
        raise deny(session, principal, action=Action.REQUEST_CREATE, entity_type="request")
    if already_ingested(session, body.email.message_id):
        raise HTTPException(status.HTTP_409_CONFLICT, "email already ingested")
    req, health = store_request(session, body, camp)
    record_event(
        session,
        principal,
        action=Action.REQUEST_CREATE.value,
        entity_type="request",
        entity_id=str(req.id),
        camp_code=body.camp_code,
        outcome="granted",
        payload={"health_items": len(health)},
    )
    session.flush()
    session.refresh(req)
    return _detail(session, principal, req)


@router.get("", response_model=list[RequestOut])
def list_requests(
    session: SessionDep,
    principal: Annotated[Principal, Depends(require(Action.REQUEST_VIEW))],
    status_: Annotated[RequestStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[RequestOut]:
    query = (
        select(Request)
        .options(joinedload(Request.camp), joinedload(Request.email))
        .order_by(Request.created_at.desc())
        .limit(limit)
    )
    camps = visible_camps(principal, Action.REQUEST_VIEW)
    if camps is not None:
        query = query.join(Request.camp).where(Camp.code.in_(camps))
    if status_ is not None:
        query = query.where(Request.status == status_)
    return [_summary(r) for r in session.scalars(query)]


@router.get("/{request_id}", response_model=RequestDetail)
def get_request(
    request_id: uuid.UUID,
    session: SessionDep,
    principal: Annotated[Principal, Depends(require(Action.REQUEST_VIEW))],
) -> RequestDetail:
    req = _load(session, request_id)
    if not is_allowed(principal, Action.REQUEST_VIEW, camp=_camp_code(req)):
        raise deny(
            session,
            principal,
            action=Action.REQUEST_VIEW,
            entity_type="request",
            entity_id=str(req.id),
            camp_code=_camp_code(req),
        )
    return _detail(session, principal, req)


def _reviewable(session: Session, principal: Principal, request_id: uuid.UUID) -> Request:
    req = _load(session, request_id)
    if not is_allowed(principal, Action.REQUEST_VALIDATE, camp=_camp_code(req)):
        raise deny(
            session,
            principal,
            action=Action.REQUEST_VALIDATE,
            entity_type="request",
            entity_id=str(req.id),
            camp_code=_camp_code(req),
        )
    if req.status is not RequestStatus.NEEDS_REVIEW:
        raise HTTPException(status.HTTP_409_CONFLICT, f"request is {req.status.value}")
    return req


def _review(
    session: Session,
    principal: Principal,
    request_id: uuid.UUID,
    body: ReviewIn,
    new_status: RequestStatus,
    req: Request | None = None,
) -> RequestDetail:
    req = req or _reviewable(session, principal, request_id)
    if new_status is RequestStatus.VALIDATED:
        pending = uncleared_blockers(req.extraction or {})
        if pending:
            raise HTTPException(
                status.HTTP_409_CONFLICT, f"blockers not cleared: {', '.join(pending)}"
            )
        if missing_category(req.extraction or {}):
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "no category: the model gave none; choose one before validating",
            )
    req.status = new_status
    req.review_note = body.note
    req.reviewed_by = principal.subject
    req.reviewed_at = datetime.now(UTC)
    record_event(
        session,
        principal,
        action=f"request.{new_status.value}",
        entity_type="request",
        entity_id=str(req.id),
        camp_code=_camp_code(req),
        outcome="granted",
    )
    session.flush()
    return _detail(session, principal, req)


@router.post("/{request_id}/validate", response_model=RequestDetail)
def validate_request(
    request_id: uuid.UUID,
    body: ValidateIn,
    session: SessionDep,
    principal: Annotated[Principal, Depends(require(Action.REQUEST_VALIDATE))],
) -> RequestDetail:
    """Validate. A category chosen by the reviewer that differs from the current one (or that
    fills a category the model left empty) is recorded as a correction."""
    req = _reviewable(session, principal, request_id)
    if body.category is not None and (
        body.category is not req.category or missing_category(req.extraction or {})
    ):
        req.category = body.category
        _record_corrections(session, principal, req, {"category": body.category.value})
    return _review(
        session, principal, request_id, ReviewIn(note=body.note), RequestStatus.VALIDATED, req
    )


@router.post("/{request_id}/reject", response_model=RequestDetail)
def reject_request(
    request_id: uuid.UUID,
    body: ReviewIn,
    session: SessionDep,
    principal: Annotated[Principal, Depends(require(Action.REQUEST_VALIDATE))],
) -> RequestDetail:
    return _review(session, principal, request_id, body, RequestStatus.REJECTED)


def _record_corrections(
    session: Session, principal: Principal, req: Request, fields: dict[str, Any]
) -> None:
    """Record each corrected value next to the model's (kept in ``fields``), with the previous
    value, the reviewer and the time, and audit it (field names only, never values)."""
    extraction = dict(req.extraction or {})
    raw_fields = extraction.get("fields")
    stored: dict[str, Any] = raw_fields if isinstance(raw_fields, dict) else {}
    now = datetime.now(UTC).isoformat()
    corrections = dict(extraction.get("corrections") or {})
    for name, value in fields.items():
        entry = stored.get(name)
        previous = entry.get("value") if isinstance(entry, dict) else None
        corrections[name] = {"from": previous, "to": value, "by": principal.subject, "at": now}
    extraction["corrections"] = corrections
    req.extraction = extraction
    record_event(
        session,
        principal,
        action="request.corrected",
        entity_type="request",
        entity_id=str(req.id),
        camp_code=_camp_code(req),
        outcome="granted",
        payload={"fields": sorted(fields)},
    )


@router.post("/{request_id}/correct", response_model=RequestDetail)
def correct_request(
    request_id: uuid.UUID,
    body: CorrectionIn,
    session: SessionDep,
    principal: Annotated[Principal, Depends(require(Action.REQUEST_VALIDATE))],
) -> RequestDetail:
    """Validate with corrected values. The model's values stay in ``fields``; each
    correction is recorded with its previous value, the reviewer and the time."""
    req = _reviewable(session, principal, request_id)
    unknown = sorted(set(body.fields) - set(FIELD_NAMES))
    if unknown:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, f"unknown fields: {', '.join(unknown)}"
        )
    if "category" in body.fields:
        try:
            req.category = RequestCategory(body.fields["category"])
        except ValueError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "invalid category") from exc
    if "camp_code" in body.fields:
        code = body.fields["camp_code"]
        camp = session.scalar(select(Camp).where(Camp.code == code)) if code else None
        if code and camp is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "unknown camp_code")
        if code and not is_allowed(principal, Action.REQUEST_VALIDATE, camp=code):
            raise deny(
                session,
                principal,
                action=Action.REQUEST_VALIDATE,
                entity_type="request",
                entity_id=str(req.id),
                camp_code=code,
            )
        req.camp = camp
    _record_corrections(session, principal, req, body.fields)
    return _review(
        session, principal, request_id, ReviewIn(note=body.note), RequestStatus.VALIDATED, req
    )


@router.post("/{request_id}/findings/{code}/clear", response_model=RequestDetail)
def clear_finding(
    request_id: uuid.UUID,
    code: str,
    body: ClearanceIn,
    session: SessionDep,
    principal: Annotated[Principal, Depends(require(Action.REQUEST_VALIDATE))],
) -> RequestDetail:
    """Clear a blocker after checking it by hand. R015 needs a written reason."""
    req = _reviewable(session, principal, request_id)
    extraction = dict(req.extraction or {})
    matching = [f for f in blockers(extraction) if f["code"] == code]
    if not matching:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"no blocker {code} on this request")
    reason = body.reason.strip()
    if any(f.get("clear_requires_reason") for f in matching) and len(reason) < MIN_CLEAR_REASON:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"{code} needs a written reason of at least {MIN_CLEAR_REASON} characters",
        )
    clearances = dict(extraction.get("clearances") or {})
    clearances[code] = {
        "reason": reason,
        "by": principal.subject,
        "at": datetime.now(UTC).isoformat(),
    }
    extraction["clearances"] = clearances
    req.extraction = extraction
    record_event(
        session,
        principal,
        action="request.finding_cleared",
        entity_type="request",
        entity_id=str(req.id),
        camp_code=_camp_code(req),
        outcome="granted",
        payload={"code": code},
    )
    session.flush()
    return _detail(session, principal, req)
