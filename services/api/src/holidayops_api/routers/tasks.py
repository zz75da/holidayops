"""Service tasks: one work queue per department and camp."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from holidayops_api.audit import record_event
from holidayops_api.models import Camp, ServiceTask
from holidayops_api.schemas import TaskOut, TaskUpdate
from holidayops_api.security.deps import SessionDep, deny, require
from holidayops_core.auth.principal import Principal
from holidayops_core.domain.enums import Department, TaskStatus
from holidayops_core.permissions.actions import Action
from holidayops_core.permissions.policy import is_allowed, visible_camps, visible_departments

router = APIRouter(prefix="/tasks", tags=["tasks"])


def _out(task: ServiceTask) -> TaskOut:
    return TaskOut(
        id=task.id,
        camp_code=task.camp.code,
        dossier_id=task.dossier_id,
        department=task.department,
        title=task.title,
        description=task.description,
        priority=task.priority,
        status=task.status,
        contains_health_ref=task.contains_health_ref,
        due_date=task.due_date,
        assignee=task.assignee,
    )


@router.get("", response_model=list[TaskOut])
def list_tasks(
    session: SessionDep,
    principal: Annotated[Principal, Depends(require(Action.TASK_VIEW))],
    camp: str | None = None,
    department: Department | None = None,
    status_: Annotated[TaskStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> list[TaskOut]:
    query = (
        select(ServiceTask)
        .join(ServiceTask.camp)
        .options(joinedload(ServiceTask.camp))
        .order_by(ServiceTask.due_date.nulls_last(), ServiceTask.created_at)
        .limit(limit)
    )
    camps = visible_camps(principal, Action.TASK_VIEW)
    if camps is not None:
        query = query.where(Camp.code.in_(camps))
    departments = visible_departments(principal, Action.TASK_VIEW)
    if departments is not None:
        query = query.where(ServiceTask.department.in_(departments))
    if camp:
        query = query.where(Camp.code == camp)
    if department:
        query = query.where(ServiceTask.department == department)
    if status_:
        query = query.where(ServiceTask.status == status_)
    return [_out(t) for t in session.scalars(query)]


@router.patch("/{task_id}", response_model=TaskOut)
def update_task(
    task_id: uuid.UUID,
    body: TaskUpdate,
    session: SessionDep,
    principal: Annotated[Principal, Depends(require(Action.TASK_UPDATE))],
) -> TaskOut:
    task = session.scalar(
        select(ServiceTask).options(joinedload(ServiceTask.camp)).where(ServiceTask.id == task_id)
    )
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "task not found")
    if not is_allowed(
        principal, Action.TASK_UPDATE, camp=task.camp.code, department=task.department
    ):
        raise deny(
            session,
            principal,
            action=Action.TASK_UPDATE,
            entity_type="service_task",
            entity_id=str(task.id),
            camp_code=task.camp.code,
        )
    changes = body.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(task, field, value)
    record_event(
        session,
        principal,
        action=Action.TASK_UPDATE.value,
        entity_type="service_task",
        entity_id=str(task.id),
        camp_code=task.camp.code,
        outcome="granted",
        payload={k: str(v) for k, v in changes.items()},
    )
    session.flush()
    return _out(task)
