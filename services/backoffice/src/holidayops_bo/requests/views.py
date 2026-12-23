"""Requests screen: list, split view (email | fields, findings, health), review actions.

Every read and write goes through the business API as the logged-in user, so the API
decides what the role may see (the email body and health items only with the full health
view) and audits every health read. Django adds no data of its own here.
"""

import uuid
from typing import Any, cast

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from holidayops_bo.accounts.models import User
from holidayops_bo.api_client import ApiClient, ApiError
from holidayops_bo.permissions import principal_of
from holidayops_bo.requests.highlight import segments
from holidayops_core.domain.enums import RequestCategory
from holidayops_core.extraction.canonical import CANONICAL_TEXT_VERSION
from holidayops_core.extraction.injection import TAINTED
from holidayops_core.extraction.schema import FIELD_NAMES
from holidayops_core.permissions.actions import Action
from holidayops_core.permissions.policy import can, is_allowed

STATUSES = ("needs_review", "validated", "rejected")
STATUS_TABS = [(s, s.replace("_", " ").capitalize()) for s in STATUSES]
INT_FIELDS = frozenset({"adults", "children"})
# Below this confidence a field is marked "check" in the screen (same buckets as the
# calibration report: under 0.85 the value is not exactly grounded).
LOW_CONFIDENCE = 0.85


def _client(request: HttpRequest) -> ApiClient:
    return ApiClient(cast(User, request.user))


def _api_failure(request: HttpRequest, exc: ApiError, template: str) -> HttpResponse:
    if exc.status_code == 404:
        raise Http404(exc.detail) from exc
    if exc.status_code == 403:
        return render(request, "requests/denied.html", {"detail": exc.detail}, status=403)
    return render(request, template, {"api_error": exc.detail}, status=502)


@login_required
def request_list(request: HttpRequest) -> HttpResponse:
    principal = principal_of(request)
    if not can(principal, Action.REQUEST_VIEW):
        return render(request, "requests/denied.html", {}, status=403)
    status = request.GET.get("status", "needs_review")
    status = status if status in STATUSES else "needs_review"
    try:
        rows = _client(request).list_requests(status)
    except ApiError as exc:
        return _api_failure(request, exc, "requests/list.html")
    return render(
        request,
        "requests/list.html",
        {"rows": rows, "status": status, "statuses": STATUS_TABS},
    )


def _field_rows(extraction: dict[str, Any]) -> list[dict[str, Any]]:
    stored = extraction.get("fields") if isinstance(extraction.get("fields"), dict) else {}
    corrections = extraction.get("corrections") or {}
    rows = []
    for name in FIELD_NAMES:
        f = stored.get(name) if isinstance(stored, dict) else None
        f = f if isinstance(f, dict) else {}
        confidence = f.get("confidence")
        issues = list(f.get("issues") or [])
        rows.append(
            {
                "name": name,
                "value": f.get("value"),
                "quote": f.get("quote"),
                "confidence": confidence,
                "low": confidence is not None and confidence < LOW_CONFIDENCE,
                "tainted": TAINTED in issues,
                "issues": [i for i in issues if i != TAINTED],
                "correction": corrections.get(name),
                "input_type": "number" if name in INT_FIELDS else "text",
            }
        )
    return rows


def _spans(
    extraction: dict[str, Any], health: list[dict[str, Any]]
) -> list[tuple[int, int, str, str]]:
    spans: list[tuple[int, int, str, str]] = []
    fields = extraction.get("fields")
    for name, f in (fields if isinstance(fields, dict) else {}).items():
        if (
            isinstance(f, dict)
            and isinstance(f.get("start"), int)
            and isinstance(f.get("end"), int)
        ):
            spans.append((f["start"], f["end"], "field", name))
    for item in health:
        if isinstance(item.get("start"), int) and isinstance(item.get("end"), int):
            spans.append((item["start"], item["end"], "health", str(item.get("kind", "health"))))
    for pair in extraction.get("injection_spans") or []:
        if isinstance(pair, list) and len(pair) == 2 and all(isinstance(p, int) for p in pair):
            spans.append((pair[0], pair[1], "injection", "text aimed at an AI"))
    return spans


def detail_context(request: HttpRequest, req: dict[str, Any]) -> dict[str, Any]:
    extraction: dict[str, Any] = req.get("extraction") or {}
    health: list[dict[str, Any]] = req.get("health") or []
    findings = [f for f in extraction.get("findings") or [] if isinstance(f, dict)]
    clearances = extraction.get("clearances") or {}
    for f in findings:
        f["cleared"] = clearances.get(f.get("code"))
    body = req.get("body_text")
    principal = principal_of(request)
    category_fix = (extraction.get("corrections") or {}).get("category")
    same_text = extraction.get("text_version", CANONICAL_TEXT_VERSION) == CANONICAL_TEXT_VERSION
    return {
        # Category is advisory: prefilled when known, otherwise the reviewer must choose.
        "category_missing": bool(req.get("category_missing")),
        "category_current": None
        if req.get("category_missing")
        else (category_fix or {}).get("to") or req.get("category"),
        "req": req,
        "fields": _field_rows(extraction),
        "findings": findings,
        "uncleared": [
            f["code"] for f in findings if f.get("level") == "blocker" and not f["cleared"]
        ],
        "tasks": extraction.get("tasks") or [],
        "needs_confirmation": bool(extraction.get("needs_confirmation")),
        "inquiry_only": bool(extraction.get("inquiry_only")),
        "kept_health": [h for h in health if "reason" not in h],
        "set_aside": [h for h in health if "reason" in h],
        # Offsets are only meaningful in the canonical text they were measured in (ADR 026);
        # payloads from before the version key carry version 1 implicitly.
        "segments": segments(body, _spans(extraction, health) if same_text else [])
        if body
        else None,
        "text_version_unknown": bool(body) and not same_text,
        "can_review": req.get("status") == "needs_review"
        and is_allowed(principal, Action.REQUEST_VALIDATE, camp=req.get("camp_code")),
        "categories": [c.value for c in RequestCategory],
    }


@login_required
def request_detail(request: HttpRequest, request_id: uuid.UUID) -> HttpResponse:
    try:
        req = _client(request).get_request(request_id)
    except ApiError as exc:
        return _api_failure(request, exc, "requests/detail.html")
    return render(request, "requests/detail.html", detail_context(request, req))


def _corrections(request: HttpRequest, req: dict[str, Any]) -> dict[str, Any] | None:
    """Changed values from the correction form (empty inputs are left unchanged); None when
    an input is invalid (the error message is already queued)."""
    current = {row["name"]: row["value"] for row in _field_rows(req.get("extraction") or {})}
    out: dict[str, Any] = {}
    for name in FIELD_NAMES:
        raw = request.POST.get(f"field_{name}", "").strip()
        if not raw:
            continue
        value: Any = raw
        if name in INT_FIELDS:
            try:
                value = int(raw)
            except ValueError:
                messages.error(request, f"{name}: a whole number is expected.")
                return None
        if value != current.get(name):
            out[name] = value
    return out


@login_required
@require_POST
def request_action(request: HttpRequest, request_id: uuid.UUID, action: str) -> HttpResponse:
    client = _client(request)
    note = request.POST.get("note", "").strip()
    try:
        if action in ("validate", "reject"):
            category = request.POST.get("category", "").strip() or None
            client.review_request(request_id, action, note, category)
            messages.success(
                request, f"Request {'validated' if action == 'validate' else 'rejected'}."
            )
            return redirect("requests:list")
        if action == "correct":
            fields = _corrections(request, client.get_request(request_id))
            if not fields:
                if fields is not None:  # None: an invalid input, message already queued
                    messages.error(request, "No corrected value: change at least one field.")
                return redirect("requests:detail", request_id=request_id)
            client.correct_request(request_id, fields, note)
            messages.success(request, f"Corrected ({', '.join(sorted(fields))}) and validated.")
            return redirect("requests:list")
        if action == "clear":
            code = request.POST.get("code", "")
            try:
                client.clear_finding(request_id, code, request.POST.get("reason", ""))
                messages.success(request, f"{code} cleared; the reason is recorded.")
            except ValueError:
                messages.error(request, "Unknown finding code.")
            return redirect("requests:detail", request_id=request_id)
    except ApiError as exc:
        if exc.status_code in (403, 404):
            return _api_failure(request, exc, "requests/detail.html")
        messages.error(request, exc.detail)
        return redirect("requests:detail", request_id=request_id)
    raise Http404("unknown action")
