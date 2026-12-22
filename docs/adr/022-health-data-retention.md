# ADR 022: Retention of health and diet data (GDPR storage limitation)

**Status:** Accepted (phase 2)

## Context

Health data (allergies, intolerances, conditions) and diet data are special-category data:
halal and kosher reveal belief (GDPR art. 9). They are needed to look after the guest during
the stay. After the stay, art. 5(1)(e) applies: keep them no longer than necessary. They
are stored in several places:
- `traveller_health`;
- `request_health` (items extracted from the email, kept or set aside by the filter);
- the raw email body;
- the health notes of service tasks (`service_task_health`, migration 0003).

## Decision

An idempotent job, `holidayops_api.retention.purge_health`, runs as
`holidayops-api purge-health`: `tasks.ps1 purge-health` now, and the same command from Airflow
in phase 4. N days after the guest's departure (default **30**, set with
`HEALTH_RETENTION_DAYS`), it does the following:

- **Health and diet items** (`traveller_health`) are deleted once the traveller's *last*
  stay is over. A later booking keeps them.
- **Before deletion**, the traveller's nights are added to `dietary_aggregate`: camp, night,
  diet code or EU allergen code, and a guest count. There is no person, stay or dossier, which
  keeps the data needed for forecasting.
- **Request health records** are deleted (`request.health_purged_at` is set), and **the raw
  body of the email** that carried them is replaced by a placeholder
  (`inbound_email.purged_at`). Emails without health data keep their body.
- **Task health notes** are deleted. The task itself stays, for history.
- **One audit event per purged entity** (`retention.purge`), with ids and counts only.
- **Departure** is the latest stay end; failing that, the requested check-out; failing that,
  the date received. Nothing is kept forever because a stay was never booked.
- **Safety:** `--dry-run` counts without changing anything. The caller commits once, so a run
  is all or nothing, and a second run finds nothing left.

Related fix: the API now also splits `discarded_health` (items set aside by the health filter,
possibly real needs) out of the extraction JSON readable by the back-office role and into
`request_health`. No data had leaked, because no ingestion worker exists yet.

## Consequences

+ Storage limitation is enforced by code and tests, not by policy text. Forecasting keeps
  anonymous counts.
+ The job is idempotent and audited, and can be scheduled by Airflow without extra logic.
- **Aggregates are kept internally**, and small cells could single out one guest. They are
  readable only through the API, which applies the same banding (k = 3) before showing
  anything to Purchasing.
- **Backups** (none yet in this local project) would need the same retention. To be decided
  with the deployment, out of scope here.
- **The audit log is append-only and never purged.** It holds no health details by design,
  only ids and counts.
