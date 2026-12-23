"""Pydantic request/response models of the HTTP API."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from holidayops_core.domain.enums import (
    CampStatus,
    Department,
    DietCode,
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
from holidayops_core.permissions.actions import HealthView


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
PG_INT_MAX = 2_147_483_647


class InboundEmailIn(BaseModel):
    message_id: str = Field(max_length=255)
    mailpit_id: str | None = Field(default=None, max_length=64)
    from_address: EmailStr
    subject: str = Field(max_length=400)
    # Longer bodies are cut by the mail worker; the API refuses them (see security.http).
    body_text: str = Field(max_length=100_000)
    language: str | None = Field(default=None, min_length=2, max_length=2)
    received_at: datetime


class RequestCreate(BaseModel):
    email: InboundEmailIn
    camp_code: str | None = None
    category: RequestCategory = RequestCategory.NEW_BOOKING
    extraction: dict[str, Any] = Field(default_factory=dict)
    min_confidence: Decimal | None = Field(default=None, ge=0, le=1)
    model: str | None = None
    # The column is a PostgreSQL integer: larger values were a 500 (found by Schemathesis).
    latency_ms: int | None = Field(default=None, ge=0, le=PG_INT_MAX)


class RequestOut(ORM):
    id: uuid.UUID
    camp_code: str | None
    category: RequestCategory
    # True when the model gave no category and no reviewer chose one: ``category`` then holds
    # the column's placeholder and validation is refused until the reviewer chooses.
    category_missing: bool = False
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


class ErrorOut(BaseModel):
    """Every error answer: a message (``HTTPException``) or FastAPI's validation items (422)."""

    detail: str | list[dict[str, Any]]


# Documented on every /v1 operation (API contract test, Schemathesis): business rules answer
# with a message, request validation with FastAPI's items; both under ``detail``.
ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    400: {"model": ErrorOut, "description": "Malformed request (e.g. a body that is not JSON)"},
    401: {"model": ErrorOut, "description": "Missing or invalid credentials"},
    403: {"model": ErrorOut, "description": "Not allowed for this role or camp (recorded)"},
    404: {"model": ErrorOut, "description": "Not found"},
    409: {"model": ErrorOut, "description": "Conflict with the current state"},
    413: {"model": ErrorOut, "description": "Request body too large"},
    422: {"model": ErrorOut, "description": "Invalid request or rejected by a business rule"},
}


class ReviewIn(BaseModel):
    note: str | None = Field(default=None, max_length=2000)


class ValidateIn(ReviewIn):
    """Validation, optionally with the category the reviewer chose. Category is advisory in
    the screen: prefilled when the model gave one, otherwise the reviewer must choose."""

    category: RequestCategory | None = None


class CorrectionIn(BaseModel):
    """Corrected field values (extraction field names); the model's values are kept too."""

    fields: dict[str, Any] = Field(min_length=1)
    note: str = Field(min_length=3, max_length=2000)


class ClearanceIn(BaseModel):
    # Findings with clear_requires_reason (R015) need at least MIN_CLEAR_REASON characters,
    # checked in the router.
    reason: str = Field(default="", max_length=2000)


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


# ---------------------------------------------------------------- purchasing (ADR 021)
class DietCountOut(BaseModel):
    """One fixed weekly cell: anonymous, banded below 3 guests, no person, no stay."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "camp_code": "KOP",
                    "diet_code": "halal",
                    "week": "2027-W11",
                    "week_start": "2027-03-15",
                    "week_end": "2027-03-21",
                    "guests": "3",
                    "guest_nights": 12,
                    "order_for_guests": 3,
                    "lead_time_days": 14,
                    "lead_time_is_assumption": True,
                },
                {
                    "camp_code": "KOP",
                    "diet_code": "kosher",
                    "week": "2027-W11",
                    "week_start": "2027-03-15",
                    "week_end": "2027-03-21",
                    "guests": "1-2",
                    "guest_nights": None,
                    "order_for_guests": 2,
                    "lead_time_days": 21,
                    "lead_time_is_assumption": True,
                },
            ]
        }
    )

    camp_code: str
    diet_code: DietCode
    week: str = Field(description="ISO week, e.g. 2027-W11")
    week_start: date
    week_end: date
    guests: str = Field(description='Exact count, or "1-2" below 3 guests (k-anonymity)')
    guest_nights: int | None = Field(description="Hidden (null) below 3 guests")
    order_for_guests: int
    lead_time_days: int | None = Field(
        default=None, description="Order lead time for certified products (halal, kosher)"
    )
    lead_time_is_assumption: bool | None = None


class LeadTimeOut(BaseModel):
    camp_code: str | None = Field(description="null: the default for every camp")
    diet_code: DietCode
    lead_days: int
    is_assumption: bool
    note: str | None
    updated_by: str


class LeadTimeIn(BaseModel):
    camp_code: str | None = Field(default=None, description="null sets the default")
    diet_code: DietCode
    lead_days: int = Field(ge=1, le=365)
    note: str | None = Field(default=None, max_length=500)
