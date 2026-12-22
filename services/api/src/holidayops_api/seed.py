"""Synthetic seed data for the fictional "Southern Cross Collection".

All names are invented. Notification domains use the reserved `.test` TLD.
Demo dossiers are dated relative to `today`, so the F&B health window (arrival - 7 days)
is open for one of them and closed for another whenever the demo runs.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from holidayops_api.models import (
    Activity,
    Camp,
    CampClosure,
    Client,
    Dossier,
    DossierSegment,
    InboundEmail,
    Request,
    RequestHealth,
    RoomType,
    SalesChannel,
    Season,
    ServiceTask,
    Traveller,
    TravellerHealth,
)
from holidayops_api.models.operations import dossier_ref_seq
from holidayops_core.domain.enums import (
    CampStatus,
    ChannelKind,
    Department,
    DossierStatus,
    HealthKind,
    RequestCategory,
    RequestStatus,
    SeasonKind,
    SegmentKind,
    Severity,
    TaskPriority,
    TaskStatus,
)

SEED_YEARS = (2026, 2027, 2028)


@dataclass(frozen=True)
class CampSpec:
    code: str
    name: str
    region: str
    status: CampStatus
    # Yearly closure as ((month, day), (month, day)), inclusive.
    closure: tuple[tuple[int, int], tuple[int, int]] | None
    lodge: bool
    activities: tuple[tuple[str, str, int, int | None], ...]


_GAME_DRIVE = ("game_drive", "Shared wildlife tour", 0, None)
_BALLOON = ("balloon", "Sunrise hot-air balloon flight", 7, 16)
_WALKING = ("walking", "Guided bushwalk", 16, 6)
_NIGHT = ("night_drive", "Night wildlife tour", 12, 7)

CAMPS: tuple[CampSpec, ...] = (
    CampSpec(
        "KOP",
        "Southern Cross Kookaburra Point Resort",
        "New South Wales",
        CampStatus.OPEN,
        None,
        False,
        (_GAME_DRIVE, _BALLOON, _WALKING),
    ),
    CampSpec(
        "MIG",
        "Southern Cross Mirrabook Gorge Resort",
        "New South Wales",
        CampStatus.SEASONAL,
        ((4, 1), (11, 30)),
        False,
        (_GAME_DRIVE, _BALLOON),
    ),
    CampSpec(
        "BAO",
        "Southern Cross Boab Resort",
        "Western Australia",
        CampStatus.OPEN,
        None,
        False,
        (_GAME_DRIVE, _WALKING, _NIGHT),
    ),
    CampSpec(
        "SWP",
        "Southern Cross Swan Park Resort",
        "Western Australia",
        CampStatus.SEASONAL,
        ((4, 1), (5, 31)),
        False,
        (_GAME_DRIVE, _NIGHT, _BALLOON),
    ),
    CampSpec(
        "CRT",
        "Southern Cross Crater Lakes Resort",
        "Queensland",
        CampStatus.OPEN,
        None,
        True,
        (
            _GAME_DRIVE,
            ("crater_descent", "Crater lake full-day walk", 0, None),
            ("village_visit", "Local town market visit", 0, 12),
        ),
    ),
    CampSpec(
        "RIV",
        "Southern Cross Riverina Resort",
        "Murray River",
        CampStatus.SEASONAL,
        ((3, 15), (5, 31)),
        False,
        (_GAME_DRIVE, _BALLOON, ("crossing", "Riverboat cruise", 0, None)),
    ),
)

# (code, name, max_adults, max_children, max_occupancy, cot_allowed, inventory)
TENT_TYPES = (
    ("DBL", "Classic cabin (double/twin)", 2, 1, 3, True, 8),
    ("FAM", "Family cabin (two bedrooms)", 2, 3, 5, True, 2),
    ("STE", "Honeymoon suite", 2, 0, 2, False, 1),
)
LODGE_TYPES = (
    ("DBL", "Lake-view room (double/twin)", 2, 1, 3, True, 20),
    ("FAM", "Family cottage", 2, 3, 5, True, 4),
    ("STE", "Lakeside suite", 2, 0, 2, False, 2),
)

CHANNELS = (
    ("DIRECT", "Direct booking", ChannelKind.DIRECT, Decimal("0"), False),
    ("AGENT", "Travel agent (rack rate minus commission)", ChannelKind.AGENT, Decimal("20"), False),
    ("DMC", "Destination management company (net rate)", ChannelKind.DMC, Decimal("0"), True),
    ("PROMO", "Promotional offer", ChannelKind.PROMOTION, Decimal("0"), False),
)


def _seasons(year: int) -> list[tuple[str, SeasonKind, date, date]]:
    return [
        ("Late summer", SeasonKind.MID, date(year, 1, 6), date(year, 3, 31)),
        ("Autumn", SeasonKind.LOW, date(year, 4, 1), date(year, 5, 31)),
        ("Early winter", SeasonKind.MID, date(year, 6, 1), date(year, 6, 30)),
        ("Dry season", SeasonKind.HIGH, date(year, 7, 1), date(year, 10, 31)),
        ("Spring", SeasonKind.MID, date(year, 11, 1), date(year, 12, 19)),
        ("Festive", SeasonKind.PEAK, date(year, 12, 20), date(year + 1, 1, 5)),
    ]


def seed_reference(session: Session) -> bool:
    """Insert camps, rooms, seasons, closures, activities and channels. Idempotent."""
    if session.scalar(select(func.count(Camp.id))):
        return False
    for spec in CAMPS:
        camp = Camp(
            code=spec.code,
            name=spec.name,
            region=spec.region,
            status=spec.status,
            notification_domain=f"{spec.code.lower()}.southern-cross-collection.test",
        )
        session.add(camp)
        session.flush()
        for code, name, adults, children, occ, cot, inv in (
            LODGE_TYPES if spec.lodge else TENT_TYPES
        ):
            session.add(
                RoomType(
                    camp_id=camp.id,
                    code=code,
                    name=name,
                    max_adults=adults,
                    max_children=children,
                    max_occupancy=occ,
                    cot_allowed=cot,
                    inventory=inv,
                )
            )
        for a_code, a_name, min_age, max_pax in spec.activities:
            session.add(
                Activity(
                    camp_id=camp.id, code=a_code, name=a_name, min_age=min_age, max_pax=max_pax
                )
            )
        for year in SEED_YEARS:
            for s_name, kind, start, end in _seasons(year):
                session.add(
                    Season(camp_id=camp.id, name=s_name, kind=kind, start_date=start, end_date=end)
                )
            if spec.closure:
                (m1, d1), (m2, d2) = spec.closure
                session.add(
                    CampClosure(
                        camp_id=camp.id,
                        start_date=date(year, m1, d1),
                        end_date=date(year, m2, d2),
                        reason="Seasonal closure",
                    )
                )
    for code, name, channel_kind, commission, is_net in CHANNELS:
        session.add(
            SalesChannel(
                code=code,
                name=name,
                kind=channel_kind,
                commission_pct=commission,
                is_net=is_net,
            )
        )
    session.flush()
    return True


def _camp(session: Session, code: str) -> Camp:
    return session.scalars(select(Camp).where(Camp.code == code)).one()


def _channel(session: Session, code: str) -> SalesChannel:
    return session.scalars(select(SalesChannel).where(SalesChannel.code == code)).one()


def _dossier(
    session: Session,
    *,
    client: Client,
    travellers: list[Traveller],
    channel: str,
    stays: list[tuple[str, date, date]],
    status: DossierStatus = DossierStatus.CONFIRMED,
) -> Dossier:
    seq = session.execute(dossier_ref_seq.next_value()).scalar_one()
    adults = sum(1 for t in travellers if t.age_years is None or t.age_years >= 18)
    children = len(travellers) - adults
    dossier = Dossier(
        reference=f"SO-{stays[0][1].year}-{seq:05d}",
        client=client,
        channel=_channel(session, channel),
        status=status,
        travel_start=min(s[1] for s in stays),
        travel_end=max(s[2] for s in stays),
        adults=adults,
        children=children,
        created_by="seed",
        travellers=travellers,
        segments=[
            DossierSegment(
                kind=SegmentKind.STAY,
                camp=_camp(session, code),
                start_date=start,
                end_date=end,
                pax_adults=adults,
                pax_children=children,
            )
            for code, start, end in stays
        ],
    )
    session.add(dossier)
    session.flush()
    return dossier


def seed_demo(session: Session, today: date) -> bool:
    """Insert demo dossiers, health data, tasks and requests. Idempotent."""
    if session.scalar(select(func.count(Dossier.id))):
        return False
    d = timedelta

    # 1. Family stay in 3 days at KOP: F&B health window open.
    hartmann = Client(full_name="Lena Hartmann", email="lena.hartmann@example.org", country="DE")
    h_travellers = [
        Traveller(client=hartmann, full_name="Lena Hartmann", age_years=38),
        Traveller(client=hartmann, full_name="Jonas Hartmann", age_years=40),
        Traveller(client=hartmann, full_name="Mia Hartmann", age_years=4),
        Traveller(client=hartmann, full_name="Paul Hartmann", age_years=1),
    ]
    family = _dossier(
        session,
        client=hartmann,
        travellers=h_travellers,
        channel="DIRECT",
        stays=[("KOP", today + d(3), today + d(7))],
    )
    session.add(
        TravellerHealth(
            traveller=h_travellers[2],
            kind=HealthKind.ALLERGY,
            label="peanut",
            severity=Severity.ANAPHYLACTIC,
            notes="Carries an adrenaline auto-injector.",
        )
    )
    kop = _camp(session, "KOP")
    session.add_all(
        [
            ServiceTask(
                camp=kop,
                dossier_id=family.id,
                department=Department.FNB,
                title=f"{family.reference}: allergy protocol before arrival",
                priority=TaskPriority.CRITICAL,
                status=TaskStatus.TODO,
                contains_health_ref=True,
                due_date=today + d(2),
            ),
            ServiceTask(
                camp=kop,
                dossier_id=family.id,
                department=Department.HOUSEKEEPING,
                title=f"{family.reference}: install baby cot in family cabin",
                priority=TaskPriority.NORMAL,
                status=TaskStatus.TODO,
                due_date=today + d(3),
            ),
            ServiceTask(
                camp=kop,
                dossier_id=family.id,
                department=Department.ACTIVITIES,
                title=f"{family.reference}: balloon request, check minimum age",
                priority=TaskPriority.HIGH,
                status=TaskStatus.TODO,
                due_date=today + d(1),
            ),
        ]
    )

    # 2. Couple at CRT in two months: F&B window closed (flag only).
    okafor = Client(full_name="Grace Okafor", email="grace.okafor@example.net", country="GB")
    o_travellers = [
        Traveller(client=okafor, full_name="Grace Okafor", age_years=34),
        Traveller(client=okafor, full_name="Daniel Okafor", age_years=36),
    ]
    couple = _dossier(
        session,
        client=okafor,
        travellers=o_travellers,
        channel="AGENT",
        stays=[("CRT", today + d(60), today + d(63))],
    )
    session.add(
        TravellerHealth(
            traveller=o_travellers[0],
            kind=HealthKind.INTOLERANCE,
            label="gluten",
            severity=Severity.MODERATE,
            notes=None,
        )
    )
    session.add(
        ServiceTask(
            camp=_camp(session, "CRT"),
            dossier_id=couple.id,
            department=Department.FNB,
            title=f"{couple.reference}: dietary requirement to prepare",
            priority=TaskPriority.NORMAL,
            status=TaskStatus.TODO,
            contains_health_ref=True,
            due_date=today + d(55),
        )
    )

    # 3. Group across BAO and RIV through a DMC.
    rossi = Client(full_name="Marco Rossi", email="m.rossi@example.com", country="IT")
    r_travellers = [
        Traveller(client=rossi, full_name=n, age_years=a)
        for n, a in (
            ("Marco Rossi", 52),
            ("Giulia Rossi", 49),
            ("Luca Bianchi", 55),
            ("Sara Bianchi", 51),
        )
    ]
    group = _dossier(
        session,
        client=rossi,
        travellers=r_travellers,
        channel="DMC",
        stays=[("BAO", today + d(20), today + d(23)), ("RIV", today + d(23), today + d(27))],
    )
    session.add(
        TravellerHealth(
            traveller=r_travellers[1],
            kind=HealthKind.DIETARY_PREFERENCE,
            label="vegetarian",
            severity=Severity.MILD,
            notes=None,
        )
    )
    session.add(
        ServiceTask(
            camp=_camp(session, "RIV"),
            dossier_id=group.id,
            department=Department.LOGISTICS,
            title=f"{group.reference}: road transfer BAO to airstrip",
            priority=TaskPriority.NORMAL,
            status=TaskStatus.TODO,
            due_date=today + d(23),
        )
    )
    session.add(
        ServiceTask(
            camp=_camp(session, "BAO"),
            dossier_id=group.id,
            department=Department.FINANCE,
            title=f"{group.reference}: DMC net-rate invoice",
            priority=TaskPriority.NORMAL,
            status=TaskStatus.IN_PROGRESS,
            due_date=today + d(10),
        )
    )

    # 4. Requests waiting for human validation (phase 2 replaces these with real emails).
    received = datetime.combine(today, datetime.min.time()).astimezone()
    req = Request(
        email=InboundEmail(
            message_id="<seed-0001@example.org>",
            from_address="anna.berg@example.org",
            subject="Family holiday in New South Wales",
            body_text=(
                "Hello, we are two adults and two children (6 and 9) and would like "
                "four nights at Kookaburra Point Resort. Our son is allergic to tree nuts."
            ),
            language="en",
            received_at=received,
        ),
        camp=kop,
        category=RequestCategory.NEW_BOOKING,
        status=RequestStatus.NEEDS_REVIEW,
        extraction={"adults": {"value": 2, "quote": "two adults", "confidence": 0.95}},
        min_confidence=Decimal("0.80"),
        model="seed",
    )
    session.add(req)
    session.flush()
    session.add(
        RequestHealth(
            request_id=req.id,
            items=[
                {
                    "kind": "allergy",
                    "label": "tree nuts",
                    "severity": "unknown",
                    "quote": "allergic to tree nuts",
                }
            ],
        )
    )
    session.add(
        Request(
            email=InboundEmail(
                message_id="<seed-0002@example.net>",
                from_address="p.dubois@example.net",
                subject="Question about my invoice",
                body_text="Bonjour, pourriez-vous m'envoyer la facture de notre séjour ?",
                language="fr",
                received_at=received,
            ),
            camp=None,
            category=RequestCategory.BILLING_QUESTION,
            status=RequestStatus.NEEDS_REVIEW,
            extraction={},
            model="seed",
        )
    )
    session.flush()
    return True
