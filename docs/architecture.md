# Architecture

## Components and responsibilities

```mermaid
flowchart LR
  subgraph core["profile: core"]
    PG[("PostgreSQL 16<br/>ops · audit · backoffice<br/>raw · staging · marts")]
    API["FastAPI<br/>business logic<br/>Alembic migrations"]
    BO["Django 5 + HTMX + unfold<br/>auth · roles · UI"]
    MP["Mailpit<br/>SMTP + API"]
  end
  subgraph ai["profile: ai (phase 2)"]
    OL["Ollama<br/>local model"]
    WK["Extraction worker"]
  end
  subgraph data["profile: data (phase 4)"]
    AF["Airflow 3 standalone"]
    DBT["dbt-postgres"]
    MB["Metabase"]
  end
  subgraph mocks["profile: mocks (phases 3-4)"]
    MK["PMS CSV · accounting XLSX/XML<br/>payments API · supplier site · Zoho mock"]
  end
  User((Staff)) --> BO
  BO -- "RS256 JWT (role, camps)" --> API
  BO -. "read-only models<br/>(no health tables)" .-> PG
  API -- api_owner --> PG
  WK -- "API key (request.create)" --> API
  WK --> OL
  MP --> WK
  API --> MP
  AF -- "API key / holidayops_core" --> API
  AF --> MK
  AF --> DBT
  DBT -- "dbt_rw: raw/ops -> staging/marts" --> PG
  MB -- "metabase: marts only" --> PG
```

| Component | Owns | Never does |
|---|---|---|
| FastAPI (`services/api`) | `ops` and `audit` schemas (Alembic), every business rule and write, audit events | render UI |
| Django (`services/backoffice`) | users, roles, camp scopes, sessions (`backoffice` schema), JWT issuance, screens | write to `ops` (read-only models; DB role cannot) |
| `holidayops_core` | domain enums, permission matrix and policy, JWT code; later pricing, extraction, rules, reconciliation | import a web framework or touch the database |
| Airflow (phase 4) | scheduling | contain business logic |
| dbt (phase 4) | `staging`, `marts` | read anything but `raw` / `ops` |

## Request flow (phase 1)

```mermaid
sequenceDiagram
  actor U as hk.kop (Housekeeping, KOP)
  participant D as Django
  participant A as FastAPI
  participant P as PostgreSQL
  U->>D: POST /tasks/{id}/advance (session + CSRF, HTMX)
  D->>D: require_action(task.update)
  D->>A: PATCH /v1/tasks/{id} Authorization: Bearer <RS256 JWT, 10 min>
  A->>A: verify JWT (public key) -> Principal(role, camps)
  A->>P: load task (api_owner)
  A->>A: is_allowed(task.update, camp=KOP, department=housekeeping)
  A->>P: UPDATE ops.service_task + INSERT audit.event
  A-->>D: 200 task
  D->>P: SELECT (backoffice_app, read-only)
  D-->>U: updated table row (HTMX swap)
```

## Security layers

1. **Permission matrix as code** (`holidayops_core.permissions`), tested against
   `docs/permissions.md`, enforced by the API on every object (camp + department).
2. **Database roles** (ADR 003): Django's role cannot read health data or raw emails, nor write
   business tables.
3. **Health data** (ADR 016): isolated tables, time-bound F&B access, flag-only roles, every
   read audited, append-only audit log.
4. **Secrets** (ADR 017): nothing secret in git, gitleaks in pre-commit and CI, Compose
   secrets for JWT keys, the task runner never prints secret values.
5. **Containers**: non-root users, ports bound to `127.0.0.1`, memory limits.

## Compose profiles and resources

| Profile | Services | RAM (approx.) | Images |
|---|---|---|---|
| core | postgres, api, backoffice, mailpit | ~0.3 GB measured idle (limits 1.4 GB) | ~0.9 GB |
| ai | ollama (+ worker, phase 2) | ~3 GB with a 4B Q4 model | ~3.5 GB + model ~2.5 GB |
| data | airflow, dbt, metabase (phase 4) | ~2.5 GB | ~3 GB |
| mocks | fake external systems (phases 3-4) | ~0.5 GB | ~1 GB |

Measured on the target machine (phase 1, idle after seed): backoffice 128 MiB, api 71 MiB,
postgres 40 MiB, mailpit 11 MiB. Images: `holidayops/api` 296 MB, `holidayops/backoffice` 330 MB.
