"""Test data built through the test session (rolled back after each test)."""

import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from holidayops_api.models import (
    Camp,
    Client,
    Dossier,
    DossierSegment,
    SalesChannel,
    Traveller,
    TravellerHealth,
    dossier_traveller,
)
from holidayops_core.domain.enums import (
    DietCode,
    DossierStatus,
    HealthClass,
    HealthKind,
    SegmentKind,
    Severity,
)


@dataclass(frozen=True)
class Guest:
    diet: DietCode | None = None
    allergen_codes: tuple[str, ...] = ()


def camp(db: Session, code: str) -> Camp:
    found = db.scalar(select(Camp).where(Camp.code == code))
    assert found is not None
    return found


def stay(
    db: Session,
    camp_code: str,
    start: date,
    end: date,
    guests: list[Guest],
    *,
    status: DossierStatus = DossierStatus.CONFIRMED,
) -> tuple[Dossier, list[Traveller]]:
    """One dossier, one stay segment, one traveller per guest with its health items."""
    client = Client(full_name="Synthetic Client", email="synthetic@example.test")
    db.add(client)
    db.flush()
    channel = db.scalar(select(SalesChannel).where(SalesChannel.code == "DIRECT"))
    assert channel is not None
    dossier = Dossier(
        reference=f"T-{uuid.uuid4().hex[:12]}",
        client_id=client.id,
        channel_id=channel.id,
        status=status,
        travel_start=start,
        travel_end=end,
        adults=len(guests),
        children=0,
        created_by="test",
    )
    db.add(dossier)
    db.flush()
    db.add(
        DossierSegment(
            dossier_id=dossier.id,
            kind=SegmentKind.STAY,
            camp_id=camp(db, camp_code).id,
            start_date=start,
            end_date=end,
            pax_adults=len(guests),
            pax_children=0,
        )
    )
    travellers = []
    for i, guest in enumerate(guests):
        traveller = Traveller(client_id=client.id, full_name=f"Synthetic Guest {i}")
        db.add(traveller)
        db.flush()
        db.execute(
            dossier_traveller.insert().values(dossier_id=dossier.id, traveller_id=traveller.id)
        )
        if guest.diet is not None:
            db.add(
                TravellerHealth(
                    traveller_id=traveller.id,
                    kind=HealthKind.DIETARY_PREFERENCE,
                    label=guest.diet.value,
                    severity=Severity.UNKNOWN,
                    normalized_class=HealthClass.DIETARY_PREFERENCE,
                    diet_code=guest.diet,
                )
            )
        if guest.allergen_codes:
            db.add(
                TravellerHealth(
                    traveller_id=traveller.id,
                    kind=HealthKind.ALLERGY,
                    label="synthetic allergen",
                    severity=Severity.SEVERE,
                    normalized_class=HealthClass.FOOD_ALLERGY,
                    allergen_codes=list(guest.allergen_codes),
                )
            )
        travellers.append(traveller)
    db.flush()
    return dossier, travellers
