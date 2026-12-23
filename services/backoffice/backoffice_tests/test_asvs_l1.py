"""OWASP ASVS 5.0 Level 1 checks for the back-office (docs/readiness/asvs-l1.md).

Each test names the requirement it covers. Password policy, password change, session
lifecycle, logout and HTTP methods for state-changing views.
"""

import pytest
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.template.loader import render_to_string
from django.test import Client, RequestFactory

from holidayops_bo.accounts.models import User
from holidayops_bo.accounts.views import CLEAR_SITE_DATA
from holidayops_bo.requests.highlight import segments
from holidayops_core.domain.enums import Role

from .conftest import PASSWORD, UserFactory

pytestmark = pytest.mark.django_db

NEW_PASSWORD = "a quiet river at dusk 7"


def _login(client: Client, user: User) -> None:
    r = client.post("/login/", {"username": user.username, "password": PASSWORD})
    assert r.status_code == 302, "login failed"


def test_v6_2_1_and_v6_2_4_short_and_common_passwords_are_refused() -> None:
    for weak in ("short", "password1234"):  # under 12 characters / in the common list
        with pytest.raises(ValidationError):
            validate_password(weak)
    validate_password(NEW_PASSWORD)  # long passphrase with spaces: accepted


def test_v6_2_2_and_v6_2_3_users_change_their_password_with_the_current_one(
    make_user: UserFactory,
) -> None:
    user = make_user(Role.FINANCE)
    client = Client()
    _login(client, user)
    form = client.get("/password/change/").content.decode()
    assert 'name="old_password" type="password"' in form
    wrong = client.post(
        "/password/change/",
        {
            "old_password": "not-the-password",
            "new_password1": NEW_PASSWORD,
            "new_password2": NEW_PASSWORD,
        },
    )
    assert wrong.status_code == 200 and "was not changed" in wrong.content.decode()
    ok = client.post(
        "/password/change/",
        {"old_password": PASSWORD, "new_password1": NEW_PASSWORD, "new_password2": NEW_PASSWORD},
    )
    assert ok.status_code == 302 and ok["Location"] == "/password/change/done/"
    user.refresh_from_db()
    assert user.check_password(NEW_PASSWORD)


def test_v7_4_2_other_sessions_end_when_the_password_changes(make_user: UserFactory) -> None:
    user = make_user(Role.FINANCE)
    other, current = Client(), Client()
    _login(other, user)
    _login(current, user)
    current.post(
        "/password/change/",
        {"old_password": PASSWORD, "new_password1": NEW_PASSWORD, "new_password2": NEW_PASSWORD},
    )
    assert current.get("/").status_code == 200  # the session that changed it stays
    assert other.get("/").status_code == 302  # the other one is signed out


def test_v6_2_6_and_v6_2_7_password_is_masked_and_paste_is_allowed() -> None:
    page = Client().get("/login/").content.decode()
    assert 'type="password"' in page
    for blocker in ("onpaste", "oncopy", 'autocomplete="off"'):
        assert blocker not in page


def test_v7_2_4_a_new_session_id_is_issued_at_login(make_user: UserFactory) -> None:
    client = Client()
    client.get("/login/")
    client.session.save()
    before = client.session.session_key
    _login(client, make_user(Role.RESERVATIONS))
    assert client.session.session_key != before


def test_v7_4_1_and_v14_3_1_logout_ends_the_session_and_clears_site_data(
    make_user: UserFactory,
) -> None:
    client = Client()
    _login(client, make_user(Role.RESERVATIONS))
    old_cookie = client.cookies["sessionid"].value
    r = client.post("/logout/")
    assert r["Clear-Site-Data"] == CLEAR_SITE_DATA
    replay = Client()
    replay.cookies["sessionid"] = old_cookie  # the old session id is useless now
    assert replay.get("/").status_code == 302


def test_v7_4_2_a_deactivated_user_loses_the_open_session(make_user: UserFactory) -> None:
    user = make_user(Role.RESERVATIONS)
    client = Client()
    _login(client, user)
    assert client.get("/").status_code == 200
    user.is_active = False
    user.save()
    assert client.get("/").status_code == 302


def test_v3_5_3_state_changing_views_refuse_get(make_user: UserFactory) -> None:
    client = Client()
    _login(client, make_user(Role.RESERVATIONS))
    assert client.get("/logout/").status_code == 405
    some_id = "00000000-0000-0000-0000-000000000000"
    assert client.get(f"/requests/{some_id}/validate").status_code == 405
    assert client.get(f"/tasks/{some_id}/advance").status_code == 405


def test_v1_2_1_and_v3_2_2_email_text_is_rendered_as_text(make_user: UserFactory) -> None:
    """Untrusted email text (and quotes in it) is HTML-escaped by the template."""
    body = 'Hi <script>alert("x")</script> <img src=x onerror=alert(1)> 2 adults'
    start = body.index("2 adults")
    request = RequestFactory().get("/")
    request.user = make_user(Role.RESERVATIONS)
    html = render_to_string(
        "requests/detail.html",
        {
            "req": {"id": "00000000-0000-0000-0000-000000000000", "status": "needs_review"},
            "segments": segments(body, [(start, start + 8, "field", "adults")]),
            "fields": [],
        },
        request=request,
    )
    assert "<script>alert" not in html and "<img src=x" not in html
    assert "&lt;script&gt;" in html
    assert '<mark class="q-field" title="adults">2 adults</mark>' in html
