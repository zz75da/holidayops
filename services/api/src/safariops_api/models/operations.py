"""Inbound emails, requests, safari dossiers, segments and service tasks."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    Sequence,
    SmallInteger,
    String,
    Table,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from safariops_api.models.base import Base, Timestamps, UUIDPk
from safariops_api.models.people import Client, Traveller
from safariops_api.models.reference import Camp, SalesChannel, str_enum
from safariops_core.domain.enums import (
    Department,
    DossierStatus,
    RequestCategory,
    RequestStatus,
    SegmentKind,
    TaskPriority,
    TaskStatus,
)

dossier_ref_seq = Sequence("dossier_ref_seq", schema="ops", metadata=Base.metadata)


class InboundEmail(UUIDPk, Base):
    __tablename__ = "inbound_email"

    message_id: Mapped[str] = mapped_column(String(255), unique=True)
    mailpit_id: Mapped[str | None] = mapped_column(String(64))
    from_address: Mapped[str] = mapped_column(String(254))
    subject: Mapped[str] = mapped_column(String(400))
    body_text: Mapped[str] = mapped_column(Text)
    language: Mapped[str | None] = mapped_column(String(2))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Request(UUIDPk, Timestamps, Base):
    """A customer request extracted from an email; always validated by a human."""

    __tablename__ = "request"
    __table_args__ = (CheckConstraint("min_confidence BETWEEN 0 AND 1", name="confidence_range"),)

    email_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("ops.inbound_email.id"))
    client_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("ops.client.id"))
    camp_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("ops.camp.id"), index=True)
    category: Mapped[RequestCategory] = mapped_column(str_enum(RequestCategory, "request_category"))
    status: Mapped[RequestStatus] = mapped_column(
        str_enum(RequestStatus, "request_status"), index=True
    )
    # Structured extraction: every field carries value, quote, offsets and confidence.
    extraction: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    min_confidence: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))
    model: Mapped[str | None] = mapped_column(String(80))
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    review_note: Mapped[str | None] = mapped_column(Text)
    reviewed_by: Mapped[str | None] = mapped_column(String(150))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    email: Mapped[InboundEmail | None] = relationship()
    camp: Mapped[Camp | None] = relationship()


class RequestHealth(Base):
    """Health part of an extraction, split from `request.extraction` on write.

    Like `traveller_health` and `inbound_email`, it is not granted to the back-office DB
    role: it is only served by the API, which audits every read.
    """

    __tablename__ = "request_health"

    request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ops.request.id", ondelete="CASCADE"), primary_key=True
    )
    items: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)


dossier_traveller = Table(
    "dossier_traveller",
    Base.metadata,
    Column("dossier_id", ForeignKey("ops.dossier.id", ondelete="CASCADE"), primary_key=True),
    Column("traveller_id", ForeignKey("ops.traveller.id"), primary_key=True),
)


class Dossier(UUIDPk, Timestamps, Base):
    __tablename__ = "dossier"
    __table_args__ = (
        CheckConstraint("travel_start <= travel_end", name="dates_ordered"),
        CheckConstraint("adults >= 0 AND children >= 0", name="pax_non_negative"),
    )

    reference: Mapped[str] = mapped_column(String(20), unique=True)
    client_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ops.client.id"), index=True)
    request_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("ops.request.id"))
    channel_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ops.sales_channel.id"))
    status: Mapped[DossierStatus] = mapped_column(str_enum(DossierStatus, "dossier_status"))
    travel_start: Mapped[date] = mapped_column(Date)
    travel_end: Mapped[date] = mapped_column(Date)
    adults: Mapped[int] = mapped_column(SmallInteger)
    children: Mapped[int] = mapped_column(SmallInteger, default=0)
    notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[str] = mapped_column(String(150))

    client: Mapped[Client] = relationship()
    channel: Mapped[SalesChannel] = relationship()
    travellers: Mapped[list[Traveller]] = relationship(secondary=dossier_traveller)
    segments: Mapped[list["DossierSegment"]] = relationship(
        back_populates="dossier", order_by="DossierSegment.start_date"
    )


class DossierSegment(UUIDPk, Base):
    __tablename__ = "dossier_segment"
    __table_args__ = (CheckConstraint("start_date <= end_date", name="dates_ordered"),)

    dossier_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ops.dossier.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[SegmentKind] = mapped_column(str_enum(SegmentKind, "segment_kind"))
    camp_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("ops.camp.id"), index=True)
    room_type_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("ops.room_type.id"))
    activity_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("ops.activity.id"))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)  # check-out day for stays
    pax_adults: Mapped[int] = mapped_column(SmallInteger)
    pax_children: Mapped[int] = mapped_column(SmallInteger, default=0)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)

    dossier: Mapped[Dossier] = relationship(back_populates="segments")
    camp: Mapped[Camp | None] = relationship()


class ServiceTask(UUIDPk, Timestamps, Base):
    __tablename__ = "service_task"

    camp_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ops.camp.id"), index=True)
    dossier_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("ops.dossier.id"))
    request_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("ops.request.id"))
    department: Mapped[Department] = mapped_column(str_enum(Department, "department"))
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    priority: Mapped[TaskPriority] = mapped_column(str_enum(TaskPriority, "task_priority"))
    status: Mapped[TaskStatus] = mapped_column(str_enum(TaskStatus, "task_status"), index=True)
    # True when the task relates to health data: details are only in /dossiers/{id}/health.
    contains_health_ref: Mapped[bool] = mapped_column(Boolean, default=False)
    due_date: Mapped[date | None] = mapped_column(Date)
    assignee: Mapped[str | None] = mapped_column(String(150))

    camp: Mapped[Camp] = relationship()
