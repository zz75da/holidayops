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
        result: dict[str, Any] = self._request("PATCH", f"/tasks/{task_id}", json=changes)
        return result

    # ------------------------------------------------------------------ stats
    def headcounts(self, date_from: str, date_to: str) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = self._request(
            "GET", "/stats/headcounts", params={"date_from": date_from, "date_to": date_to}
        )
        return result

    # ------------------------------------------------------------------ dossiers
    def dossier_health(self, dossier_id: uuid.UUID) -> dict[str, Any]:
        result: dict[str, Any] = self._request("GET", f"/dossiers/{dossier_id}/health")
        return result
