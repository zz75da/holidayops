"""Retention job (ADR 022): purge N days after departure, idempotent, audited, aggregates kept."""

from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from holidayops_api import cli
from holidayops_api.config import get_settings
from holidayops_api.models import (
    DietaryAggregate,
    InboundEmail,
    Request,
    RequestHealth,
    ServiceTask,
    ServiceTaskHealth,
    TravellerHealth,
)
from holidayops_api.retention import ACTION, PURGED_BODY, purge_health
from holidayops_core.domain.enums import (
    Department,
    DietCode,
    RequestCategory,
    RequestStatus,
    TaskPriority,
    TaskStatus,
)
from tests.support.factories import Guest, camp, stay
from tests.support.queries import audit_events
from tests.support.testdb import TestDatabase

CAMP = "SWP"
START, END = date(2031, 7, 1), date(2031, 7, 4)  # 3 nights; departure 4 July
DUE = END + timedelta(days=30)  # first day the data may be purged with N = 30


def _purge(db: Session, today: date, dry_run: bool = False) -> set[str]:
    return set(purge_health(db, today=today, retention_days=30, dry_run=dry_run).entities)


def _request(db: Session, check_out: date, with_health: bool = True) -> Request:
    email = InboundEmail(
        message_id=f"<retention-{check_out}-{with_health}-{datetime.now().timestamp()}@test>",
        from_address="guest@example.test",
        subject="Booking",
        body_text="Swan Park Resort in July, 2 adults. My son has a severe peanut allergy.",
        received_at=datetime(2031, 5, 1, 9, 0),
    )
    req = Request(
        email=email,
        category=RequestCategory.NEW_BOOKING,
        status=RequestStatus.NEEDS_REVIEW,
        extraction={"fields": {"check_out": {"value": check_out.isoformat()}}},
    )
    db.add(req)
    db.flush()
    if with_health:
        db.add(RequestHealth(request_id=req.id, items=[{"kind": "allergy", "label": "peanut"}]))
    db.flush()
    return req


def test_travellers_are_purged_n_days_after_departure_not_before(db: Session) -> None:
    _, [guest] = stay(db, CAMP, START, END, [Guest(DietCode.HALAL, ("EU-5",))])
    key = f"traveller:{guest.id}"
    assert key not in _purge(db, DUE - timedelta(days=1))
    assert db.scalars(select(TravellerHealth).where(TravellerHealth.traveller_id == guest.id)).all()

    assert key in _purge(db, DUE)
    left = db.scalars(select(TravellerHealth).where(TravellerHealth.traveller_id == guest.id))
    assert left.all() == []


def test_anonymous_aggregates_are_kept_and_the_job_is_idempotent(db: Session) -> None:
    stay(db, CAMP, START, END, [Guest(DietCode.HALAL, ("EU-5", "US-peanuts"))] * 2)
    _purge(db, DUE)
    swp = camp(db, CAMP)
    rows = db.scalars(
        select(DietaryAggregate)
        .where(DietaryAggregate.camp_id == swp.id, DietaryAggregate.night >= START)
        .order_by(DietaryAggregate.night, DietaryAggregate.code)
    ).all()
    cells = [(r.night.day, r.code_kind, r.code, r.guests) for r in rows]
    assert cells == [
        (day, kind, code, 2)
        for day in (1, 2, 3)
        for kind, code in (("allergen", "EU-5"), ("diet", "halal"))
    ]  # EU codes only, no person, no stay; the departure day has no night
    assert set(DietaryAggregate.__table__.columns.keys()) == {
        "camp_id",
        "night",
        "code_kind",
        "code",
        "guests",
    }
    events = len(audit_events(db, ACTION))
    assert _purge(db, DUE + timedelta(days=5)).isdisjoint(_purge(db, DUE))  # nothing new
    assert len(audit_events(db, ACTION)) == events
    again = db.scalars(select(DietaryAggregate).where(DietaryAggregate.camp_id == swp.id))
    assert sum(r.guests for r in again if r.night >= START) == 12  # unchanged


def test_request_health_and_email_body_are_purged(db: Session) -> None:
    req = _request(db, END)
    without = _request(db, END, with_health=False)
    assert f"request:{req.id}" in _purge(db, DUE)
    db.refresh(req)
    assert db.get(RequestHealth, req.id) is None
    assert req.health_purged_at is not None
    email = db.get(InboundEmail, req.email_id)
    assert email is not None and email.body_text == PURGED_BODY and email.purged_at is not None
    untouched = db.get(InboundEmail, without.email_id)
    assert untouched is not None and untouched.purged_at is None  # no health: body kept
    [event] = [e for e in audit_events(db, ACTION) if e.entity_id == str(req.id)]
    assert event.payload == {"health_items": 1, "email_body_purged": True}
    assert "peanut" not in str(event.payload)


def test_task_notes_are_purged_but_the_task_stays(db: Session) -> None:
    dossier, _ = stay(db, CAMP, START, END, [Guest()])
    task = ServiceTask(
        camp_id=camp(db, CAMP).id,
        dossier_id=dossier.id,
        department=Department.FNB,
        title="Dietary protocol before arrival",
        priority=TaskPriority.CRITICAL,
        status=TaskStatus.DONE,
        contains_health_ref=True,
    )
    db.add(task)
    db.flush()
    db.add(
        ServiceTaskHealth(task_id=task.id, notes=["EU allergens: EU-5", "anaphylaxis risk: yes"])
    )
    db.flush()
    assert f"task:{task.id}" in _purge(db, DUE)
    assert db.get(ServiceTaskHealth, task.id) is None
    assert db.get(ServiceTask, task.id) is not None


def test_a_later_stay_keeps_the_data(db: Session) -> None:
    _, [guest] = stay(db, CAMP, START, END, [Guest(DietCode.VEGAN)])
    later, _ = stay(db, CAMP, date(2031, 12, 1), date(2031, 12, 5), [])
    from holidayops_api.models import dossier_traveller

    db.execute(dossier_traveller.insert().values(dossier_id=later.id, traveller_id=guest.id))
    db.flush()
    assert f"traveller:{guest.id}" not in _purge(db, DUE)


def test_dry_run_changes_nothing(db: Session) -> None:
    _, [guest] = stay(db, CAMP, START, END, [Guest(DietCode.KOSHER)])
    events = len(audit_events(db, ACTION))
    assert f"traveller:{guest.id}" in _purge(db, DUE, dry_run=True)
    assert db.scalars(select(TravellerHealth).where(TravellerHealth.traveller_id == guest.id)).all()
    assert len(audit_events(db, ACTION)) == events


def test_retention_days_must_be_positive(db: Session) -> None:
    with pytest.raises(ValueError, match="retention_days"):
        purge_health(db, today=DUE, retention_days=0)


@pytest.fixture
def cli_env(test_database: TestDatabase, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", test_database.api_url)
    monkeypatch.setenv("HEALTH_RETENTION_DAYS", "30")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.mark.usefixtures("cli_env")
def test_cli_dry_run_prints_counts_only(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["purge-health", "--dry-run", "--today", "2000-01-01"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("would purge (departure on or before 1999-12-02)")
    assert "peanut" not in out
