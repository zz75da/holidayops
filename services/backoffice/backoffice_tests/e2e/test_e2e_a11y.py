"""axe-core on the Requests screen: no serious or critical WCAG violation (list and detail)."""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from axe_playwright_python.sync_playwright import Axe

from holidayops_core.domain.enums import Role

from .conftest import Login

pytestmark = pytest.mark.django_db(transaction=True)

BLOCKING = {"serious", "critical"}


def _blocking(results: Any) -> list[str]:
    return [
        f"{v['id']} ({v['impact']}): {v['help']} -> {[n['target'] for n in v['nodes']][:3]}"
        for v in results.response["violations"]
        if v.get("impact") in BLOCKING
    ]


@pytest.mark.parametrize("path", ["list", "en-004", "adv-011", "de-001"])
def test_requests_screen_has_no_serious_accessibility_violation(
    login: Login, url: Callable[[str], str], demo: dict[str, uuid.UUID], path: str
) -> None:
    page = login(Role.RESERVATIONS)
    page.goto(url("/requests/" if path == "list" else f"/requests/{demo[path]}/"))
    assert _blocking(Axe().run(page)) == []
