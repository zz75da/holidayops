"""API contract (Schemathesis): every /v1 operation, in-process over ASGI, against its OpenAPI.

Checks: all of Schemathesis' defaults (no 5xx, responses that match their schema, documented
status codes, content types and headers, negative data rejected...) except one:
``positive_data_acceptance``. Business rules rightly answer 422 to some requests the schema
accepts (a camp code that does not exist, an R015 clearance reason under 10 characters, an
unknown sales channel); that 422 is documented (``ERROR_RESPONSES``) and checked for its schema.
Generated inputs, bounded number of examples per operation; the database is the session's test
database inside a rolled-back transaction.
"""

import pytest
import schemathesis
from fastapi import FastAPI
from hypothesis import HealthCheck, settings
from schemathesis.specs.openapi.checks import positive_data_acceptance

from conftest import TokenFactory
from holidayops_core.domain.enums import Role


@pytest.fixture
def api_schema(app: FastAPI) -> schemathesis.BaseSchema:
    return schemathesis.openapi.from_asgi("/openapi.json", app)


schema = schemathesis.pytest.from_fixture("api_schema")


@schema.parametrize()
@settings(max_examples=20, deadline=None, suppress_health_check=list(HealthCheck))
def test_api_contract(case: schemathesis.Case, auth_headers: TokenFactory) -> None:
    case.call_and_validate(
        headers=auth_headers(Role.RESERVATIONS), excluded_checks=[positive_data_acceptance]
    )
