"""Locust users for the load test (``infra/load/run_load.py`` prepares the context).

Staff read the main screens' endpoints; the worker posts new requests (the main write path)
and purchasing updates a lead time. Every request is named by its route so the budget check
can tell reads from writes. Needs only locust and the standard library: no project import.
"""

import json
import os
import random
import uuid
from pathlib import Path
from typing import Any

from locust import HttpUser, between, task

CONTEXT: dict[str, Any] = json.loads(Path(os.environ["LOAD_CONTEXT"]).read_text(encoding="utf-8"))


def _auth(role: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {CONTEXT['tokens'][role]}"}


class Staff(HttpUser):
    """A back-office user: mostly reads, like the screens."""

    weight = 9
    wait_time = between(0.5, 1.5)

    @task(4)
    def requests_list(self) -> None:
        self.client.get("/v1/requests", headers=_auth("reservations"), name="GET /v1/requests")

    @task(2)
    def request_detail(self) -> None:
        request_id = random.choice(CONTEXT["request_ids"])
        self.client.get(
            f"/v1/requests/{request_id}",
            headers=_auth("reservations"),
            name="GET /v1/requests/{id}",
        )

    @task(2)
    def dossiers(self) -> None:
        self.client.get("/v1/dossiers", headers=_auth("reservations"), name="GET /v1/dossiers")

    @task(1)
    def dossier_detail(self) -> None:
        dossier_id = random.choice(CONTEXT["dossier_ids"])
        self.client.get(
            f"/v1/dossiers/{dossier_id}",
            headers=_auth("reservations"),
            name="GET /v1/dossiers/{id}",
        )

    @task(2)
    def task_list(self) -> None:
        self.client.get("/v1/tasks", headers=_auth("housekeeping"), name="GET /v1/tasks")

    @task(1)
    def headcounts(self) -> None:
        self.client.get(
            "/v1/stats/headcounts",
            params={"date_from": CONTEXT["date_from"], "date_to": CONTEXT["date_to"]},
            headers=_auth("purchasing"),
            name="GET /v1/stats/headcounts",
        )

    @task(1)
    def lead_time(self) -> None:
        self.client.put(
            "/v1/purchasing/lead-times",
            json={"diet_code": "vegetarian", "lead_days": random.randint(2, 9)},
            headers=_auth("purchasing"),
            name="PUT /v1/purchasing/lead-times",
        )


class Worker(HttpUser):
    """The email worker: posts extracted requests (a unique message id each time)."""

    weight = 1
    wait_time = between(1, 3)

    @task
    def create_request(self) -> None:
        body = json.loads(json.dumps(random.choice(CONTEXT["request_bodies"])))
        body["email"]["message_id"] = f"<load-{uuid.uuid4()}@load.example.org>"
        self.client.post(
            "/v1/requests",
            json=body,
            headers={"X-API-Key": CONTEXT["worker_key"]},
            name="POST /v1/requests",
        )
