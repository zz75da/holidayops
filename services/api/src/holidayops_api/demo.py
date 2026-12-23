"""Demo requests for the Requests screen and the E2E suite (``holidayops-api demo-requests``).

Loads ``demo_requests.json``: request bodies built from recorded model answers by
``python -m holidayops_core.evaluation --offline demo-requests`` (synthetic emails, no model run
here). Idempotent: an email already ingested (same message id) is skipped. Like ``seed``, an
operator command: it writes no audit event (no user acted).
"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from holidayops_api.models import Camp
from holidayops_api.routers.requests import already_ingested, store_request
from holidayops_api.schemas import RequestCreate

DEMO_FILE = Path(__file__).with_name("demo_requests.json")


@dataclass(frozen=True)
class DemoLoad:
    created: int
    skipped: int


def demo_bodies(path: Path = DEMO_FILE) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    bodies: list[dict[str, Any]] = data["requests"]
    return bodies


def load_demo_requests(session: Session, path: Path = DEMO_FILE) -> DemoLoad:
    created = skipped = 0
    for raw in demo_bodies(path):
        body = RequestCreate.model_validate(raw)
        if already_ingested(session, body.email.message_id):
            skipped += 1
            continue
        camp = None
        if body.camp_code:
            camp = session.scalar(select(Camp).where(Camp.code == body.camp_code))
            if camp is None:
                raise ValueError(f"unknown camp {body.camp_code!r}: run `seed` first")
        store_request(session, body, camp)
        created += 1
    session.flush()
    return DemoLoad(created, skipped)
