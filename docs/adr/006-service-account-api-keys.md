# ADR 006: Scoped API keys for service accounts

**Status:** Accepted (phase 1)

## Context

The extraction worker, Airflow and the CRM sync call the API without a human user.

## Decision

Keys look like `sok_<prefix>.<secret>`; the table stores the public prefix and an argon2id
hash of the secret, a list of scopes (actions from the permission matrix, all camps) and an
`active` flag. Keys are printed once by `tasks service-account`. Service principals never get
health data back (`health_view` returns `none`).

## Consequences

+ Least privilege per service; revocation by `active = false`.
- argon2 verification costs ~50 ms per call; fine at this scale (cache possible later).
