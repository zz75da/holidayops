"""Back-office response headers: CSP, Permissions-Policy, no wildcard CORS on static files.

Found by the ZAP baseline in CI (Medium: CSP header not set; Medium: cross-domain
misconfiguration, WhiteNoise's default ``Access-Control-Allow-Origin: *``).
"""

import re

import pytest
from django.conf import settings
from django.test import Client

from holidayops_bo.security import CONTENT_SECURITY_POLICY, PERMISSIONS_POLICY

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("path", ["/login/", "/robots.txt", "/admin/login/"])
def test_every_answer_carries_csp_and_permissions_policy(client: Client, path: str) -> None:
    response = client.get(path)
    assert response["Content-Security-Policy"] == CONTENT_SECURITY_POLICY
    assert response["Permissions-Policy"] == PERMISSIONS_POLICY


def test_csp_allows_no_inline_code_no_eval_and_no_framing() -> None:
    directives = dict(d.strip().split(" ", 1) for d in CONTENT_SECURITY_POLICY.split(";"))
    assert directives["default-src"] == "'self'"
    assert directives["script-src"] == "'self'"
    assert directives["style-src"] == "'self'"
    assert directives["frame-ancestors"] == "'none'"
    assert directives["object-src"] == "'none'"
    assert "unsafe" not in CONTENT_SECURITY_POLICY


def test_pages_hold_no_inline_script_or_style(client: Client) -> None:
    html = client.get("/login/").content.decode()
    assert not re.search(r"<script(?![^>]*\bsrc=)", html)
    assert "<style" not in html and " style=" not in html
    assert '"includeIndicatorStyles": false' in html  # htmx would inject a <style> otherwise


def test_static_files_are_not_shared_with_every_origin() -> None:
    assert settings.WHITENOISE_ALLOW_ALL_ORIGINS is False
