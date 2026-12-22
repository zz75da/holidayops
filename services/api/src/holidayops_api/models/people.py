"""Clients, travellers and their health data (isolated table, see docs/permissions.md)."""

import uuid
from datetime import date

from sqlalchemy import Boolean, Date, ForeignKey, SmallInteger, String, Text, false
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from holidayops_api.models.base import Base, Timestamps, UUIDPk
from holidayops_api.models.reference import str_enum
from holidayops_core.domain.enums import (
    DietCode,
    DietStrictness,
    HealthClass,
    HealthKind,
    Severity,
)


class Client(UUIDPk, Timestamps, Base):
    __tablename__ = "client"

    full_name: Mapped[str] = mapped_column(String(160))
    email: Mapped[str | None] = mapped_column(String(254), index=True)
    phone: Mapped[str | None] = mapped_column(String(40))
    country: Mapped[str | None] = mapped_column(String(2))  # ISO 3166-1 alpha-2
    crm_external_id: Mapped[str | None] = mapped_column(String(64))


class Traveller(UUIDPk, Timestamps, Base):
    __tablename__ = "traveller"

    client_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ops.client.id"), index=True)
    full_name: Mapped[str] = mapped_column(String(160))
    birth_date: Mapped[date | None] = mapped_column(Date)
    age_years: Mapped[int | None] = mapped_column(SmallInteger)  # age stated at travel time

    client: Mapped[Client] = relationship()
    health_items: Mapped[list["TravellerHealth"]] = relationship(back_populates="traveller")


class TravellerHealth(UUIDPk, Timestamps, Base):
    """Health data. No SELECT grant for the back-office DB role; API reads are audited."""

    __tablename__ = "traveller_health"

    traveller_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ops.traveller.id"), index=True)
    kind: Mapped[HealthKind] = mapped_column(str_enum(HealthKind, "health_kind"))
    label: Mapped[str] = mapped_column(String(120))  # allergen or requirement, e.g. "peanut"
    severity: Mapped[Severity] = mapped_column(str_enum(Severity, "severity"))
    notes: Mapped[str | None] = mapped_column(Text)
    source_request_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("ops.request.id"))
    # Derived by the deterministic enrichment (ADR 021); health data like the rest of the row.
    # Diet codes reveal belief for halal/kosher (GDPR art. 9): the requirement, never a religion.
    normalized_class: Mapped[HealthClass | None] = mapped_column(
        str_enum(HealthClass, "health_class")
    )
    allergen_codes: Mapped[list[str]] = mapped_column(
        ARRAY(String(32)), default=list, server_default="{}"
    )
    cross_contamination: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false()
    )
    anaphylaxis_risk: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    diet_code: Mapped[DietCode | None] = mapped_column(str_enum(DietCode, "diet_code"))
    diet_strictness: Mapped[DietStrictness | None] = mapped_column(
        str_enum(DietStrictness, "diet_strictness")
    )
    taxonomy_version: Mapped[str | None] = mapped_column(String(20))

    traveller: Mapped[Traveller] = relationship(back_populates="health_items")
