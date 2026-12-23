"""Write audit events. Payloads hold ids and counts only, never health details."""

from typing import Any

from sqlalchemy.orm import Session

from holidayops_api.models import AuditEvent
from holidayops_core.auth.principal import Principal


def record_event(
    session: Session,
    principal: Principal,
    *,
    action: str,
    entity_type: str,
    outcome: str,
    entity_id: str | None = None,
    camp_code: str | None = None,
    payload: dict[str, Any] | None = None,
) -> None:
    session.add(
        AuditEvent(
            actor=principal.subject,
            actor_kind=principal.kind.value,
            actor_role=principal.role.value if principal.role else None,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            camp_code=camp_code,
            outcome=outcome,
            payload=payload or {},
        )
    )
