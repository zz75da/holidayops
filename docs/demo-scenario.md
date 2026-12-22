# End-to-end demo scenario

Target for `tasks demo` (phase 4). Status of each step by phase:

| # | Step | Phase | Status |
|---|---|---|---|
| 1 | A customer email arrives in Mailpit: family of 4, children aged 1 and 4, **severe peanut allergy**, baby cot, hot-air balloon request | 2 | planned |
| 2 | Ollama extracts the request; Pydantic validates it; every field has a verified quote | 2 | planned |
| 3 | The API creates the request in PostgreSQL (status `needs_review`, health data isolated) | 1-2 | API ready |
| 4 | A Reservations user validates it in Django; the rules engine flags the balloon minimum age (7) | 2 | planned |
| 5 | Tasks reach the F&B and Housekeeping queues of the right camp; emails land in Mailpit | 1-2 | queues ready |
| 6 | The pricing engine produces an explainable quote | 3 | planned |
| 7 | Contact and deal are synced to Zoho CRM (or the mock) | 4 | OAuth scripts ready |
| 8 | Airflow runs the pipelines, dbt builds the marts, Metabase shows the KPIs | 4 | planned |

## What can be shown after phase 1

1. `.\tasks.ps1 up core` then `.\tasks.ps1 seed`.
2. Log in as `fnb.kop`: the KOP F&B queue shows the critical allergy task with a
   "dietary requirement to check" badge, never the allergen.
3. Log in as `hk.kop`: start the cot task (HTMX -> Django -> FastAPI with the JWT).
4. Log in as `purchasing`: anonymous guests-per-night table from the API.
5. Log in as `admin`: user management only, no business data.
6. API docs at http://localhost:8000/docs; `GET /v1/dossiers/{id}/health` with an F&B token
   returns details inside the 7-day window, the flag outside it, and writes `audit.event`.
