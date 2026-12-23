"""The API enforces the matrix: every role, on its own camp and on another camp.

Expected outcomes come from holidayops_core (itself checked against docs/permissions.md by
test_matrix_doc.py); the responses come from the real API on the real database.
"""

from dataclasses import dataclass
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from conftest import TokenFactory
from holidayops_api.models import Camp, InboundEmail, Request, ServiceTask
from holidayops_core.auth.principal import Principal
from holidayops_core.domain.enums import Department, Role
from holidayops_core.permissions.actions import Action, HealthView
from holidayops_core.permissions.policy import can, health_view, is_allowed
from tests.support.queries import dossier_by_camp

CAMP = "KOP"  # the seeded objects below all belong to this camp
SCOPES = {"own_camp": [CAMP], "other_camp": ["CRT"]}
ROLES = list(Role)


@dataclass(frozen=True)
class Ids:
    request: str
    dossier: str
    dossier_start: date
    dossier_end: date
    fnb_task: str
    hk_task: str


@pytest.fixture
def ids(db: Session) -> Ids:
    req = db.scalars(
        select(Request)
        .join(InboundEmail)
        .where(InboundEmail.message_id == "<seed-0001@example.org>")
    ).one()
    dossier = dossier_by_camp(db, CAMP)

    def task(department: Department) -> str:
        return str(
            db.scalars(
                select(ServiceTask.id)
                .join(Camp)
                .where(Camp.code == CAMP, ServiceTask.department == department)
            ).first()
        )

    return Ids(
        str(req.id),
        str(dossier.id),
        dossier.travel_start,
        dossier.travel_end,
        task(Department.FNB),
        task(Department.HOUSEKEEPING),
    )


def _principal(role: Role, scope: str) -> Principal:
    return Principal.user(subject="t", role=role, camps=set(SCOPES[scope]))


def _status(allowed: bool, ok: int = 200) -> int:
    return ok if allowed else 403


@pytest.mark.parametrize("scope", list(SCOPES))
@pytest.mark.parametrize("role", ROLES)
class TestMatrixEnforcement:
    def test_request_view(
        self, client: TestClient, auth_headers: TokenFactory, ids: Ids, role: Role, scope: str
    ) -> None:
        expected = is_allowed(_principal(role, scope), Action.REQUEST_VIEW, camp=CAMP)
        r = client.get(f"/v1/requests/{ids.request}", headers=auth_headers(role, SCOPES[scope]))
        assert r.status_code == _status(expected)

    def test_request_validate(
        self, client: TestClient, auth_headers: TokenFactory, ids: Ids, role: Role, scope: str
    ) -> None:
        expected = is_allowed(_principal(role, scope), Action.REQUEST_VALIDATE, camp=CAMP)
        r = client.post(
            f"/v1/requests/{ids.request}/validate",
            json={},
            headers=auth_headers(role, SCOPES[scope]),
        )
        assert r.status_code == _status(expected)

    def test_request_correct_and_clear(
        self, client: TestClient, auth_headers: TokenFactory, ids: Ids, role: Role, scope: str
    ) -> None:
        # Same permission as validate; the bodies are refused after the permission check
        # (unknown field: 422; no such blocker: 404), so nothing changes state.
        expected = is_allowed(_principal(role, scope), Action.REQUEST_VALIDATE, camp=CAMP)
        headers = auth_headers(role, SCOPES[scope])
        r = client.post(
            f"/v1/requests/{ids.request}/correct",
            json={"fields": {"nope": 1}, "note": "fix"},
            headers=headers,
        )
        assert r.status_code == _status(expected, 422)
        r = client.post(f"/v1/requests/{ids.request}/findings/R015/clear", json={}, headers=headers)
        assert r.status_code == _status(expected, 404)

    def test_dossier_view(
        self, client: TestClient, auth_headers: TokenFactory, ids: Ids, role: Role, scope: str
    ) -> None:
        expected = is_allowed(_principal(role, scope), Action.DOSSIER_VIEW, camp=CAMP)
        r = client.get(f"/v1/dossiers/{ids.dossier}", headers=auth_headers(role, SCOPES[scope]))
        assert r.status_code == _status(expected)

    @pytest.mark.parametrize("department", [Department.FNB, Department.HOUSEKEEPING])
    def test_task_update(
        self,
        client: TestClient,
        auth_headers: TokenFactory,
        ids: Ids,
        role: Role,
        scope: str,
        department: Department,
    ) -> None:
        task_id = ids.fnb_task if department is Department.FNB else ids.hk_task
        expected = is_allowed(
            _principal(role, scope), Action.TASK_UPDATE, camp=CAMP, department=department
        )
        r = client.patch(
            f"/v1/tasks/{task_id}",
            json={"status": "in_progress"},
            headers=auth_headers(role, SCOPES[scope]),
        )
        assert r.status_code == _status(expected)

    def test_task_list_is_scoped(
        self, client: TestClient, auth_headers: TokenFactory, role: Role, scope: str
    ) -> None:
        principal = _principal(role, scope)
        r = client.get("/v1/tasks", headers=auth_headers(role, SCOPES[scope]))
        assert r.status_code == _status(can(principal, Action.TASK_VIEW))
        for task in r.json() if r.status_code == 200 else []:
            assert is_allowed(
                principal,
                Action.TASK_VIEW,
                camp=task["camp_code"],
                department=Department(task["department"]),
            )

    def test_headcounts(
        self, client: TestClient, auth_headers: TokenFactory, role: Role, scope: str
    ) -> None:
        principal = _principal(role, scope)
        today = date.today()
        r = client.get(
            "/v1/stats/headcounts",
            params={
                "date_from": today.isoformat(),
                "date_to": (today + timedelta(days=90)).isoformat(),
            },
            headers=auth_headers(role, SCOPES[scope]),
        )
        assert r.status_code == _status(can(principal, Action.HEADCOUNT_VIEW))
        for row in r.json() if r.status_code == 200 else []:
            assert set(row) == {"camp_code", "night", "adults", "children"}  # anonymous
            assert is_allowed(principal, Action.HEADCOUNT_VIEW, camp=row["camp_code"])

    def test_dossier_health(
        self, client: TestClient, auth_headers: TokenFactory, ids: Ids, role: Role, scope: str
    ) -> None:
        principal = _principal(role, scope)
        view = HealthView.NONE
        if is_allowed(principal, Action.DOSSIER_VIEW, camp=CAMP):
            view = health_view(
                principal,
                camp=CAMP,
                stay_start=ids.dossier_start,
                stay_end=ids.dossier_end,
                today=date.today(),
            )
        r = client.get(
            f"/v1/dossiers/{ids.dossier}/health", headers=auth_headers(role, SCOPES[scope])
        )
        if view is HealthView.NONE:
            assert r.status_code == 403
            return
        assert r.status_code == 200
        body = r.json()
        assert body["view"] == view.value
        for traveller in body["travellers"]:
            if view is HealthView.FULL:
                assert traveller["items"] is not None
            else:
                assert traveller["items"] is None  # flag only, no details
