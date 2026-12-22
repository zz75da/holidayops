"""Holiday dossiers (bookings) and the audited health view of their travellers."""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import exists, select
from sqlalchemy.orm import Session, selectinload

from holidayops_api.audit import record_event
from holidayops_api.models import (
    Activity,
    Camp,
    Client,
    Dossier,
    DossierSegment,
    RoomType,
    SalesChannel,
    Traveller,
)
from holidayops_api.models.operations import dossier_ref_seq, dossier_traveller
from holidayops_api.schemas import (
    DossierCreate,
    DossierDetail,
    DossierHealthOut,
    DossierOut,
    HealthItemOut,
    SegmentOut,
    TravellerHealthOut,
)
from holidayops_api.security.deps import SessionDep, deny, require
from holidayops_core.auth.principal import Principal
from holidayops_core.domain.config import current
from holidayops_core.domain.enums import DossierStatus, HealthKind, SegmentKind
from holidayops_core.permissions.actions import Action, HealthView
from holidayops_core.permissions.policy import health_view, is_allowed, visible_camps

router = APIRouter(prefix="/dossiers", tags=["dossiers"])

DIETARY_KINDS = frozenset(
    {HealthKind.ALLERGY, HealthKind.INTOLERANCE, HealthKind.DIETARY_PREFERENCE}
)
_VIEW_RANK = {HealthView.NONE: 0, HealthView.FLAG: 1, HealthView.FULL: 2}


def _camp_codes(dossier: Dossier) -> list[str]:
    return sorted({s.camp.code for s in dossier.segments if s.camp is not None})


def _out(dossier: Dossier) -> DossierOut:
    return DossierOut(
        id=dossier.id,
        reference=dossier.reference,
        status=dossier.status,
        client_name=dossier.client.full_name,
        channel_code=dossier.channel.code,
        travel_start=dossier.travel_start,
        travel_end=dossier.travel_end,
        adults=dossier.adults,
        children=dossier.children,
        camp_codes=_camp_codes(dossier),
    )


def _detail(dossier: Dossier) -> DossierDetail:
    return DossierDetail(
        **_out(dossier).model_dump(),
        notes=dossier.notes,
        segments=[
            SegmentOut(
                id=s.id,
                kind=s.kind,
                camp_code=s.camp.code if s.camp else None,
                start_date=s.start_date,
                end_date=s.end_date,
                pax_adults=s.pax_adults,
                pax_children=s.pax_children,
            )
            for s in dossier.segments
        ],
    )


_LOAD = (
    selectinload(Dossier.segments).selectinload(DossierSegment.camp),
    selectinload(Dossier.client),
    selectinload(Dossier.channel),
)


def _load_visible(
    session: Session, principal: Principal, dossier_id: uuid.UUID, action: Action
) -> Dossier:
    dossier = session.scalar(select(Dossier).options(*_LOAD).where(Dossier.id == dossier_id))
    if dossier is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "dossier not found")
    camps: list[str | None] = [*_camp_codes(dossier)] or [None]
    if not any(is_allowed(principal, action, camp=c) for c in camps):
        raise deny(
            session,
            principal,
            action=action,
            entity_type="dossier",
            entity_id=str(dossier.id),
        )
    return dossier


@router.get("", response_model=list[DossierOut])
def list_dossiers(
    session: SessionDep,
    principal: Annotated[Principal, Depends(require(Action.DOSSIER_VIEW))],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[DossierOut]:
    query = select(Dossier).options(*_LOAD).order_by(Dossier.travel_start).limit(limit)
    camps = visible_camps(principal, Action.DOSSIER_VIEW)
    if camps is not None:
        query = query.where(
            exists()
            .where(DossierSegment.dossier_id == Dossier.id)
            .where(DossierSegment.camp_id == Camp.id)
            .where(Camp.code.in_(camps))
        )
    return [_out(d) for d in session.scalars(query)]


@router.get("/{dossier_id}", response_model=DossierDetail)
def get_dossier(
    dossier_id: uuid.UUID,
    session: SessionDep,
    principal: Annotated[Principal, Depends(require(Action.DOSSIER_VIEW))],
) -> DossierDetail:
    return _detail(_load_visible(session, principal, dossier_id, Action.DOSSIER_VIEW))


def _by_code[T: (Camp, SalesChannel)](session: Session, model: type[T], code: str) -> T:
    obj = session.scalar(select(model).where(model.code == code))
    if obj is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, f"unknown {model.__name__} {code}"
        )
    return obj


@router.post("", response_model=DossierDetail, status_code=status.HTTP_201_CREATED)
def create_dossier(
    body: DossierCreate,
    session: SessionDep,
    principal: Annotated[Principal, Depends(require(Action.DOSSIER_EDIT))],
) -> DossierDetail:
    for seg in body.segments:
        if seg.camp_code and not is_allowed(principal, Action.DOSSIER_EDIT, camp=seg.camp_code):
            raise deny(
                session,
                principal,
                action=Action.DOSSIER_EDIT,
                entity_type="dossier",
                camp_code=seg.camp_code,
            )
    channel = _by_code(session, SalesChannel, body.channel_code)
    client = Client(**body.client.model_dump())
    travellers = [Traveller(client=client, **t.model_dump()) for t in body.travellers]

    segments: list[DossierSegment] = []
    for seg in body.segments:
        camp = _by_code(session, Camp, seg.camp_code) if seg.camp_code else None
        room_type_id = activity_id = None
        if seg.room_type_code and camp:
            room_type_id = session.scalar(
                select(RoomType.id).where(
                    RoomType.camp_id == camp.id, RoomType.code == seg.room_type_code
                )
            )
            if room_type_id is None:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "unknown room type")
        if seg.activity_code and camp:
            activity_id = session.scalar(
                select(Activity.id).where(
                    Activity.camp_id == camp.id, Activity.code == seg.activity_code
                )
            )
            if activity_id is None:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "unknown activity")
        segments.append(
            DossierSegment(
                kind=seg.kind,
                camp=camp,
                room_type_id=room_type_id,
                activity_id=activity_id,
                start_date=seg.start_date,
                end_date=seg.end_date,
                pax_adults=seg.pax_adults,
                pax_children=seg.pax_children,
            )
        )

    travel_start = min(s.start_date for s in body.segments)
    travel_end = max(s.end_date for s in body.segments)
    seq = session.execute(dossier_ref_seq.next_value()).scalar_one()
    adults = sum(1 for t in body.travellers if t.age_years is None or t.age_years >= 18)
    dossier = Dossier(
        reference=f"{current().reference_prefix}-{travel_start.year}-{seq:05d}",
        client=client,
        request_id=body.request_id,
        channel=channel,
        status=DossierStatus.DRAFT,
        travel_start=travel_start,
        travel_end=travel_end,
        adults=adults,
        children=len(body.travellers) - adults,
        notes=body.notes,
        created_by=principal.subject,
        travellers=travellers,
        segments=segments,
    )
    session.add(dossier)
    session.flush()
    record_event(
        session,
        principal,
        action=Action.DOSSIER_EDIT.value,
        entity_type="dossier",
        entity_id=str(dossier.id),
        outcome="granted",
        payload={"reference": dossier.reference},
    )
    return _detail(dossier)


@router.get("/{dossier_id}/health", response_model=DossierHealthOut)
def get_dossier_health(
    dossier_id: uuid.UUID,
    session: SessionDep,
    principal: Annotated[Principal, Depends(require(Action.DOSSIER_VIEW))],
) -> DossierHealthOut:
    """Health data of the travellers, as much as the role allows. Every call is audited."""
    dossier = _load_visible(session, principal, dossier_id, Action.DOSSIER_VIEW)
    today = datetime.now(UTC).date()
    view = HealthView.NONE
    for seg in dossier.segments:
        if seg.kind is SegmentKind.STAY and seg.camp is not None:
            candidate = health_view(
                principal,
                camp=seg.camp.code,
                stay_start=seg.start_date,
                stay_end=seg.end_date,
                today=today,
            )
            view = max(view, candidate, key=_VIEW_RANK.__getitem__)
    if view is HealthView.NONE:
        raise deny(
            session,
            principal,
            action="health.view",
            entity_type="dossier",
            entity_id=str(dossier.id),
        )

    travellers = session.scalars(
        select(Traveller)
        .join(dossier_traveller, dossier_traveller.c.traveller_id == Traveller.id)
        .where(dossier_traveller.c.dossier_id == dossier.id)
        .options(selectinload(Traveller.health_items))
        .order_by(Traveller.full_name)
    ).all()
    out: list[TravellerHealthOut] = []
    item_count = 0
    for t in travellers:
        dietary = any(h.kind in DIETARY_KINDS for h in t.health_items)
        items = None
        if view is HealthView.FULL:
            items = [
                HealthItemOut(kind=h.kind, label=h.label, severity=h.severity, notes=h.notes)
                for h in t.health_items
            ]
            item_count += len(items)
        out.append(
            TravellerHealthOut(
                traveller_id=t.id,
                full_name=t.full_name,
                dietary_check_required=dietary,
                items=items,
            )
        )
    record_event(
        session,
        principal,
        action="health.view",
        entity_type="dossier",
        entity_id=str(dossier.id),
        outcome=view.value,
        payload={"camps": _camp_codes(dossier), "travellers": len(out), "items": item_count},
    )
    return DossierHealthOut(dossier_id=dossier.id, view=view, travellers=out)
