"""Append-only audit log (schema `audit`). UPDATE/DELETE are blocked by a trigger."""

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, DateTime, Identity, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from holidayops_api.models.base import Base


class AuditEvent(Base):
    __tablename__ = "event"
    __table_args__ = {"schema": "audit"}

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    actor: Mapped[str] = mapped_column(String(150))
    actor_kind: Mapped[str] = mapped_column(String(16))  # user | service
    actor_role: Mapped[str | None] = mapped_column(String(32))
    action: Mapped[str] = mapped_column(String(60), index=True)  # e.g. health.view
    entity_type: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[str | None] = mapped_column(String(64))
    camp_code: Mapped[str | None] = mapped_column(String(8))
    outcome: Mapped[str] = mapped_column(String(16))  # granted | denied | full | flag
    # Never store health details here: only ids and counts.
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
