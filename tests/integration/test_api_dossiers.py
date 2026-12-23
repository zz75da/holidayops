"""Dossiers, the audited health view, tasks and anonymous headcounts."""

from datetime import date, timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from conftest import TokenFactory
from holidayops_core.domain.enums import Role
from tests.support.queries import audit_events, dossier_by_camp

TODAY = date.today()


def new_dossier(camp: str = "BAO", start_in: int = 30) -> dict[str, Any]:
    start = TODAY + timedelta(days=start_in)
    return {
        "client": {"full_name": "Test Client", "email": "test.client@example.org", "country": "FR"},
        "channel_code": "DIRECT",
        "travellers": [{"full_name": "A", "age_years": 40}, {"full_name": "B", "age_years": 9}],
        "segments": [
            {
                "kind": "stay",
                "camp_code": camp,
                "room_type_code": "FAM",
                "start_date": start.isoformat(),
                "end_date": (start + timedelta(days=3)).isoformat(),
                "pax_adults": 1,
                "pax_children": 1,
            }
        ],
    }


def test_reservations_creates_dossier(
    client: TestClient, auth_headers: TokenFactory, db: Session
) -> None:
    r = client.post("/v1/dossiers", json=new_dossier(), headers=auth_headers(Role.RESERVATIONS))
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["reference"].startswith(f"SO-{(TODAY + timedelta(days=30)).year}-")
    assert (body["adults"], body["children"]) == (1, 1)
    assert body["camp_codes"] == ["BAO"]
    assert body["status"] == "draft"
    assert any(e.entity_id == body["id"] for e in audit_events(db, "dossier.edit"))


def test_camp_manager_limited_to_own_camp(client: TestClient, auth_headers: TokenFactory) -> None:
    headers = auth_headers(Role.CAMP_MANAGER, ["KOP"])
    assert client.post("/v1/dossiers", json=new_dossier("KOP"), headers=headers).status_code == 201
    assert client.post("/v1/dossiers", json=new_dossier("BAO"), headers=headers).status_code == 403


def test_create_dossier_validation(client: TestClient, auth_headers: TokenFactory) -> None:
    headers = auth_headers(Role.RESERVATIONS)
    bad_channel = {**new_dossier(), "channel_code": "NOPE"}
    assert client.post("/v1/dossiers", json=bad_channel, headers=headers).status_code == 422
    bad_room = new_dossier()
    bad_room["segments"][0]["room_type_code"] = "NOPE"
    assert client.post("/v1/dossiers", json=bad_room, headers=headers).status_code == 422
    reversed_dates = new_dossier()
    reversed_dates["segments"][0]["end_date"] = TODAY.isoformat()
    assert client.post("/v1/dossiers", json=reversed_dates, headers=headers).status_code == 422


def test_dossier_list_scoped(client: TestClient, auth_headers: TokenFactory) -> None:
    kop = client.get("/v1/dossiers", headers=auth_headers(Role.FNB, ["KOP"])).json()
    assert kop and all("KOP" in d["camp_codes"] for d in kop)
    everything = client.get("/v1/dossiers", headers=auth_headers(Role.FINANCE)).json()
    assert len(everything) >= 3


def test_fnb_full_health_inside_window_is_audited(
    client: TestClient, db: Session, auth_headers: TokenFactory
) -> None:
    dossier = dossier_by_camp(db, "KOP")  # arrives in 3 days: window open
    r = client.get(
        f"/v1/dossiers/{dossier.id}/health",
        headers=auth_headers(Role.FNB, ["KOP"], subject="fnb.kop"),
    )
    assert r.status_code == 200
    body = r.json()
    assert body["view"] == "full"
    allergic = [t for t in body["travellers"] if t["items"]]
    assert allergic[0]["items"][0] == {
        "kind": "allergy",
        "label": "peanut",
        "severity": "anaphylactic",
        "notes": "Carries an adrenaline auto-injector.",
    }
    event = [e for e in audit_events(db, "health.view") if e.entity_id == str(dossier.id)][-1]
    assert (event.actor, event.actor_role, event.outcome) == ("fnb.kop", "fnb", "full")
    assert "peanut" not in str(event.payload)


def test_fnb_flag_only_outside_window(
    client: TestClient, db: Session, auth_headers: TokenFactory
) -> None:
    dossier = dossier_by_camp(db, "CRT")  # arrives in 60 days: window closed
    r = client.get(f"/v1/dossiers/{dossier.id}/health", headers=auth_headers(Role.FNB, ["CRT"]))
    assert r.status_code == 200
    body = r.json()
    assert body["view"] == "flag"
    assert [t["dietary_check_required"] for t in body["travellers"]].count(True) == 1
    assert all(t["items"] is None for t in body["travellers"])


def test_housekeeping_flag_and_guest_relations_denied(
    client: TestClient, db: Session, auth_headers: TokenFactory
) -> None:
    dossier = dossier_by_camp(db, "KOP")
    hk = client.get(
        f"/v1/dossiers/{dossier.id}/health", headers=auth_headers(Role.HOUSEKEEPING, ["KOP"])
    )
    assert hk.json()["view"] == "flag"
    gr = client.get(
        f"/v1/dossiers/{dossier.id}/health",
        headers=auth_headers(Role.GUEST_RELATIONS, subject="guest"),
    )
    assert gr.status_code == 403
    denied = [e for e in audit_events(db, "health.view") if e.actor == "guest"]
    assert denied and denied[-1].outcome == "denied"


def test_task_update_and_department_guard(client: TestClient, auth_headers: TokenFactory) -> None:
    tasks = client.get("/v1/tasks", headers=auth_headers(Role.CAMP_MANAGER, ["KOP"])).json()
    hk_task = next(t for t in tasks if t["department"] == "housekeeping")
    fnb = auth_headers(Role.FNB, ["KOP"])
    assert (
        client.patch(f"/v1/tasks/{hk_task['id']}", json={"status": "done"}, headers=fnb).status_code
        == 403
    )
    hk = auth_headers(Role.HOUSEKEEPING, ["KOP"])
    r = client.patch(
        f"/v1/tasks/{hk_task['id']}",
        json={"status": "in_progress", "assignee": "Amani"},
        headers=hk,
    )
    assert r.status_code == 200
    assert (r.json()["status"], r.json()["assignee"]) == ("in_progress", "Amani")


def test_task_filters(client: TestClient, auth_headers: TokenFactory) -> None:
    headers = auth_headers(Role.RESERVATIONS)
    rows = client.get(
        "/v1/tasks", params={"camp": "KOP", "department": "fnb", "status": "todo"}, headers=headers
    ).json()
    assert rows and all(
        (t["camp_code"], t["department"], t["status"]) == ("KOP", "fnb", "todo") for t in rows
    )
    critical = [t for t in rows if t["priority"] == "critical"]
    assert critical[0]["contains_health_ref"] is True
    assert "peanut" not in critical[0]["title"]  # task titles never carry health details


def test_headcounts_are_aggregated(client: TestClient, auth_headers: TokenFactory) -> None:
    r = client.get(
        "/v1/stats/headcounts",
        params={
            "date_from": TODAY.isoformat(),
            "date_to": (TODAY + timedelta(days=30)).isoformat(),
        },
        headers=auth_headers(Role.PURCHASING),
    )
    assert r.status_code == 200
    kop = [row for row in r.json() if row["camp_code"] == "KOP"]
    # Hartmann family: 4 nights from today+3 (check-out today+7), 2 adults + 2 children.
    assert [row["night"] for row in kop] == [
        (TODAY + timedelta(days=n)).isoformat() for n in range(3, 7)
    ]
    assert {(row["adults"], row["children"]) for row in kop} == {(2, 2)}


def test_headcounts_range_checks(client: TestClient, auth_headers: TokenFactory) -> None:
    headers = auth_headers(Role.PURCHASING)
    backwards = {"date_from": TODAY.isoformat(), "date_to": (TODAY - timedelta(days=1)).isoformat()}
    too_long = {
        "date_from": TODAY.isoformat(),
        "date_to": (TODAY + timedelta(days=400)).isoformat(),
    }
    for params in (backwards, too_long):
        assert client.get("/v1/stats/headcounts", params=params, headers=headers).status_code == 422


def test_unknown_ids_are_404(client: TestClient, auth_headers: TokenFactory) -> None:
    headers = auth_headers(Role.RESERVATIONS)
    missing = "00000000-0000-0000-0000-000000000000"
    assert client.get(f"/v1/dossiers/{missing}", headers=headers).status_code == 404
    assert (
        client.patch(
            f"/v1/tasks/{missing}", json={}, headers=auth_headers(Role.CAMP_MANAGER, ["KOP"])
        ).status_code
        == 404
    )


def test_nul_byte_in_a_dossier_is_refused_not_a_500(
    client: TestClient, auth_headers: TokenFactory
) -> None:
    """Found by the contract fuzzer: a NUL camp code reached PostgreSQL (DataError, 500)."""
    body = new_dossier()
    body["segments"][0]["camp_code"] = "\x00"
    r = client.post("/v1/dossiers", json=body, headers=auth_headers(Role.RESERVATIONS))
    assert r.status_code == 422
    assert r.json()["detail"][0]["loc"] == ["body", "segments", 0, "camp_code"]
