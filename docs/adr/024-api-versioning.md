# ADR 024: URL versioning of the business API (`/v1`)

**Status:** Accepted (phase 2)

## Context

The Purchasing router was added under `/v1/purchasing` while every other route had no
version: `/requests`, `/dossiers`, `/tasks`, `/stats`, `/me`, `/camps`. The Requests screen
(next deliverable) and the Mailpit ingestion worker will both depend on these routes.
Changing paths later would mean changing several clients at once. Today the only clients
are the back-office and the tests, and nothing outside the repository calls the API.

## Decision

- Every business route is served under **`/v1`**: one `APIRouter(prefix="/v1")` in
  `holidayops_api.main` carries all routers. This includes identity (`/v1/me`) and reference
  data (`/v1/camps`).
- Stay at the root, unversioned:
  - the probes `/health` and `/health/ready`, used by the Docker health check and any load
    balancer;
  - FastAPI's own pages `/docs`, `/redoc` and `/openapi.json`.
- **No compatibility aliases:** the old paths return 404 (no external client exists).
- The back-office client adds the prefix in one place (`API_PREFIX` in
  `holidayops_bo.api_client`), so its methods keep relative paths.
- A version is a **contract**. Within `/v1`, changes are additive only: new routes, new
  optional fields. A breaking change (removing or renaming a field, changing its meaning or
  its access rule) goes to `/v2`, served next to `/v1` until the clients have moved.
- A unit test (`tests/unit/test_api_versioning.py`) reads the OpenAPI document. It fails if
  a business route is published outside `/v1`, if a router is missing, or if an old path
  answers. A mutation check (one router mounted at the root) makes it fail.

## Alternatives considered

- **Header or media-type versioning** (`Accept: application/vnd.holidayops.v1+json`). It keeps
  URLs stable, but it is invisible in logs, the browser and the OpenAPI page, and harder to
  route. URL versioning is the common, readable choice for a small API.
- **Keep the routes unversioned until a breaking change.** That defers the cost to the moment
  when there are more clients (Requests screen, worker, Airflow in phase 4).
- **Aliases for a transition period.** Pointless without external clients. They would also
  double the surface that the permission tests must cover.

## Consequences

- Every path in the tests, the back-office client and the docs now starts with `/v1`.
- The OpenAPI document lists `/v1/...` paths plus the two probes.
- The permission matrix (docs/permissions.md) is unchanged: versioning does not change who
  may do what.
