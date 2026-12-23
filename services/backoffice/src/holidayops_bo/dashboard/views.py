"""Dashboard per role: pending requests, work queue, upcoming dossiers, headcounts."""

import uuid
from datetime import timedelta
from typing import Any, cast

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_POST

from holidayops_bo.accounts.models import User
from holidayops_bo.api_client import ApiClient, ApiError
from holidayops_bo.ops.models import Dossier, Request, ServiceTask
from holidayops_bo.permissions import principal_of, require_action, scope_queryset
from holidayops_core.domain.enums import Department, TaskStatus
from holidayops_core.permissions.actions import Action
from holidayops_core.permissions.policy import can, is_allowed

OPEN_TASK_STATUSES = (TaskStatus.TODO.value, TaskStatus.IN_PROGRESS.value)
NEXT_STATUS = {
    TaskStatus.TODO.value: TaskStatus.IN_PROGRESS,
    TaskStatus.IN_PROGRESS.value: TaskStatus.DONE,
}


def healthz(_: HttpRequest) -> HttpResponse:
    return HttpResponse("ok", content_type="text/plain")


def _task_context(request: HttpRequest, task: ServiceTask) -> dict[str, Any]:
    principal = principal_of(request)
    return {
        "task": task,
        "can_update": is_allowed(
            principal,
            Action.TASK_UPDATE,
            camp=task.camp.code,
            department=Department(task.department),
        ),
        "next_status": NEXT_STATUS.get(task.status),
    }


@login_required
def dashboard(request: HttpRequest) -> HttpResponse:
    principal = principal_of(request)
    today = timezone.localdate()
    context: dict[str, Any] = {"principal": principal, "today": today}

    if can(principal, Action.REQUEST_VIEW):
        requests_qs = scope_queryset(
            Request.objects.select_related("camp"), principal, Action.REQUEST_VIEW
        ).filter(status="needs_review")
        context["pending_requests"] = list(requests_qs.order_by("-created_at")[:10])
        context["pending_requests_count"] = requests_qs.count()

    if can(principal, Action.TASK_VIEW):
        tasks_qs = scope_queryset(
            ServiceTask.objects.select_related("camp", "dossier"),
            principal,
            Action.TASK_VIEW,
            department_field="department",
        ).filter(status__in=OPEN_TASK_STATUSES)
        context["tasks"] = [
            _task_context(request, t) for t in tasks_qs.order_by("due_date", "priority")[:50]
        ]
        context["task_counts"] = list(
            tasks_qs.values("camp__code", "department")
            .annotate(n=Count("id"))
            .order_by("camp__code", "department")
        )

    if can(principal, Action.DOSSIER_VIEW):
        dossiers_qs = scope_queryset(
            Dossier.objects.select_related("client"),
            principal,
            Action.DOSSIER_VIEW,
            camp_field="segments__camp__code",
        ).filter(travel_end__gte=today, travel_start__lte=today + timedelta(days=90))
        context["dossiers"] = list(dossiers_qs.distinct().order_by("travel_start")[:20])

    if can(principal, Action.HEADCOUNT_VIEW):
        try:
            context["headcounts"] = ApiClient(cast(User, request.user)).headcounts(
                today.isoformat(), (today + timedelta(days=13)).isoformat()
            )
        except ApiError as exc:
            context["api_error"] = exc.detail

    context["is_admin"] = can(principal, Action.USER_MANAGE)
    return render(request, "dashboard/index.html", context)


@require_POST
@require_action(Action.TASK_UPDATE)
def advance_task(request: HttpRequest, task_id: uuid.UUID) -> HttpResponse:
    """HTMX: move a task to its next status through the API, return the updated row."""
    task = ServiceTask.objects.select_related("camp", "dossier").filter(pk=task_id).first()
    if task is None:
        raise Http404
    next_status = NEXT_STATUS.get(task.status)
    if next_status is None:
        raise PermissionDenied("Task already done")
    try:
        ApiClient(cast(User, request.user)).update_task(task.id, status=next_status.value)
    except ApiError as exc:
        if exc.status_code == 403:
            raise PermissionDenied(exc.detail) from exc
        return render(
            request,
            "dashboard/_task_row.html",
            {**_task_context(request, task), "error": exc.detail},
            status=502,
        )
    task.refresh_from_db()
    return render(request, "dashboard/_task_row.html", _task_context(request, task))
