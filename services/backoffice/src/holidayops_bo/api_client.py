"""HTTP client for the business API, acting as the logged-in user (RS256 JWT).

All business writes from the back-office go through here: Django never writes to `ops`.
"""

import uuid
from typing import Any

import httpx
from django.conf import settings

from holidayops_bo.accounts.jwt import issue_for
from holidayops_bo.accounts.models import User

# Version of the business API this client speaks (ADR 024); paths below are relative to it.
API_PREFIX = "/v1"
# Path segments that come from a posted form are looked up in tables of constants, never
# interpolated as given: "../" or "/" cannot steer the call to another endpoint (CodeQL
# py/partial-ssrf). Finding codes are R000..R999 (the rules engine uses R000..R022).
FINDING_CODES = {f"R{n:03d}": f"R{n:03d}" for n in range(1000)}
REVIEW_VERDICTS = {"validate": "validate", "reject": "reject"}


def _id(value: uuid.UUID) -> str:
    """A request or task id as a path segment: re-parsed, so only a canonical UUID goes out."""
    return str(uuid.UUID(str(value)))


class ApiError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(f"API error {status_code}: {detail}")
        self.status_code = status_code
        self.detail = detail


class ApiClient:
    def __init__(self, user: User, http: httpx.Client | None = None) -> None:
        self._user = user
        self._http = http or httpx.Client(
            base_url=settings.API_BASE_URL, timeout=settings.API_TIMEOUT_SECONDS
        )

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        headers = {"Authorization": f"Bearer {issue_for(self._user)}"}
        try:
            response = self._http.request(method, API_PREFIX + path, headers=headers, **kwargs)
        except httpx.HTTPError as exc:
            raise ApiError(503, "business API unreachable") from exc
        if response.status_code >= 400:
            try:
                detail = str(response.json().get("detail", response.text))
            except ValueError:
                detail = response.text
            raise ApiError(response.status_code, detail)
        return response.json()

    # ------------------------------------------------------------------ tasks
    def update_task(self, task_id: uuid.UUID, **changes: Any) -> dict[str, Any]:
        result: dict[str, Any] = self._request("PATCH", f"/tasks/{_id(task_id)}", json=changes)
        return result

    # ------------------------------------------------------------------ stats
    def headcounts(self, date_from: str, date_to: str) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = self._request(
            "GET", "/stats/headcounts", params={"date_from": date_from, "date_to": date_to}
        )
        return result

    # ------------------------------------------------------------------ requests
    def list_requests(self, status: str | None = None) -> list[dict[str, Any]]:
        params = {"status": status} if status else {}
        result: list[dict[str, Any]] = self._request("GET", "/requests", params=params)
        return result

    def get_request(self, request_id: uuid.UUID) -> dict[str, Any]:
        # The API decides the health view and audits every health read.
        result: dict[str, Any] = self._request("GET", f"/requests/{_id(request_id)}")
        return result

    def review_request(
        self, request_id: uuid.UUID, verdict: str, note: str, category: str | None = None
    ) -> dict[str, Any]:
        segment = REVIEW_VERDICTS.get(verdict)
        if segment is None:
            raise ValueError(verdict)
        body: dict[str, Any] = {"note": note or None}
        if verdict == "validate" and category:
            body["category"] = category
        result: dict[str, Any] = self._request(
            "POST", f"/requests/{_id(request_id)}/{segment}", json=body
        )
        return result

    def correct_request(
        self, request_id: uuid.UUID, fields: dict[str, Any], note: str
    ) -> dict[str, Any]:
        body = {"fields": fields, "note": note}
        path = f"/requests/{_id(request_id)}/correct"
        result: dict[str, Any] = self._request("POST", path, json=body)
        return result

    def clear_finding(self, request_id: uuid.UUID, code: str, reason: str) -> dict[str, Any]:
        segment = FINDING_CODES.get(code)
        if segment is None:
            raise ValueError("unknown finding code")
        path = f"/requests/{_id(request_id)}/findings/{segment}/clear"
        result: dict[str, Any] = self._request("POST", path, json={"reason": reason})
        return result
