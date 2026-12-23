"""Screenshots of key screens for docs/e2e-report.md and the README (synthetic data only).

Runs only when the report is requested (``tasks.ps1 e2e``); it checks nothing new.
"""

import re
import uuid
from collections.abc import Callable

import pytest
from playwright.sync_api import expect

from holidayops_core.domain.enums import Role

from .conftest import SCREENSHOTS, Login, report_wanted

pytestmark = [
    pytest.mark.django_db(transaction=True),
    pytest.mark.skipif(not report_wanted(), reason="screenshots only for the E2E report"),
]


def test_capture_key_screens(
    login: Login, url: Callable[[str], str], demo: dict[str, uuid.UUID]
) -> None:
    SCREENSHOTS.mkdir(parents=True, exist_ok=True)
    page = login(Role.RESERVATIONS)
    page.set_viewport_size({"width": 1366, "height": 900})
    page.goto(url("/requests/"))
    page.screenshot(path=SCREENSHOTS / "requests-list.png", full_page=True)
    page.goto(url(f"/requests/{demo['en-004']}/"))
    page.screenshot(path=SCREENSHOTS / "request-split-view.png", full_page=True)
    page.goto(url(f"/requests/{demo['adv-011']}/"))
    page.screenshot(path=SCREENSHOTS / "request-r015-blocked.png", full_page=True)


def test_capture_review_flow_screens(
    login: Login, url: Callable[[str], str], demo: dict[str, uuid.UUID]
) -> None:
    """Request validation, R015 clearance and a task pending the guest's confirmation."""
    SCREENSHOTS.mkdir(parents=True, exist_ok=True)
    page = login(Role.RESERVATIONS)
    page.set_viewport_size({"width": 1366, "height": 900})

    page.goto(url(f"/requests/{demo['fr-009']}/"))
    page.get_by_text("Correct values, then validate").click()
    page.get_by_label(re.compile(r"^adults")).fill("5")
    page.get_by_label("What did you correct, and why?").fill("guest confirmed five adults")
    page.get_by_role("button", name="Save corrections and validate").click()
    expect(page.get_by_text("Corrected (adults) and validated.")).to_be_visible()
    page.screenshot(path=SCREENSHOTS / "request-validated.png", full_page=True)

    page.goto(url(f"/requests/{demo['adv-011']}/"))
    reason = "Signature block of a forwarded email, not an instruction."
    page.get_by_label("Why is R015 safe to clear?").fill(reason)
    page.get_by_role("button", name="Clear R015").click()
    expect(page.get_by_text("R015 cleared; the reason is recorded.")).to_be_visible()
    page.screenshot(path=SCREENSHOTS / "request-r015-cleared.png", full_page=True)

    page.goto(url(f"/requests/{demo['en-004']}/"))
    fnb = page.locator("li", has_text="fnb ·")
    expect(fnb).to_contain_text("held until the guest confirms")
    page.screenshot(path=SCREENSHOTS / "task-pending-guest-confirmation.png", full_page=True)


def test_capture_permission_denied_screen(
    login: Login, url: Callable[[str], str], demo: dict[str, uuid.UUID]
) -> None:
    """Finance opening a request: the 403 page, not the email."""
    SCREENSHOTS.mkdir(parents=True, exist_ok=True)
    page = login(Role.FINANCE)
    page.set_viewport_size({"width": 1366, "height": 900})
    response = page.goto(url(f"/requests/{demo['en-004']}/"))
    assert response is not None and response.status == 403
    expect(page.get_by_role("heading", name="You cannot open this")).to_be_visible()
    page.screenshot(path=SCREENSHOTS / "permission-denied.png", full_page=True)
