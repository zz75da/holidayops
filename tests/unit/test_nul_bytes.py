"""NUL (0x00) in a query string or a JSON body: a 422 at the door, never a 500 from PostgreSQL."""

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from holidayops_api.security.input import nul_locations, reject_nul_bytes


class Body(BaseModel):
    name: str
    tags: list[str] = []


def _app() -> FastAPI:
    app = FastAPI(dependencies=[Depends(reject_nul_bytes)])

    @app.post("/items")
    async def create(body: Body, q: str | None = None) -> dict[str, str]:
        return {"name": body.name}

    return app


def test_nul_locations_walk_values_and_keys() -> None:
    data = {"a": "ok", "b": ["x", "y\x00"], "c\x00": 1, "d": {"e": "\x00"}}
    assert nul_locations(data) == [("b", 1), ("c\x00",), ("d", "e")]
    assert nul_locations({"a": "fine", "n": 3, "z": None}) == []


def test_clean_request_passes() -> None:
    r = TestClient(_app()).post("/items?q=fine", json={"name": "KOP", "tags": ["a"]})
    assert r.status_code == 200 and r.json() == {"name": "KOP"}


def test_nul_in_json_body_is_a_422_without_echoing_the_value() -> None:
    r = TestClient(_app()).post("/items", json={"name": "K\x00P", "tags": ["a", "\x00"]})
    assert r.status_code == 422
    detail = r.json()["detail"]
    assert [d["loc"] for d in detail] == [["body", "name"], ["body", "tags", 1]]
    assert all(d["type"] == "string_nul" and d["input"] is None for d in detail)


def test_nul_in_query_string_is_a_422() -> None:
    r = TestClient(_app()).post("/items?q=a%00b", json={"name": "KOP"})
    assert r.status_code == 422
    assert r.json()["detail"][0]["loc"] == ["query", "q"]


def test_malformed_json_is_left_to_the_normal_validation() -> None:
    r = TestClient(_app()).post(
        "/items", content=b'{"name": "\\u0000', headers={"content-type": "application/json"}
    )
    assert r.status_code == 422
    assert r.json()["detail"][0]["type"] == "json_invalid"
