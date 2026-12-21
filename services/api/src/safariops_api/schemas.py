"""Pydantic request/response models of the HTTP API."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from safariops_core.domain.enums import (
    CampStatus,
    Department,
    DossierStatus,
    HealthKind,
    RequestCategory,
    RequestStatus,
    Role,
    SegmentKind,
    Severity,
    TaskPriority,
    TaskStatus,
)
from safariops_core.permissions.actions import HealthView


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------- identity
class MeOut(BaseModel):
    subject: str
    kind: str
    role: Role | None
    camps: list[str]
    scopes: list[str]


# ---------------------------------------------------------------- reference
class CampOut(ORM):
    code: str
    name: str
    region: str
    status: CampStatus


# ---------------------------------------------------------------- requests
class InboundEmailIn(BaseModel):
    message_id: str = Field(max_length=255)
    mailpit_id: str | None = Field(default=None, max_length=64)
    from_address: EmailStr
    subject: str = Field(max_length=400)
    body_text: str
    language: str | None = Field(default=None, min_length=2, max_length=2)
    received_at: datetime


class RequestCreate(BaseModel):
    email: InboundEmailIn
    camp_code: str | None = None
    category: RequestCategory = RequestCategory.NEW_BOOKING
    extraction: dict[str, Any] = Field(default_factory=dict)
    min_confidence: Decimal | None = Field(default=None, ge=0, le=1)
    model: str | None = None
    latency_ms: int | None = Field(default=None, ge=0)


class RequestOut(ORM):
    id: uuid.UUID
    camp_code: str | None
    category: RequestCategory
    status: RequestStatus
    min_confidence: Decimal | None
    model: str | None
    subject: str | None
    from_address: str | None
    reviewed_by: str | None
    reviewed_at: datetime | None
    created_at: datetime


class RequestDetail(RequestOut):
    # The raw email may contain health data: only returned when health_view == "full".
    body_text: str | None
    extraction: dict[str, Any]
    health_view: HealthView
    health: list[dict[str, Any]] | None  # only when health_view == "full"
    dietary_check_required: bool | None  # when health_view in ("full", "flag")
    review_note: str | None


class ReviewIn(BaseModel):
    note: str | None = Field(default=None, max_length=2000)


# ---------------------------------------------------------------- dossiers
class ClientIn(BaseModel):
    full_name: str = Field(max_length=160)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=40)
    country: str | None = Field(default=None, min_length=2, max_length=2)


class TravellerIn(BaseModel):
    full_name: str = Field(max_length=160)
    age_years: int | None = Field(default=None, ge=0, le=120)


class SegmentIn(BaseModel):
    kind: SegmentKind
    camp_code: str | None = None
    room_type_code: str | None = None
    activity_code: str | None = None
    start_date: date
    end_date: date
    pax_adults: int = Field(ge=0)
    pax_children: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.end_date < self.start_date:
            raise ValueError("end_date must not be before start_date")
        if self.kind in (SegmentKind.STAY, SegmentKind.ACTIVITY) and not self.camp_code:
            raise ValueError("stay and activity segments need a camp_code")
        return self


class DossierCreate(BaseModel):
    client: ClientIn
    channel_code: str
    request_id: uuid.UUID | None = None
    travellers: list[TravellerIn] = Field(min_length=1)
    segments: list[SegmentIn] = Field(min_length=1)
    notes: str | None = None


class SegmentOut(ORM):
    id: uuid.UUID
    kind: SegmentKind
    camp_code: str | None
    start_date: date
    end_date: date
    pax_adults: int
    pax_children: int


class DossierOut(ORM):
    id: uuid.UUID
    reference: str
    status: DossierStatus
    client_name: str
    channel_code: str
    travel_start: date
    travel_end: date
    adults: int
    children: int
    camp_codes: list[str]


class DossierDetail(DossierOut):
    segments: list[SegmentOut]
    notes: str | None


class HealthItemOut(BaseModel):
    kind: HealthKind
    label: str
    severity: Severity
    notes: str | None


class TravellerHealthOut(BaseModel):
    traveller_id: uuid.UUID
    full_name: str
    dietary_check_required: bool
    # Present only when view == "full".
    items: list[HealthItemOut] | None = None


class DossierHealthOut(BaseModel):
    dossier_id: uuid.UUID
    view: HealthView
    travellers: list[TravellerHealthOut]


# ---------------------------------------------------------------- tasks
class TaskOut(ORM):
    id: uuid.UUID
    camp_code: str
    dossier_id: uuid.UUID | None
    department: Department
    title: str
    description: str | None
    priority: TaskPriority
    status: TaskStatus
    contains_health_ref: bool
    due_date: date | None
    assignee: str | None


class TaskUpdate(BaseModel):
    status: TaskStatus | None = None
    assignee: str | None = Field(default=None, max_length=150)


# ---------------------------------------------------------------- stats
class HeadcountOut(BaseModel):
    """Aggregated, anonymous: no name, age or health information."""

    camp_code: str
    night: date
    adults: int
    children: int
