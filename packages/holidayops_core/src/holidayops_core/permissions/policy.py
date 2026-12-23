"""Permission decisions. Pure functions: callers pass the principal and the facts."""

from datetime import date

from holidayops_core.auth.principal import Principal, PrincipalKind
from holidayops_core.domain.enums import Department, Role
from holidayops_core.permissions.actions import Action, HealthAccess, HealthView, Scope
from holidayops_core.permissions.matrix import (
    HEALTH_MATRIX,
    HEALTH_WINDOW_BEFORE_ARRIVAL,
    MATRIX,
    Grant,
    HealthGrant,
)


def _role(principal: Principal) -> Role:
    if principal.role is None:  # unreachable: Principal validation guarantees it
        raise ValueError("user principal without a role")
    return principal.role


def _health_grant(principal: Principal) -> HealthGrant | None:
    """The role's health grant; None for service accounts and NONE access."""
    if principal.kind is PrincipalKind.SERVICE:
        return None
    grant = HEALTH_MATRIX[_role(principal)]
    return None if grant.access is HealthAccess.NONE else grant


def grant_for(principal: Principal, action: Action) -> Grant | None:
    """Return the grant for this action, or None when the action is denied."""
    if principal.kind is PrincipalKind.SERVICE:
        return Grant(Scope.ALL) if action in principal.scopes else None
    return MATRIX[_role(principal)].get(action)


def can(principal: Principal, action: Action) -> bool:
    """Whether the principal may perform the action on at least some data."""
    return grant_for(principal, action) is not None


def is_allowed(
    principal: Principal,
    action: Action,
    *,
    camp: str | None,
    department: Department | None = None,
) -> bool:
    """Whether the principal may perform the action on an object of this camp/department.

    An object with no camp (e.g. an email whose destination is not known yet) is only
    reachable through an all-camps grant.
    """
    grant = grant_for(principal, action)
    if grant is None:
        return False
    if (
        department is not None
        and grant.departments is not None
        and department not in grant.departments
    ):
        return False
    if grant.scope is Scope.ALL:
        return True
    return camp is not None and camp in principal.camps


def visible_camps(principal: Principal, action: Action) -> frozenset[str] | None:
    """Camps whose data the principal may see for this action.

    None means "all camps"; an empty set means nothing.
    """
    grant = grant_for(principal, action)
    if grant is None:
        return frozenset()
    return None if grant.scope is Scope.ALL else principal.camps


def visible_departments(principal: Principal, action: Action) -> frozenset[Department] | None:
    """Departments the principal may see for a task action. None means all."""
    grant = grant_for(principal, action)
    if grant is None:
        return frozenset()
    return grant.departments


def health_window_open(*, stay_start: date, stay_end: date, today: date) -> bool:
    """F&B window: from 7 days before arrival until the departure day, inclusive."""
    return stay_start - HEALTH_WINDOW_BEFORE_ARRIVAL <= today <= stay_end


def request_health_view(principal: Principal, *, camp: str | None) -> HealthView:
    """What the principal may see of the health part of a request (and of the raw email,
    which contains it).

    A request has no confirmed stay yet, so time-bound access (F&B) resolves to FLAG.
    A request without a camp is only fully readable through an all-camps grant.
    """
    health = _health_grant(principal)
    if health is None:
        return HealthView.NONE
    in_scope = health.scope is Scope.ALL or (camp is not None and camp in principal.camps)
    if not in_scope:
        return HealthView.NONE
    return HealthView.FULL if health.access is HealthAccess.FULL else HealthView.FLAG


def health_view(
    principal: Principal,
    *,
    camp: str,
    stay_start: date,
    stay_end: date,
    today: date,
) -> HealthView:
    """Resolve what the principal may see of a guest's health data for one stay."""
    health = _health_grant(principal)
    if health is None or (health.scope is Scope.OWN_CAMPS and camp not in principal.camps):
        return HealthView.NONE
    if health.access is HealthAccess.FULL:
        return HealthView.FULL
    window = health_window_open(stay_start=stay_start, stay_end=stay_end, today=today)
    if health.access is HealthAccess.TIME_BOUND and window:
        return HealthView.FULL
    return HealthView.FLAG
