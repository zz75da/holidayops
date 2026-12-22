# ADR 004: Django: own schema, read-only business models

**Status:** Accepted (phase 1)

## Context

Django is required for authentication, roles and the internal UI; FastAPI owns business logic.

## Decision

Django's tables (users, sessions, admin log, migrations) live in the `backoffice` schema
(`search_path=backoffice`). Business tables are mirrored by `managed = False` models with
explicit `"ops"."table"` names; their `save()`/`delete()` raise. All business writes go through
`holidayops_bo.api_client.ApiClient`, which calls FastAPI with the user's JWT.
Business tables are not shown in Django admin (unfold is used for users/roles only).

## Consequences

+ One owner per table; the database role enforces it as well (ADR 003).
- Two models to keep in sync for the mirrored columns (small, read-only subset).
