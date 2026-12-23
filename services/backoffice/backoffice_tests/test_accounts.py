"""Accounts: roles, camps, JWT issuance, deactivation instead of deletion."""

import os
from pathlib import Path

import pytest
from django.contrib.admin.sites import site
from django.core.exceptions import PermissionDenied
from django.core.management import CommandError, call_command
from django.test import Client, RequestFactory

from holidayops_bo.accounts.admin import UserAdmin
from holidayops_bo.accounts.jwt import issue_for, token_config
from holidayops_bo.accounts.models import User
from holidayops_core.auth.tokens import verify_token
from holidayops_core.domain.enums import Role

from .conftest import PASSWORD, UserFactory

pytestmark = pytest.mark.django_db


def test_principal_from_user(make_user: UserFactory) -> None:
    user = make_user(Role.FNB, ["KOP"])
    assert user.principal.role is Role.FNB
    assert user.principal.camps == frozenset({"KOP"})


def test_accounts_are_never_deleted(make_user: UserFactory) -> None:
    user = make_user(Role.FINANCE)
    with pytest.raises(PermissionDenied):
        user.delete()
    admin = UserAdmin(User, site)
    request = RequestFactory().get("/")
    request.user = make_user(Role.ADMIN, is_staff=True)
    assert admin.has_delete_permission(request) is False
    assert "delete_selected" not in admin.get_actions(request)


def test_issued_token_is_verified_by_the_api_side(
    make_user: UserFactory, jwt_keys: tuple[bytes, bytes]
) -> None:
    user = make_user(Role.CAMP_MANAGER, ["KOP"], username="manager.kop")
    principal = verify_token(issue_for(user), public_key_pem=jwt_keys[1], config=token_config())
    assert (principal.subject, principal.role, principal.camps) == (
        "manager.kop",
        Role.CAMP_MANAGER,
        frozenset({"KOP"}),
    )


def test_deactivated_user_gets_no_token_and_cannot_log_in(make_user: UserFactory) -> None:
    user = make_user(Role.RESERVATIONS, is_active=False)
    with pytest.raises(PermissionDenied):
        issue_for(user)
    client = Client()
    assert not client.login(username=user.username, password=PASSWORD)


def test_login_page_and_login(make_user: UserFactory) -> None:
    user = make_user(Role.RESERVATIONS)
    client = Client()
    assert client.get("/").status_code == 302  # redirected to login
    assert client.get("/login/").status_code == 200
    response = client.post("/login/", {"username": user.username, "password": PASSWORD})
    assert response.status_code == 302


def test_admin_deactivates_users(make_user: UserFactory) -> None:
    admin_user = make_user(Role.ADMIN, username="admin", is_staff=True, is_superuser=True)
    target = make_user(Role.FNB, ["KOP"])
    client = Client()
    client.force_login(admin_user)
    response = client.post(
        "/admin/accounts/user/",
        {"action": "deactivate", "_selected_action": [target.pk, admin_user.pk]},
    )
    assert response.status_code == 302
    target.refresh_from_db()
    admin_user.refresh_from_db()
    assert target.is_active is False
    assert admin_user.is_active is True  # an admin cannot deactivate itself
    assert client.get("/admin/accounts/user/").status_code == 200


def test_seed_users(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("DEMO_USER_PASSWORD", raising=False)
    with pytest.raises(CommandError):
        call_command("seed_users")
    monkeypatch.setenv("DEMO_USER_PASSWORD", PASSWORD)
    call_command("seed_users")
    call_command("seed_users")  # idempotent
    assert User.objects.filter(username__in=["resa", "fnb.kop", "admin"]).count() == 3
    admin = User.objects.get(username="admin")
    assert admin.is_staff and not admin.is_superuser
    assert admin.has_perm("accounts.change_user")
    assert not admin.has_perm("accounts.delete_user")
    assert os.environ["DEMO_USER_PASSWORD"] == PASSWORD


def test_login_is_locked_after_repeated_failures(make_user: UserFactory) -> None:
    from django.core.cache import cache

    from holidayops_bo.accounts.throttle import MAX_FAILURES

    cache.clear()
    user = make_user(Role.FINANCE, username="locked-out")
    client = Client(REMOTE_ADDR="10.0.0.9")
    for _ in range(MAX_FAILURES):
        r = client.post("/login/", {"username": user.username, "password": "wrong"})
        assert r.status_code == 200 and not r.wsgi_request.user.is_authenticated
    # Locked: even the right password is refused, with the usual message.
    r = client.post("/login/", {"username": user.username, "password": PASSWORD})
    assert not r.wsgi_request.user.is_authenticated
    # Another address is not locked, and a success resets its own counter.
    other = Client(REMOTE_ADDR="10.0.0.10")
    r = other.post("/login/", {"username": user.username, "password": PASSWORD})
    assert r.status_code == 302
    cache.clear()
    r = client.post("/login/", {"username": user.username, "password": PASSWORD})
    assert r.status_code == 302


def test_admin_login_is_throttled_too(make_user: UserFactory) -> None:
    from django.core.cache import cache

    from holidayops_bo.accounts.throttle import MAX_FAILURES, is_locked

    cache.clear()
    make_user(Role.ADMIN, username="admin-x", is_staff=True)
    client = Client(REMOTE_ADDR="10.0.0.11")
    for _ in range(MAX_FAILURES):
        client.post("/admin/login/", {"username": "admin-x", "password": "nope"})
    request = RequestFactory().get("/", REMOTE_ADDR="10.0.0.11")
    assert is_locked("ADMIN-X ", request)  # case and spaces do not get around it
    cache.clear()
