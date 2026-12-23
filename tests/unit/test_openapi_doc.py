"""The committed OpenAPI document matches the code, and breaking changes need a changelog."""

import copy
from typing import Any

from holidayops_api import openapi_doc

DOC: dict[str, Any] = {
    "info": {"version": "0.1.0"},
    "paths": {
        "/v1/items": {
            "get": {
                "parameters": [{"in": "query", "name": "camp", "required": False}],
                "responses": {"200": {}, "401": {}},
            }
        }
    },
    "components": {"schemas": {"Item": {"properties": {"id": {}, "name": {}}, "required": ["id"]}}},
}


def test_committed_document_matches_the_code() -> None:
    assert openapi_doc.check() == []


def test_generation_is_deterministic() -> None:
    assert openapi_doc.render(openapi_doc.generate()) == openapi_doc.render(openapi_doc.generate())


def test_additions_are_not_breaking() -> None:
    new = copy.deepcopy(DOC)
    new["paths"]["/v1/items"]["post"] = {"responses": {"201": {}}}
    new["components"]["schemas"]["Item"]["properties"]["extra"] = {}
    new["paths"]["/v1/items"]["get"]["responses"]["404"] = {}
    assert openapi_doc.breaking_changes(DOC, new) == []


def test_each_kind_of_break_is_found() -> None:
    new = copy.deepcopy(DOC)
    get = new["paths"]["/v1/items"]["get"]
    get["parameters"] = [{"in": "query", "name": "camp", "required": True}]
    del get["responses"]["200"]
    item = new["components"]["schemas"]["Item"]
    del item["properties"]["name"]
    item["required"] = ["id", "other"]
    found = openapi_doc.breaking_changes(DOC, new)
    assert "GET /v1/items: parameter now required: query:camp" in found
    assert "GET /v1/items: success response removed: 200" in found
    assert "Item: property removed: name" in found
    assert "Item: property now required: other" in found
    assert openapi_doc.breaking_changes(DOC, {"info": {}, "paths": {}}) == [
        "operation removed: GET /v1/items",
        "schema removed: Item",
    ]


def test_breaking_change_needs_new_version_and_changelog() -> None:
    new = copy.deepcopy(DOC)
    del new["paths"]["/v1/items"]
    assert openapi_doc.check_against_base(DOC, new, "")  # same version, no entry
    new["info"]["version"] = "0.2.0"
    assert openapi_doc.check_against_base(DOC, new, "# c\n\n## 0.2.0\n\nAdded things.\n")
    ok = "# c\n\n## 0.2.0 (Breaking)\n\nItems endpoint removed.\n"
    assert openapi_doc.check_against_base(DOC, new, ok) == []


def test_non_breaking_change_needs_no_entry() -> None:
    new = copy.deepcopy(DOC)
    new["paths"]["/v1/other"] = {"get": {"responses": {"200": {}}}}
    assert openapi_doc.check_against_base(DOC, new, "") == []
