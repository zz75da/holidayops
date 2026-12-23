"""E2E fixtures: a real browser (Playwright) on the Django live server, the business API
in-process on the test PostgreSQL, reference + demo data and the demo requests.

Run with ``tasks.ps1 e2e`` (fresh test database) or in the CI ``e2e`` job. Each test starts
from the same data: the demo requests are deleted and loaded again before every test, so tests
do not depend on each other. On failure, a screenshot, the page HTML and a Playwright trace are
kept under ``test-results/`` (gitignored; uploaded by CI).
"""

import os
import re
import uuid
from collections.abc import Callable, Iterator
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from playwright.sync_api import Page
from sqlalchemy import Engine, delete, select
from sqlalchemy.orm import Session

from holidayops_api.demo import load_demo_requests
from holidayops_api.models import InboundEmail, Request, RequestHealth
from holidayops_api.seed import seed_demo, seed_reference
from holidayops_bo.accounts.models import User
from holidayops_bo.api_client import ApiClient
from holidayops_core.domain.enums import Role

from ..conftest import PASSWORD, UserFactory

# Playwright's sync API keeps an event loop running in the test thread, so Django would refuse
# the fixtures' ORM calls (SynchronousOnlyOperation). Nothing here is async: allow it for this
# test process only (never set in the application's settings).
os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")

RESULTS = Path("test-results")
DEMO_PREFIX = "<demo-"


@pytest.fixture(autouse=True)
def api_http(api_app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """The live server's API calls go to the real FastAPI app in this process."""
    http = TestClient(api_app)

    def factory(user: User, http_client: Any = None) -> ApiClient:
        return ApiClient(user, http=http)

    for module in ("holidayops_bo.requests.views", "holidayops_bo.dashboard.views"):
        monkeypatch.setattr(f"{module}.ApiClient", factory)
    return http


@pytest.fixture
def demo(api_engine: Engine) -> dict[str, uuid.UUID]:
    """Reference + demo data once, the demo requests fresh: email id (e.g. "en-004") -> id."""
    with Session(api_engine) as s:
        seed_reference(s)
        seed_demo(s, date.today())
        old = s.scalars(
            select(Request.id)
            .join(InboundEmail)
            .where(InboundEmail.message_id.startswith(DEMO_PREFIX))
        ).all()
        if old:
            emails = select(Request.email_id).where(Request.id.in_(old))
            s.execute(delete(RequestHealth).where(RequestHealth.request_id.in_(old)))
            email_ids = s.scalars(emails).all()
            s.execute(delete(Request).where(Request.id.in_(old)))
            s.execute(delete(InboundEmail).where(InboundEmail.id.in_(email_ids)))
        load_demo_requests(s)
        s.commit()
        rows = s.execute(
            select(InboundEmail.message_id, Request.id)
            .join(Request, Request.email_id == InboundEmail.id)
            .where(InboundEmail.message_id.startswith(DEMO_PREFIX))
        ).all()
    found = {re.sub(r"^<demo-|@.*$", "", m): rid for m, rid in rows}
    return found


Login = Callable[..., Page]


@pytest.fixture
def login(page: Page, live_server: Any, make_user: UserFactory, transactional_db: None) -> Login:
    """Sign in through the login form as a new user with this role and these camps."""

    def sign_in(role: Role, camps: list[str] | None = None) -> Page:
        user = make_user(role, camps, username=f"e2e-{role.value}-{uuid.uuid4().hex[:6]}")
        page.goto(f"{live_server.url}/login/")
        page.get_by_label("Username").fill(user.username)
        page.get_by_label("Password").fill(PASSWORD)
        page.get_by_role("button", name="Sign in").click()
        page.wait_for_url(f"{live_server.url}/")
        return page

    return sign_in


@pytest.fixture
def url(live_server: Any) -> Callable[[str], str]:
    return lambda path: f"{live_server.url}{path}"


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: Any) -> Iterator[None]:
    """Keep the page HTML next to pytest-playwright's screenshot and trace on failure."""
    outcome = yield
    report = outcome.get_result()
    if report.when != "call" or not report.failed:
        return
    page = getattr(item, "funcargs", {}).get("page")
    if page is None:
        return
    RESULTS.mkdir(exist_ok=True)
    name = re.sub(r"[^A-Za-z0-9_.-]+", "-", item.nodeid)
    (RESULTS / f"{name}.html").write_text(page.content(), encoding="utf-8")


# ------------------------------------------------------------------ report (tasks.ps1 e2e)
REPORT = Path("docs/e2e-report.md")
SCREENSHOTS = Path("docs/screenshots")
_results: list[tuple[str, str, float]] = []


def report_wanted() -> bool:
    return os.environ.get("HOLIDAYOPS_E2E_REPORT") == "1"


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    if report.when == "call" or (report.when == "setup" and report.outcome != "passed"):
        _results.append((report.nodeid.split("::", 1)[-1], report.outcome, report.duration))


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    if not report_wanted() or not _results:
        return
    passed = sum(1 for _, o, _ in _results if o == "passed")
    lines = [
        "# E2E acceptance report",
        "",
        "Generated by `.\\tasks.ps1 e2e` (do not edit by hand). Synthetic data only: the demo",
        "requests (`holidayops-api demo-requests`, recorded model answers) and `seed` data.",
        "",
        f"- Date: {date.today().isoformat()}",
        f"- Result: **{passed} of {len(_results)} passed** (exit status {exitstatus})",
        "- Browser: Chromium headless shell (Playwright 1.62), Django live server, API in-process,",
        "  PostgreSQL 16 test database",
        "",
        "| Test | Outcome | Seconds |",
        "|---|---|---|",
    ]
    lines += [f"| `{name}` | {outcome} | {secs:.1f} |" for name, outcome, secs in _results]
    shots = sorted(SCREENSHOTS.glob("*.png"))
    if shots:
        lines += ["", "## Key screens", ""]
        lines += [f"![{p.stem}](screenshots/{p.name})" for p in shots]
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
