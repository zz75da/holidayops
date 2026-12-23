"""Retention of health and diet data (GDPR storage limitation, ADR 022).

N days (default 30, ``HEALTH_RETENTION_DAYS``) after the guest's departure:

- ``traveller_health`` rows are deleted, after adding the traveller's nights to the anonymous
  ``dietary_aggregate`` (camp, night, diet or EU allergen code, guest count: no person);
- ``request_health`` rows are deleted and the request is marked ``health_purged_at``;
- the raw body of that request's email is replaced by a placeholder (``purged_at``);
- ``service_task_health`` notes of the related tasks are deleted.

The job is idempotent: a second run finds nothing left to purge. Every purged entity gets one
audit event (ids and counts only). It runs from ``tasks.ps1 purge-health`` now and from
Airflow in phase 4 (same command). "Departure" is the latest end of the stays known for the
person or request; without any stay it falls back to the requested check-out, then to the
date the request was received, so nothing is kept forever.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from holidayops_api.audit import record_event
from holidayops_api.models import (
    DietaryAggregate,
    Dossier,
    DossierSegment,
    InboundEmail,
    Request,
    RequestHealth,
    ServiceTask,
    ServiceTaskHealth,
    TravellerHealth,
    dossier_traveller,
)
from holidayops_core.auth.principal import Principal
from holidayops_core.domain.enums import DossierStatus, SegmentKind

ACTOR = Principal.service("retention-job", frozenset())
ACTION = "retention.purge"
PURGED_BODY = "[removed after the retention period: contained health or diet data]"


@dataclass
class PurgeReport:
    cutoff: date
    travellers: int = 0
    health_items: int = 0
    requests: int = 0
    emails: int = 0
    task_notes: int = 0
    aggregates: int = 0
    dry_run: bool = False
    entities: list[str] = field(default_factory=list)

    def summary(self) -> str:
        mode = "would purge" if self.dry_run else "purged"
        return (
            f"{mode} (departure on or before {self.cutoff.isoformat()}): "
            f"{self.health_items} health items of {self.travellers} travellers, "
            f"{self.requests} request health records, {self.emails} email bodies, "
            f"{self.task_notes} task notes; {self.aggregates} aggregate cells updated"
        )


def _request_departure(session: Session, req: Request) -> date:
    booked = session.scalar(
        select(func.max(Dossier.travel_end)).where(Dossier.request_id == req.id)
    )
    if booked is not None:
        return booked
    fields = (req.extraction or {}).get("fields", {})
    value = (fields.get("check_out") or {}).get("value")
    if isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    return req.created_at.date()


def _traveller_departure(session: Session, traveller_id: Any, items: list[TravellerHealth]) -> date:
    stays = session.scalar(
        select(func.max(Dossier.travel_end))
        .join(dossier_traveller, dossier_traveller.c.dossier_id == Dossier.id)
        .where(dossier_traveller.c.traveller_id == traveller_id)
    )
    if stays is not None:
        return stays
    dates = []
    for item in items:
        req = session.get(Request, item.source_request_id) if item.source_request_id else None
        dates.append(_request_departure(session, req) if req else item.created_at.date())
    return max(dates)


def _stay_nights(session: Session, traveller_id: Any) -> list[tuple[Any, date]]:
    """(camp id, night) of the traveller's stays, cancelled dossiers excluded."""
    rows = session.execute(
        select(DossierSegment.camp_id, DossierSegment.start_date, DossierSegment.end_date)
        .join(Dossier, Dossier.id == DossierSegment.dossier_id)
        .join(dossier_traveller, dossier_traveller.c.dossier_id == Dossier.id)
        .where(
            dossier_traveller.c.traveller_id == traveller_id,
            DossierSegment.kind == SegmentKind.STAY,
            DossierSegment.camp_id.is_not(None),
            Dossier.status != DossierStatus.CANCELLED,
        )
    )
    nights: set[tuple[Any, date]] = set()
    for camp_id, start, end in rows:
        night = start
        while night < end:
            nights.add((camp_id, night))
            night += timedelta(days=1)
    return sorted(nights, key=lambda n: (str(n[0]), n[1]))


def _codes(items: Iterable[TravellerHealth]) -> set[tuple[str, str]]:
    codes: set[tuple[str, str]] = set()
    for item in items:
        if item.diet_code is not None:
            codes.add(("diet", item.diet_code.value))
        codes.update(("allergen", c) for c in item.allergen_codes if c.startswith("EU-"))
    return codes


def _aggregate(
    session: Session, nights: list[tuple[Any, date]], codes: set[tuple[str, str]]
) -> int:
    cells = 0
    for camp_id, night in nights:
        for kind, code in sorted(codes):
            stmt = insert(DietaryAggregate).values(
                camp_id=camp_id, night=night, code_kind=kind, code=code, guests=1
            )
            session.execute(
                stmt.on_conflict_do_update(
                    index_elements=["camp_id", "night", "code_kind", "code"],
                    set_={"guests": DietaryAggregate.guests + 1},
                )
            )
            cells += 1
    return cells


def _audit(session: Session, entity_type: str, entity_id: str, payload: dict[str, Any]) -> None:
    record_event(
        session,
        ACTOR,
        action=ACTION,
        entity_type=entity_type,
        entity_id=entity_id,
        outcome="purged",
        payload=payload,
    )


def purge_health(
    session: Session, *, today: date, retention_days: int, dry_run: bool = False
) -> PurgeReport:
    """Purge what is due; the caller commits (one transaction: all or nothing)."""
    if retention_days < 1:
        raise ValueError("retention_days must be at least 1")
    report = PurgeReport(cutoff=today - timedelta(days=retention_days), dry_run=dry_run)
    now = datetime.now(UTC)
    _purge_travellers(session, report)
    _purge_requests(session, report, now)
    _purge_task_notes(session, report)
    session.flush()
    return report


def _purge_travellers(session: Session, report: PurgeReport) -> None:
    """Travellers' health and diet items, once their last stay is over."""
    by_traveller: dict[Any, list[TravellerHealth]] = {}
    for item in session.scalars(select(TravellerHealth)):
        by_traveller.setdefault(item.traveller_id, []).append(item)
    for traveller_id, items in by_traveller.items():
        if _traveller_departure(session, traveller_id, items) > report.cutoff:
            continue
        report.travellers += 1
        report.health_items += len(items)
        report.entities.append(f"traveller:{traveller_id}")
        if report.dry_run:
            continue
        report.aggregates += _aggregate(session, _stay_nights(session, traveller_id), _codes(items))
        for item in items:
            session.delete(item)
        _audit(session, "traveller", str(traveller_id), {"health_items": len(items)})


def _purge_requests(session: Session, report: PurgeReport, now: datetime) -> None:
    """Requests' health records and the raw email bodies that held them."""
    pending = session.scalars(
        select(Request)
        .join(RequestHealth, RequestHealth.request_id == Request.id)
        .where(Request.health_purged_at.is_(None))
    )
    for req in list(pending):
        if _request_departure(session, req) > report.cutoff:
            continue
        report.requests += 1
        report.entities.append(f"request:{req.id}")
        email = session.get(InboundEmail, req.email_id) if req.email_id else None
        purge_email = email is not None and email.purged_at is None
        report.emails += int(purge_email)
        if report.dry_run:
            continue
        health = session.get(RequestHealth, req.id)
        n_items = len(health.items) if health else 0
        if health is not None:
            session.delete(health)
        req.health_purged_at = now
        if email is not None and purge_email:
            email.body_text = PURGED_BODY
            email.purged_at = now
        _audit(
            session,
            "request",
            str(req.id),
            {"health_items": n_items, "email_body_purged": purge_email},
        )


def _purge_task_notes(session: Session, report: PurgeReport) -> None:
    """Health notes of tasks whose stay (or request) is over; the task itself stays."""
    rows = session.execute(
        select(ServiceTaskHealth, ServiceTask).join(
            ServiceTask, ServiceTask.id == ServiceTaskHealth.task_id
        )
    ).all()
    for note, task in rows:
        if _task_departure(session, task) > report.cutoff:
            continue
        report.task_notes += 1
        report.entities.append(f"task:{task.id}")
        if report.dry_run:
            continue
        session.delete(note)
        _audit(session, "service_task", str(task.id), {"notes": len(note.notes)})


def _task_departure(session: Session, task: ServiceTask) -> date:
    if task.dossier_id is not None:
        dossier = session.get(Dossier, task.dossier_id)
        if dossier is not None:
            return dossier.travel_end
    if task.request_id is not None:
        req = session.get(Request, task.request_id)
        if req is not None:
            return _request_departure(session, req)
    return task.due_date or task.created_at.date()
