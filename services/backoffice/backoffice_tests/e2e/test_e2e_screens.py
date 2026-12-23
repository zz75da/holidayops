"""Screenshots of key screens for docs/e2e-report.md and the README (synthetic data only).

Runs only when the report is requested (``tasks.ps1 e2e``); it checks nothing new.
"""

import uuid
from collections.abc import Callable

import pytest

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
