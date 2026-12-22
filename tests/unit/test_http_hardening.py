"""API HTTP hardening: request-size limit (with and without Content-Length) and headers."""

from collections.abc import Iterator

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from holidayops_api.security.http import MAX_BODY_BYTES, RequestSizeLimit, SecurityHeaders


def _app(max_bytes: int = 100) -> FastAPI:
    app = FastAPI()

    @app.post("/echo")
    async def echo(request: Request) -> dict[str, int]:
        return {"size": len(await request.body())}

    @app.get("/docs-like")
    async def docs_like() -> dict[str, str]:
        return {"ok": "yes"}

    app.add_middleware(RequestSizeLimit, max_bytes=max_bytes)
    app.add_middleware(SecurityHeaders)
    return app


def test_small_body_passes_with_security_headers() -> None:
    r = TestClient(_app()).post("/echo", content=b"x" * 100)
    assert r.status_code == 200
    assert r.json() == {"size": 100}
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["cache-control"] == "no-store"
    assert "default-src 'none'" in r.headers["content-security-policy"]


def test_declared_oversized_body_is_refused_before_reading() -> None:
    r = TestClient(_app()).post("/echo", content=b"x" * 101)
    assert r.status_code == 413
    assert r.headers["x-content-type-options"] == "nosniff"  # headers on the refusal too


def test_chunked_oversized_body_is_refused() -> None:
    def chunks() -> Iterator[bytes]:
        for _ in range(5):
            yield b"x" * 40

    r = TestClient(_app()).post("/echo", content=chunks())  # no Content-Length
    assert r.status_code == 413


def test_invalid_content_length_is_refused() -> None:
    r = TestClient(_app()).post("/echo", content=b"x", headers={"content-length": "abc"})
    assert r.status_code in (400, 413)


def test_docs_pages_keep_their_scripts() -> None:
    app = _app()

    @app.get("/docs")
    async def docs() -> dict[str, str]:
        return {}

    r = TestClient(app).get("/docs")
    assert "content-security-policy" not in r.headers
    assert r.headers["x-frame-options"] == "DENY"


def test_limit_covers_the_largest_legitimate_email() -> None:
    assert MAX_BODY_BYTES >= 4 * 100_000 + 10_000
