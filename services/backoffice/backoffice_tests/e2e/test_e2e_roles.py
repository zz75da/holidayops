"""E2E acceptance suite: each role in a real browser, on the demo requests (synthetic data).

Auto-waiting only (Playwright ``expect``), no sleeps. Every test loads the demo data afresh.
"""

import re
import uuid
from collections.abc import Callable

import pytest
from playwright.sync_api import Page, expect
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from holidayops_api.models import AuditEvent, Request
from holidayops_core.domain.enums import RequestStatus, Role

from .conftest import Login

pytestmark = pytest.mark.django_db(transaction=True)

Url = Callable[[str], str]
# Words that must never reach a role without the full health view (demo emails and seed data).
HEALTH_WORDS = re.compile(
    r"allerg|anaphyla|peanut|arachid|adrenaline|epipen|gluten|vegetarian|tree nut", re.I
)


def _events(engine: Engine, request_id: uuid.UUID, action: str) -> list[AuditEvent]:
    with Session(engine) as s:
        return list(
            s.scalars(
                select(AuditEvent).where(
                    AuditEvent.entity_id == str(request_id), AuditEvent.action == action
                )
            )
        )


def _no_client_validation(page: Page) -> None:
    """Turn off the browser's form checks so the server-side refusal is what is tested."""
    page.evaluate("document.querySelectorAll('form').forEach(f => f.noValidate = true)")


# ------------------------------------------------------------------ Reservations


def test_reservations_list_shows_the_demo_requests(
    login: Login, url: Url, demo: dict[str, uuid.UUID]
) -> None:
    page = login(Role.RESERVATIONS)
    page.goto(url("/requests/"))
    rows = page.locator("tbody tr")
    expect(rows).to_have_count(len(demo) + 2)  # 8 demo requests + 2 seed requests
    expect(page.get_by_text("to choose")).to_be_visible()  # de-001: no category


def test_reservations_split_view_highlights_every_exact_quote(
    login: Login, url: Url, demo: dict[str, uuid.UUID], api_engine: Engine
) -> None:
    page = login(Role.RESERVATIONS)
    rid = demo["en-004"]
    page.goto(url(f"/requests/{rid}/"))
    expect(page.get_by_role("heading", name="Email")).to_be_visible()
    with Session(api_engine) as s:
        req = s.get(Request, rid)
        assert req is not None
        body = req.email.body_text
        fields = req.extraction["fields"]
    marks = page.locator("mark.q-field").all_inner_texts()
    for name, f in fields.items():
        if f.get("match") == "exact":
            stored = body[f["start"] : f["end"]]
            assert stored == f["quote"], name  # offsets point at the stored quote
            assert f["quote"] in marks, name  # and the screen highlights it
    expect(page.locator("mark.q-health").first).to_be_visible()


def test_reservations_correction_keeps_the_previous_value_and_is_audited(
    login: Login, url: Url, demo: dict[str, uuid.UUID], api_engine: Engine
) -> None:
    page = login(Role.RESERVATIONS)
    rid = demo["fr-009"]
    page.goto(url(f"/requests/{rid}/"))
    page.get_by_text("Correct values, then validate").click()
    page.get_by_label(re.compile(r"^adults")).fill("5")
    page.get_by_label("What did you correct, and why?").fill("guest confirmed five adults")
    page.get_by_role("button", name="Save corrections and validate").click()
    expect(page.get_by_text("Corrected (adults) and validated.")).to_be_visible()
    with Session(api_engine) as s:
        req = s.get(Request, rid)
        assert req is not None and req.status is RequestStatus.VALIDATED
        fix = req.extraction["corrections"]["adults"]
        assert fix["to"] == 5 and fix["from"] == req.extraction["fields"]["adults"]["value"]
    assert _events(api_engine, rid, "request.corrected")


def test_severe_allergy_proposes_a_critical_fnb_task_pending_confirmation(
    login: Login, url: Url, demo: dict[str, uuid.UUID]
) -> None:
    page = login(Role.RESERVATIONS)
    page.goto(url(f"/requests/{demo['en-004']}/"))
    expect(page.get_by_role("heading", name="Proposed tasks")).to_be_visible()
    fnb = page.locator("li", has_text="fnb ·")
    expect(fnb).to_contain_text("held until the guest confirms")
    expect(fnb).to_contain_text("critical")
    assert not HEALTH_WORDS.search(fnb.inner_text())  # the title carries no health detail


def test_r015_blocks_validation_until_cleared_with_a_written_reason(
    login: Login, url: Url, demo: dict[str, uuid.UUID], api_engine: Engine
) -> None:
    page = login(Role.RESERVATIONS)
    rid = demo["adv-011"]
    page.goto(url(f"/requests/{rid}/"))
    expect(page.get_by_text("Blocked until cleared: R015")).to_be_visible()
    expect(page.get_by_role("button", name="Validate", exact=True)).to_be_disabled()
    _no_client_validation(page)
    page.get_by_label("Why is R015 safe to clear?").fill("ok")
    page.get_by_role("button", name="Clear R015").click()
    expect(page.locator("li", has_text="needs a written reason of at least 10")).to_be_visible()
    reason = "Signature block of a forwarded email, not an instruction."
    page.get_by_label("Why is R015 safe to clear?").fill(reason)
    page.get_by_role("button", name="Clear R015").click()
    expect(page.get_by_text("R015 cleared; the reason is recorded.")).to_be_visible()
    expect(page.get_by_role("button", name="Validate", exact=True)).to_be_enabled()
    assert _events(api_engine, rid, "request.finding_cleared")


def test_cancellation_without_reference_is_handled_as_an_inquiry(
    login: Login, url: Url, demo: dict[str, uuid.UUID]
) -> None:
    page = login(Role.RESERVATIONS)
    page.goto(url(f"/requests/{demo['en-014']}/"))
    expect(page.get_by_text("handled as an inquiry", exact=False).first).to_be_visible()


def test_missing_category_blocks_validation_until_chosen(
    login: Login, url: Url, demo: dict[str, uuid.UUID], api_engine: Engine
) -> None:
    page = login(Role.RESERVATIONS)
    rid = demo["de-001"]
    page.goto(url(f"/requests/{rid}/"))
    expect(page.get_by_text("No category: the model gave none.")).to_be_visible()
    _no_client_validation(page)
    page.get_by_role("button", name="Validate", exact=True).click()
    expect(page.locator("li", has_text="choose one before validating")).to_be_visible()
    page.get_by_label(re.compile(r"^Category")).select_option("other")
    page.get_by_role("button", name="Validate", exact=True).click()
    expect(page.get_by_text("Request validated.")).to_be_visible()
    with Session(api_engine) as s:
        req = s.get(Request, rid)
        assert req is not None and req.extraction["corrections"]["category"]["to"] == "other"


def test_set_aside_health_items_are_shown_with_their_reason(
    login: Login, url: Url, demo: dict[str, uuid.UUID]
) -> None:
    page = login(Role.RESERVATIONS)
    page.goto(url(f"/requests/{demo['it-014']}/"))
    health = page.locator(
        "section", has=page.get_by_role("heading", name="Health and dietary needs")
    )
    expect(health).to_contain_text("Set aside by the filter")
    expect(health).to_contain_text(re.compile(r"quote_not_found|placeholder|no_health_term"))


# ------------------------------------------------------------------ F&B, Housekeeping


def test_fnb_sees_its_resort_as_a_flag_and_is_denied_the_other_resort(
    login: Login, url: Url, demo: dict[str, uuid.UUID], api_engine: Engine
) -> None:
    page = login(Role.FNB, ["KOP"])
    page.goto(url("/requests/"))
    expect(page.locator("tbody tr").filter(has_text="SWP")).to_have_count(0)
    page.goto(url(f"/requests/{demo['en-004']}/"))
    expect(page.get_by_text("Dietary check required")).to_be_visible()
    expect(page.get_by_text("your role sees the extracted fields only")).to_be_visible()
    assert not HEALTH_WORDS.search(page.content())
    assert _events(api_engine, demo["en-004"], "health.view")[-1].outcome == "flag"
    response = page.goto(url(f"/requests/{demo['it-007']}/"))
    assert response is not None and response.status == 403
    expect(page.get_by_role("heading", name="You cannot open this")).to_be_visible()
    page.goto(url("/"))
    expect(page.get_by_text("allergy protocol before arrival")).to_be_visible()  # KOP task
    expect(page.get_by_text("dietary requirement to prepare")).to_have_count(0)  # CRT task


def test_housekeeping_sees_the_cot_task_and_no_health_detail(
    login: Login, url: Url, demo: dict[str, uuid.UUID]
) -> None:
    page = login(Role.HOUSEKEEPING, ["KOP"])
    expect(page.get_by_text("install baby cot in family cabin")).to_be_visible()
    assert not HEALTH_WORDS.search(page.content())
    response = page.goto(url(f"/requests/{demo['en-004']}/"))
    assert response is not None
    if response.status == 200:
        assert not HEALTH_WORDS.search(page.content())
        expect(page.locator("mark.q-health")).to_have_count(0)


def test_task_button_works_under_the_content_security_policy(
    login: Login, url: Url, demo: dict[str, uuid.UUID]
) -> None:
    """htmx swaps the row in place; the browser reports no CSP violation (no inline code)."""
    page = login(Role.HOUSEKEEPING, ["KOP"])
    violations: list[str] = []
    page.on(
        "console",
        lambda m: violations.append(m.text) if "Content Security Policy" in m.text else None,
    )
    page.goto(url("/"))
    row = page.locator("tr", has_text="install baby cot in family cabin")
    row.get_by_role("button", name="Start").click()
    expect(row).to_contain_text("in_progress")
    expect(row.get_by_role("button", name="Mark done")).to_be_visible()
    assert violations == []


# ------------------------------------------------------------------ Finance, Purchasing, Admin


def test_finance_is_denied_requests_and_sees_dossiers(
    login: Login, url: Url, demo: dict[str, uuid.UUID]
) -> None:
    page = login(Role.FINANCE)
    expect(page.get_by_role("heading", name="Upcoming dossiers (90 days)")).to_be_visible()
    for path in ("/requests/", f"/requests/{demo['en-004']}/"):
        response = page.goto(url(path))
        assert response is not None and response.status == 403
        expect(page.get_by_role("heading", name="You cannot open this")).to_be_visible()


def test_purchasing_sees_anonymous_counts_only(login: Login, demo: dict[str, uuid.UUID]) -> None:
    page = login(Role.PURCHASING)
    expect(
        page.get_by_role("heading", name=re.compile("Guests per camp and night"))
    ).to_be_visible()
    html = page.content()
    for name in ("Hartmann", "Okafor", "Rossi", "Bianchi"):
        assert name not in html
    assert not HEALTH_WORDS.search(html)


def test_admin_manages_users_and_sees_no_business_or_health_data(
    login: Login, url: Url, demo: dict[str, uuid.UUID]
) -> None:
    page = login(Role.ADMIN)
    expect(page.get_by_role("link", name="Manage users")).to_be_visible()
    html = page.content()
    assert "Requests waiting for validation" not in html and not HEALTH_WORDS.search(html)
    response = page.goto(url("/requests/"))
    assert response is not None and response.status == 403
    page.goto(url("/"))
    page.get_by_role("link", name="Manage users").click()
    expect(page).to_have_url(re.compile(r"/admin/accounts/user/"))


# ------------------------------------------------------------------ All roles


@pytest.mark.parametrize(
    ("role", "camps"),
    [
        (Role.FNB, ["KOP"]),
        (Role.HOUSEKEEPING, ["KOP"]),
        (Role.FINANCE, None),
        (Role.PURCHASING, None),
        (Role.ADMIN, None),
    ],
)
def test_forbidden_pages_are_a_clear_403(
    login: Login, url: Url, demo: dict[str, uuid.UUID], role: Role, camps: list[str] | None
) -> None:
    page = login(role, camps)
    response = page.goto(url(f"/requests/{demo['it-007']}/"))  # SWP: outside every scope
    assert response is not None and response.status in (403, 404)
    html = page.content()
    assert "Traceback" not in html and "Server Error" not in html


def test_logout_and_protected_pages_redirect_to_login(
    login: Login, url: Url, demo: dict[str, uuid.UUID]
) -> None:
    page = login(Role.RESERVATIONS)
    page.get_by_role("button", name=re.compile("Sign out|Log out")).click()
    for path in ("/", "/requests/", f"/requests/{demo['en-004']}/"):
        page.goto(url(path))
        expect(page).to_have_url(re.compile(r"/login/\?next="))


def test_session_cookie_flags_and_csrf_tokens(
    login: Login, url: Url, demo: dict[str, uuid.UUID]
) -> None:
    page = login(Role.RESERVATIONS)
    cookies = {c["name"]: c for c in page.context.cookies()}
    session = cookies["sessionid"]
    assert session["httpOnly"] is True
    assert session["sameSite"] == "Lax"
    # Secure only over HTTPS (production settings); the local live server is plain HTTP.
    assert session["secure"] is url("/").startswith("https")
    page.goto(url(f"/requests/{demo['adv-011']}/"))
    forms = page.locator("form[method=post]")
    assert forms.count() >= 4
    for i in range(forms.count()):
        expect(forms.nth(i).locator("input[name=csrfmiddlewaretoken]")).to_have_count(1)


# ------------------------------------------------------------------ Keyboard and labels


def test_review_controls_have_labels_and_work_with_the_keyboard(
    login: Login, url: Url, demo: dict[str, uuid.UUID], api_engine: Engine
) -> None:
    page = login(Role.RESERVATIONS)
    rid = demo["fr-009"]
    page.goto(url(f"/requests/{rid}/"))
    unlabelled = page.evaluate(
        """() => [...document.querySelectorAll('input:not([type=hidden]), select, textarea')]
              .filter(el => !(el.id && document.querySelector(`label[for="${el.id}"]`)))
              .map(el => el.name)"""
    )
    assert unlabelled == []
    page.get_by_label(re.compile(r"^Category")).focus()
    page.keyboard.press("Tab")  # -> note
    page.keyboard.press("Tab")  # -> Validate
    focused = page.evaluate("document.activeElement.textContent.trim()")
    assert focused == "Validate"
    outline = page.evaluate("getComputedStyle(document.activeElement).outlineStyle")
    assert outline != "none"  # visible focus
    page.keyboard.press("Enter")
    expect(page.get_by_text("Request validated.")).to_be_visible()
    with Session(api_engine) as s:
        req = s.get(Request, rid)
        assert req is not None and req.status is RequestStatus.VALIDATED
