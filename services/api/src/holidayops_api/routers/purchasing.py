"""Purchasing: anonymous weekly diet counts and certified-product lead times (ADR 021).

Versioned under /v1. Only fixed cells (one camp, whole ISO weeks) can be asked, so two answers
can never be subtracted to isolate one guest; small cells are banded (k = 3). Every call is
written to the audit log (counts only).
"""

from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from holidayops_api.audit import record_event
from holidayops_api.models import (
    Camp,
    DietLeadTime,
    Dossier,
    DossierSegment,
    Traveller,
    TravellerHealth,
    dossier_traveller,
)
from holidayops_api.schemas import DietCountOut, LeadTimeIn, LeadTimeOut
from holidayops_api.security.deps import SessionDep, require
from holidayops_core.auth.principal import Principal
from holidayops_core.domain.diet_counts import (
    MAX_WEEKS,
    DietStay,
    parse_iso_week,
    weekly_diet_counts,
)
from holidayops_core.domain.enums import DietCode, DossierStatus, SegmentKind
from holidayops_core.permissions.actions import Action

router = APIRouter(prefix="/purchasing", tags=["purchasing"])

_DIET_COUNT_PARAMS = {"camp_code", "week", "weeks"}
# Unique (camp_id, diet_code), NULLS NOT DISTINCT: the camp-less row is the default.
LEAD_TIME_UNIQUE = "uq_diet_lead_time_camp_id"


def _camp(session: Session, code: str) -> Camp:
    camp = session.scalar(select(Camp).where(Camp.code == code))
    if camp is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "unknown camp_code")
    return camp


def _lead_times(session: Session, camp: Camp) -> dict[DietCode, DietLeadTime]:
    """Camp-specific lead times, else the default (camp NULL)."""
    rows = session.scalars(
        select(DietLeadTime).where(
            (DietLeadTime.camp_id == camp.id) | (DietLeadTime.camp_id.is_(None))
        )
    )
    out: dict[DietCode, DietLeadTime] = {}
    for row in sorted(rows, key=lambda r: r.camp_id is not None):  # camp rows override
        out[row.diet_code] = row
    return out


@router.get(
    "/diet-counts",
    response_model=list[DietCountOut],
    summary="Anonymous diet counts per camp and ISO week",
)
def diet_counts(
    request: Request,
    session: SessionDep,
    principal: Annotated[Principal, Depends(require(Action.DIET_COUNT_VIEW))],
    camp_code: Annotated[str, Query(min_length=3, max_length=3)],
    week: Annotated[str, Query(description="First ISO week, e.g. 2027-W11")],
    weeks: Annotated[int, Query(ge=1, le=MAX_WEEKS)] = 1,
) -> list[DietCountOut]:
    unknown = set(request.query_params) - _DIET_COUNT_PARAMS
    if unknown:  # e.g. date_from: arbitrary ranges are refused, not silently ignored
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"unsupported parameter(s): {', '.join(sorted(unknown))}; whole ISO weeks only",
        )
    try:
        first = parse_iso_week(week)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    camp = _camp(session, camp_code)
    stays = _diet_stays(session, camp, first, weeks)
    cells = weekly_diet_counts(stays, camp.code, first, weeks)
    leads = _lead_times(session, camp)
    out = [
        DietCountOut(
            **{f: getattr(c, f) for f in DietCountOut.model_fields if hasattr(c, f)},
            lead_time_days=leads[c.diet_code].lead_days if c.diet_code in leads else None,
            lead_time_is_assumption=(
                leads[c.diet_code].is_assumption if c.diet_code in leads else None
            ),
        )
        for c in cells
    ]
    record_event(
        session,
        principal,
        action=Action.DIET_COUNT_VIEW.value,
        entity_type="diet_counts",
        camp_code=camp.code,
        outcome="granted",
        payload={"week": week, "weeks": weeks, "cells": len(out)},
    )
    return out


def _diet_stays(session: Session, camp: Camp, first: date, weeks: int) -> list[DietStay]:
    """Stays at the camp of travellers with a diet code (inside the API: never returned)."""
    end = first + timedelta(weeks=weeks)
    rows = session.execute(
        select(
            Traveller.id,
            DossierSegment.start_date,
            DossierSegment.end_date,
            TravellerHealth.diet_code,
        )
        .join(TravellerHealth, TravellerHealth.traveller_id == Traveller.id)
        .join(dossier_traveller, dossier_traveller.c.traveller_id == Traveller.id)
        .join(Dossier, Dossier.id == dossier_traveller.c.dossier_id)
        .join(DossierSegment, DossierSegment.dossier_id == Dossier.id)
        .where(
            TravellerHealth.diet_code.is_not(None),
            DossierSegment.kind == SegmentKind.STAY,
            DossierSegment.camp_id == camp.id,
            Dossier.status != DossierStatus.CANCELLED,
            DossierSegment.start_date < end,
            DossierSegment.end_date > first,
        )
    )
    return [
        DietStay(traveller_id, camp.code, start, stop, diet)
        for traveller_id, start, stop, diet in rows
        if diet is not None
    ]


@router.get("/lead-times", response_model=list[LeadTimeOut], summary="Certified lead times")
def list_lead_times(
    session: SessionDep,
    _principal: Annotated[Principal, Depends(require(Action.DIET_COUNT_VIEW))],
) -> list[LeadTimeOut]:
    rows = session.execute(
        select(DietLeadTime, Camp.code)
        .outerjoin(Camp, Camp.id == DietLeadTime.camp_id)
        .order_by(Camp.code.nulls_first(), DietLeadTime.diet_code)
    )
    return [
        LeadTimeOut(
            camp_code=code,
            diet_code=row.diet_code,
            lead_days=row.lead_days,
            is_assumption=row.is_assumption,
            note=row.note,
            updated_by=row.updated_by,
        )
        for row, code in rows
    ]


@router.put("/lead-times", response_model=LeadTimeOut, summary="Set a certified lead time")
def set_lead_time(
    body: LeadTimeIn,
    session: SessionDep,
    principal: Annotated[Principal, Depends(require(Action.LEAD_TIME_EDIT))],
) -> LeadTimeOut:
    camp = _camp(session, body.camp_code) if body.camp_code else None
    values = {
        "lead_days": body.lead_days,
        "note": body.note,
        "is_assumption": False,  # set by a person: no longer a placeholder
        "updated_by": principal.subject,
    }
    # One atomic statement: a select-then-insert let two concurrent writers of a new pair
    # both insert, and the second got a 500 on the unique constraint (load test, 23 Dec).
    upsert = (
        pg_insert(DietLeadTime)
        .values(camp_id=camp.id if camp else None, diet_code=body.diet_code, **values)
        .on_conflict_do_update(
            constraint=LEAD_TIME_UNIQUE, set_={**values, "updated_at": func.now()}
        )
        .returning(DietLeadTime.diet_code, DietLeadTime.lead_days, DietLeadTime.note)
    )
    row = session.execute(upsert).one()
    record_event(
        session,
        principal,
        action=Action.LEAD_TIME_EDIT.value,
        entity_type="diet_lead_time",
        camp_code=body.camp_code,
        outcome="granted",
        payload={"diet_code": body.diet_code.value, "lead_days": body.lead_days},
    )
    return LeadTimeOut(
        camp_code=body.camp_code,
        diet_code=row.diet_code,
        lead_days=row.lead_days,
        is_assumption=False,
        note=row.note,
        updated_by=principal.subject,
    )
