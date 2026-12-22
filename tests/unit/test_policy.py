"""Unit tests of the permission policy (no database)."""

from datetime import date, timedelta

import pytest

from holidayops_core.auth.principal import Principal
from holidayops_core.domain.enums import Department, Role
from holidayops_core.permissions.actions import Action, HealthView
from holidayops_core.permissions.matrix import HEALTH_MATRIX, MATRIX
from holidayops_core.permissions.policy import (
    can,
    health_view,
    health_window_open,
    is_allowed,
    request_health_view,
    visible_camps,
    visible_departments,
)

TODAY = date(2027, 7, 10)


def user(role: Role, *camps: str) -> Principal:
    return Principal.user(subject=f"u.{role}", role=role, camps=set(camps))


def test_every_role_has_an_entry_in_both_matrices() -> None:
    assert set(MATRIX) == set(Role)
    assert set(HEALTH_MATRIX) == set(Role)


def test_admin_has_no_business_action() -> None:
    admin = user(Role.ADMIN)
    assert {a for a in Action if can(admin, a)} == {Action.USER_MANAGE, Action.AUDIT_VIEW}


@pytest.mark.parametrize(
    ("role", "camps", "camp", "expected"),
    [
        (Role.RESERVATIONS, (), "KOP", True),  # all camps
        (Role.FNB, ("KOP",), "KOP", True),
        (Role.FNB, ("KOP",), "CRT", False),  # other camp
        (Role.FNB, ("KOP",), None, False),  # unassigned object needs an all-camps grant
        (Role.RESERVATIONS, (), None, True),
        (Role.FINANCE, (), "KOP", False),  # finance never sees requests
        (Role.PURCHASING, ("KOP",), "KOP", False),
    ],
)
def test_request_view_scope(
    role: Role, camps: tuple[str, ...], camp: str | None, expected: bool
) -> None:
    assert is_allowed(user(role, *camps), Action.REQUEST_VIEW, camp=camp) is expected


def test_finance_reads_rates_but_never_approves_them() -> None:
    """Phase 1 review: Finance checks invoices against contracts; only Purchasing approves."""
    finance = user(Role.FINANCE)
    assert is_allowed(finance, Action.RATE_VIEW, camp="KOP")
    assert visible_camps(finance, Action.RATE_VIEW) is None  # all camps
    assert not can(finance, Action.RATE_APPROVE)
    approvers = {r for r in Role if can(user(r, "KOP"), Action.RATE_APPROVE)}
    assert approvers == {Role.PURCHASING}


def test_department_restriction_on_tasks() -> None:
    hk = user(Role.HOUSEKEEPING, "KOP")
    assert is_allowed(hk, Action.TASK_UPDATE, camp="KOP", department=Department.HOUSEKEEPING)
    assert not is_allowed(hk, Action.TASK_UPDATE, camp="KOP", department=Department.FNB)
    manager = user(Role.CAMP_MANAGER, "KOP")
    assert is_allowed(manager, Action.TASK_UPDATE, camp="KOP", department=Department.FNB)
    assert visible_departments(hk, Action.TASK_VIEW) == frozenset({Department.HOUSEKEEPING})
    assert visible_departments(manager, Action.TASK_VIEW) is None
    assert visible_departments(user(Role.ADMIN), Action.TASK_VIEW) == frozenset()


def test_visible_camps() -> None:
    assert visible_camps(user(Role.RESERVATIONS), Action.REQUEST_VIEW) is None
    assert visible_camps(user(Role.FNB, "KOP"), Action.REQUEST_VIEW) == frozenset({"KOP"})
    assert visible_camps(user(Role.FINANCE), Action.REQUEST_VIEW) == frozenset()


def test_service_account_scopes() -> None:
    worker = Principal.service("service:worker", {Action.REQUEST_CREATE})
    assert can(worker, Action.REQUEST_CREATE)
    assert is_allowed(worker, Action.REQUEST_CREATE, camp="KOP")
    assert not can(worker, Action.REQUEST_VIEW)
    assert (
        health_view(worker, camp="KOP", stay_start=TODAY, stay_end=TODAY, today=TODAY)
        is HealthView.NONE
    )
    assert request_health_view(worker, camp="KOP") is HealthView.NONE


@pytest.mark.parametrize(
    ("offset_days", "expected"),
    [(-8, False), (-7, True), (0, True), (3, True), (4, True), (5, False)],
)
def test_health_window(offset_days: int, expected: bool) -> None:
    """Stay from TODAY to TODAY+4 (check-out). Window: TODAY-7 .. TODAY+4 inclusive."""
    stay_start, stay_end = TODAY, TODAY + timedelta(days=4)
    today = TODAY + timedelta(days=offset_days)
    assert health_window_open(stay_start=stay_start, stay_end=stay_end, today=today) is expected


@pytest.mark.parametrize(
    ("role", "camps", "days_before_arrival", "expected"),
    [
        (Role.RESERVATIONS, (), 60, HealthView.FULL),
        (Role.CAMP_MANAGER, ("KOP",), 60, HealthView.FULL),
        (Role.CAMP_MANAGER, ("CRT",), 0, HealthView.NONE),  # other camp
        (Role.FNB, ("KOP",), 7, HealthView.FULL),  # window open
        (Role.FNB, ("KOP",), 8, HealthView.FLAG),  # too early: flag only
        (Role.FNB, ("CRT",), 0, HealthView.NONE),
        (Role.HOUSEKEEPING, ("KOP",), 0, HealthView.FLAG),
        (Role.ACTIVITIES, ("KOP",), 0, HealthView.FLAG),
        (Role.GUEST_RELATIONS, (), 0, HealthView.NONE),
        (Role.FINANCE, (), 0, HealthView.NONE),
        (Role.PURCHASING, ("KOP",), 0, HealthView.NONE),
        (Role.ADMIN, (), 0, HealthView.NONE),
    ],
)
def test_health_view(
    role: Role, camps: tuple[str, ...], days_before_arrival: int, expected: HealthView
) -> None:
    arrival = TODAY + timedelta(days=days_before_arrival)
    view = health_view(
        user(role, *camps),
        camp="KOP",
        stay_start=arrival,
        stay_end=arrival + timedelta(days=3),
        today=TODAY,
    )
    assert view is expected


@pytest.mark.parametrize(
    ("role", "camps", "camp", "expected"),
    [
        (Role.RESERVATIONS, (), None, HealthView.FULL),
        (Role.CAMP_MANAGER, ("KOP",), "KOP", HealthView.FULL),
        (Role.CAMP_MANAGER, ("KOP",), None, HealthView.NONE),
        (Role.FNB, ("KOP",), "KOP", HealthView.FLAG),  # no stay yet: flag only
        (Role.HOUSEKEEPING, ("KOP",), "KOP", HealthView.FLAG),
        (Role.HOUSEKEEPING, ("KOP",), "CRT", HealthView.NONE),
        (Role.GUEST_RELATIONS, (), "KOP", HealthView.NONE),
        (Role.ADMIN, (), "KOP", HealthView.NONE),
    ],
)
def test_request_health_view(
    role: Role, camps: tuple[str, ...], camp: str | None, expected: HealthView
) -> None:
    assert request_health_view(user(role, *camps), camp=camp) is expected


def test_principal_validation() -> None:
    with pytest.raises(ValueError, match="needs a role"):
        Principal(subject="x", kind="user")
    with pytest.raises(ValueError, match="scopes, not a role"):
        Principal(subject="x", kind="service", role=Role.ADMIN)
