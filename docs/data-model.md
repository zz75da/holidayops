# Data model

Phase 1 tables (Alembic revision `0001`). Rates, quotes, invoices, payments and FX rates
arrive in phases 3-4 with their own migrations.

```mermaid
erDiagram
  camp ||--o{ room_type : has
  camp ||--o{ season : has
  camp ||--o{ camp_closure : has
  camp ||--o{ activity : offers
  client ||--o{ traveller : groups
  traveller ||--o{ traveller_health : "health data (isolated)"
  inbound_email ||--o| request : "extracted into"
  request ||--o| request_health : "health part (isolated)"
  camp ||--o{ request : "destination (optional)"
  client ||--o{ dossier : books
  sales_channel ||--o{ dossier : "sold through"
  request ||--o| dossier : "validated into"
  dossier ||--|{ dossier_segment : "stay / flight / transfer / activity"
  dossier }o--o{ traveller : dossier_traveller
  camp ||--o{ dossier_segment : at
  camp ||--o{ service_task : queue
  dossier ||--o{ service_task : generates
```

## Tables (schema `ops` unless noted)

| Table | Purpose | Readable by Django (`backoffice_app`) |
|---|---|---|
| camp, camp_closure, room_type, season, activity, sales_channel | reference data of the 6 fictional camps | yes |
| client, traveller | customers and travellers (age at travel) | yes |
| **traveller_health** | allergies, intolerances, dietary preferences, mobility; kind + severity | **no** |
| **inbound_email** | raw customer emails (free text may contain health data) | **no** |
| request | structured extraction (per-field value, quote, confidence), status, review | yes (health part removed) |
| **request_health** | health part of an extraction | **no** |
| dossier, dossier_segment, dossier_traveller | holiday bookings and their segments | yes |
| service_task | work queues per department and camp (`contains_health_ref` flag) | yes |
| **service_account** | API keys (argon2 hashes) and scopes | **no** |
| **audit.event** | append-only audit log (UPDATE/DELETE/TRUNCATE blocked by trigger) | **no** |

## Conventions

- UUID primary keys (`gen_random_uuid()`), except `audit.event` (identity bigint).
- Enumerations stored as `VARCHAR(32)` + `CHECK` (no native PG enums: simpler migrations).
- Dossier references `SO-<year>-<sequence>` from `ops.dossier_ref_seq`.
- A stay segment's `end_date` is the check-out day; nights are `start_date .. end_date - 1`.
- Timestamps are `timestamptz`; the business time zone is `Africa/Dar_es_Salaam`.
