"""Small query helpers for tests."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from holidayops_api.models import AuditEvent, Camp, Dossier, DossierSegment


def dossier_by_camp(db: Session, camp_code: str) -> Dossier:
    """First seeded dossier staying at this camp."""
    dossier = db.scalars(
        select(Dossier)
        .join(DossierSegment)
        .join(Camp, Camp.id == DossierSegment.camp_id)
        .where(Camp.code == camp_code)
    ).first()
    assert dossier is not None, f"no seeded dossier at {camp_code}"
    return dossier


def audit_events(db: Session, action: str) -> list[AuditEvent]:
    return list(db.scalars(select(AuditEvent).where(AuditEvent.action == action)))
