"""Refuse NUL (0x00) in a query string or a JSON body with a 422.

PostgreSQL text cannot hold NUL: without this check such a value reaches the database and
the driver raises ``DataError``, a 500. Found by the contract fuzzer on ``POST /v1/dossiers``.
One check on the whole ``/v1`` router keeps every current and future route covered; every
``/v1`` route already documents its 422. The offending value is never echoed back.
"""

import json
from typing import Any

from fastapi import Request
from fastapi.exceptions import RequestValidationError

NUL = "\x00"
Location = tuple[str | int, ...]


def nul_locations(value: Any, path: Location = ()) -> list[Location]:
    """Paths of every string (value or key) that contains NUL, in document order."""
    if isinstance(value, str):
        return [path] if NUL in value else []
    found: list[Location] = []
    if isinstance(value, dict):
        for key, item in value.items():
            if NUL in key:
                found.append((*path, key))
            found += nul_locations(item, (*path, key))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            found += nul_locations(item, (*path, index))
    return found


def _error(loc: Location) -> dict[str, Any]:
    return {"type": "string_nul", "loc": loc, "msg": "NUL character not allowed", "input": None}


async def reject_nul_bytes(request: Request) -> None:
    errors = [
        _error(("query", key))
        for key, value in request.query_params.multi_items()
        if NUL in key or NUL in value
    ]
    body = await request.body()  # Starlette caches it: the route reads the same bytes
    if b"\\u0000" in body or b"\x00" in body:
        try:
            data = json.loads(body)
        except ValueError:
            data = None  # not JSON: FastAPI's own validation answers
        errors += [_error(("body", *loc)) for loc in nul_locations(data)]
    if errors:
        raise RequestValidationError(errors)
