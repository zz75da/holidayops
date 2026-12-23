"""Django side of the permission matrix (same code as the API: holidayops_core)."""

from collections.abc import Callable
from functools import wraps
from typing import Any, cast

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q, QuerySet
from django.http import HttpRequest, HttpResponse

from holidayops_bo.accounts.models import User
from holidayops_core.auth.principal import Principal
from holidayops_core.permissions.actions import Action
from holidayops_core.permissions.policy import can, visible_camps, visible_departments

View = Callable[..., HttpResponse]


def principal_of(request: HttpRequest) -> Principal:
    return cast(User, request.user).principal


def require_action(action: Action) -> Callable[[View], View]:
    """Login required + the user's role must hold some grant for `action`."""

    def decorator(view: View) -> View:
        @login_required
        @wraps(view)
        def wrapper(request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
            if not can(principal_of(request), action):
                raise PermissionDenied(f"Missing permission {action}")
            return view(request, *args, **kwargs)

        return wrapper

    return decorator


def scope_queryset[M](
    queryset: QuerySet[M],  # type: ignore[type-var]
    principal: Principal,
    action: Action,
    *,
    camp_field: str = "camp__code",
    department_field: str | None = None,
) -> QuerySet[M]:  # type: ignore[type-var]
    """Restrict a queryset to the camps (and departments) the principal may see."""
    if not can(principal, action):
        return queryset.none()
    camps = visible_camps(principal, action)
    if camps is not None:
        queryset = queryset.filter(Q(**{f"{camp_field}__in": sorted(camps)}))
    if department_field:
        departments = visible_departments(principal, action)
        if departments is not None:
            queryset = queryset.filter(
                Q(**{f"{department_field}__in": sorted(d.value for d in departments)})
            )
    return queryset
