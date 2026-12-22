"""Reference data: camps, rooms, seasons, closures, activities, sales channels."""

import uuid
from datetime import date
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    Enum,
    ForeignKey,
    Numeric,
    SmallInteger,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from holidayops_api.models.base import Base, UUIDPk
from holidayops_core.domain.enums import CampStatus, ChannelKind, SeasonKind


def str_enum[E: StrEnum](enum_cls: type[E], name: str) -> Enum:
    """Store a StrEnum as VARCHAR + CHECK constraint (no native PG enum: easier migrations)."""
    return Enum(
        enum_cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=32,
        values_callable=lambda cls: [m.value for m in cls],
        validate_strings=True,
    )


class Camp(UUIDPk, Base):
    __tablename__ = "camp"

    code: Mapped[str] = mapped_column(String(8), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    # New South Wales, Western Australia, Queensland, Murray River
    region: Mapped[str] = mapped_column(String(60))
    status: Mapped[CampStatus] = mapped_column(str_enum(CampStatus, "camp_status"))
    notification_domain: Mapped[str] = mapped_column(String(120))  # fnb@<domain>, ...

    room_types: Mapped[list["RoomType"]] = relationship(back_populates="camp")
    activities: Mapped[list["Activity"]] = relationship(back_populates="camp")


class CampClosure(UUIDPk, Base):
    __tablename__ = "camp_closure"
    __table_args__ = (CheckConstraint("start_date <= end_date", name="dates_ordered"),)

    camp_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ops.camp.id"), index=True)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    reason: Mapped[str] = mapped_column(String(120))


class RoomType(UUIDPk, Base):
    __tablename__ = "room_type"
    __table_args__ = (
        UniqueConstraint("camp_id", "code"),
        CheckConstraint("max_occupancy >= 1", name="occupancy_positive"),
    )

    camp_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ops.camp.id"))
    code: Mapped[str] = mapped_column(String(16))
    name: Mapped[str] = mapped_column(String(120))
    max_adults: Mapped[int] = mapped_column(SmallInteger)
    max_children: Mapped[int] = mapped_column(SmallInteger)
    max_occupancy: Mapped[int] = mapped_column(SmallInteger)
    cot_allowed: Mapped[bool] = mapped_column(Boolean, default=False)
    inventory: Mapped[int] = mapped_column(SmallInteger)

    camp: Mapped[Camp] = relationship(back_populates="room_types")


class Season(UUIDPk, Base):
    __tablename__ = "season"
    __table_args__ = (CheckConstraint("start_date <= end_date", name="dates_ordered"),)

    camp_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ops.camp.id"), index=True)
    name: Mapped[str] = mapped_column(String(60))
    kind: Mapped[SeasonKind] = mapped_column(str_enum(SeasonKind, "season_kind"))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)


class Activity(UUIDPk, Base):
    __tablename__ = "activity"
    __table_args__ = (UniqueConstraint("camp_id", "code"),)

    camp_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ops.camp.id"))
    code: Mapped[str] = mapped_column(String(24))
    name: Mapped[str] = mapped_column(String(120))
    min_age: Mapped[int] = mapped_column(SmallInteger, default=0)
    max_pax: Mapped[int | None] = mapped_column(SmallInteger)

    camp: Mapped[Camp] = relationship(back_populates="activities")


class SalesChannel(UUIDPk, Base):
    __tablename__ = "sales_channel"
    __table_args__ = (
        CheckConstraint("commission_pct >= 0 AND commission_pct < 100", name="commission_range"),
    )

    code: Mapped[str] = mapped_column(String(16), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[ChannelKind] = mapped_column(str_enum(ChannelKind, "channel_kind"))
    commission_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0"))
    is_net: Mapped[bool] = mapped_column(Boolean, default=False)
