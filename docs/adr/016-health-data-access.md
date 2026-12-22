# ADR 016: Health data access: time-bound, flag-only, isolated storage

**Status:** Accepted (phase 1)

## Context

Allergies and intolerances are health data (GDPR art. 9). Roles need different levels.

## Decision

Levels per role in `docs/permissions.md` (`full`, `time_bound`, `flag`, `none`), resolved by
`holidayops_core.permissions.policy`:
- F&B: details only **from 7 days before arrival until departure** for a stay at one of its
  camps, `flag` otherwise; Housekeeping/Activities: `flag` ("dietary requirement to check");
  Admin: none.
- Storage isolation: `traveller_health`, the health part of extractions (`request_health`,
  split from `request.extraction` on write) and raw emails (`inbound_email`, which contain the
  same facts in free text) are readable only through the API; the email body is returned only
  to roles with `full` access.
- **Every read is written to `audit.event`** (who, role, entity, outcome, counts — never the
  details), including denials. The audit table is append-only (trigger).
- Task titles never contain health details; tasks carry a `contains_health_ref` flag.

## Consequences

+ Least privilege by role, camp and time; enforced in the API and in the database.
- The F&B window uses the API server's date (UTC); a timezone-aware window can come later.
