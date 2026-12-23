"""Dashboard per role, and the HTMX task action that writes through the API."""

import pytest
from django.test import Client
from fastapi.testclient import TestClient

from holidayops_bo.ops.models import Camp, ServiceTask
from holidayops_core.domain.enums import Role

from .conftest import UserFactory

pytestmark = pytest.mark.django_db


def page(
    user_factory: UserFactory, role: Role, camps: list[str] | None = None, **extra: object
) -> str:
    client = Client()
    client.force_login(user_factory(role, camps, **extra))
    response = client.get("/")
    assert response.status_code == 200
    return response.content.decode()


def test_reservations_sees_requests_tasks_and_dossiers(make_user: UserFactory) -> None:
    html = page(make_user, Role.RESERVATIONS)
    assert "Requests waiting for validation" in html
    assert "Work queue" in html
    assert "Upcoming dossiers" in html
    assert "Hartmann" in html


def test_fnb_sees_only_its_department_and_camp(make_user: UserFactory) -> None:
    html = page(make_user, Role.FNB, ["KOP"])
    assert "allergy protocol before arrival" in html
    assert "install baby cot" not in html  # housekeeping task
    assert "dietary requirement to prepare" not in html  # CRT task
    assert "dietary requirement to check" in html  # flag badge, never details
    assert "peanut" not in html


def test_admin_sees_no_business_data(make_user: UserFactory) -> None:
    html = page(make_user, Role.ADMIN, is_staff=True)
    assert "Manage users" in html
    for section in ("Work queue", "Requests waiting", "Upcoming dossiers", "Hartmann"):
        assert section not in html


def test_finance_has_no_requests(make_user: UserFactory) -> None:
    html = page(make_user, Role.FINANCE)
    assert "Requests waiting for validation" not in html
    assert "DMC net-rate invoice" in html


def test_purchasing_headcounts_through_api(make_user: UserFactory, live_api: TestClient) -> None:
    html = page(make_user, Role.PURCHASING, ["KOP"])
    assert "Guests per camp and night" in html
    assert "<td>KOP</td>" in html
    assert "Hartmann" not in html  # aggregated and anonymous


def test_api_down_is_reported(make_user: UserFactory, settings: object) -> None:
    settings.API_BASE_URL = "http://127.0.0.1:9"  # type: ignore[attr-defined]
    html = page(make_user, Role.PURCHASING, ["KOP"])
    assert "Business API unavailable" in html


def test_read_only_models_refuse_writes() -> None:
    camp = Camp.objects.first()
    assert camp is not None
    with pytest.raises(PermissionError):
        camp.save()
    with pytest.raises(PermissionError):
        camp.delete()


def test_advance_task_goes_through_the_api(make_user: UserFactory, live_api: TestClient) -> None:
    task = ServiceTask.objects.select_related("camp").get(
        camp__code="KOP", department="housekeeping"
    )
    assert task.status == "todo"
    client = Client()
    client.force_login(make_user(Role.HOUSEKEEPING, ["KOP"], username="hk.kop"))
    try:
        response = client.post(f"/tasks/{task.id}/advance", HTTP_HX_REQUEST="true")
        assert response.status_code == 200
        assert "in_progress" in response.content.decode()
        task.refresh_from_db()
        assert task.status == "in_progress"  # written by FastAPI, read back by Django
    finally:
        # The API committed for real: put the seed back for the other tests.
        manager = make_user(Role.CAMP_MANAGER, ["KOP"], username="mgr.reset")
        from holidayops_bo.api_client import ApiClient

        ApiClient(manager, http=live_api).update_task(task.id, status="todo")


def test_advance_task_denied_for_other_department(
    make_user: UserFactory, live_api: TestClient
) -> None:
    task = ServiceTask.objects.get(camp__code="KOP", department="housekeeping")
    client = Client()
    client.force_login(make_user(Role.FNB, ["KOP"]))
    response = client.post(f"/tasks/{task.id}/advance")
    assert response.status_code == 403
    task.refresh_from_db()
    assert task.status == "todo"


def test_advance_task_requires_permission(make_user: UserFactory) -> None:
    task = ServiceTask.objects.first()
    assert task is not None
    client = Client()
    client.force_login(make_user(Role.RESERVATIONS))  # can view tasks, cannot update
    assert client.post(f"/tasks/{task.id}/advance").status_code == 403


@pytest.mark.parametrize("path", ["css/app.css", "vendor/htmx.min.js", "vendor/alpine.min.js"])
def test_static_assets_are_collectable(path: str) -> None:
    """Regression: assets outside an app were missing from collectstatic (500 in Docker)."""
    from django.contrib.staticfiles import finders

    assert finders.find(path) is not None


def test_healthz() -> None:
    assert Client().get("/healthz").content == b"ok"
