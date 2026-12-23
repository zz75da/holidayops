# ADR 014: Zoho CRM (EU) real client plus a local mock

**Status:** Accepted (phase 1); OAuth scripts in phase 1, sync in phase 4

## Context

The owner has a Zoho CRM Free account in the EU data centre. CI and offline demos cannot
depend on it.

## Decision

A `CRMClient` interface with `ZohoCRMClient` (OAuth Self Client, refresh token, standard
modules **Contacts** = client and **Deals** = holiday dossier; custom fields decided later) and a
`MockCRMClient` (local HTTP mock with the same payloads). The mock is used when `ZOHO_*` is
empty, and always in CI. Domains are configurable (`ZOHO_ACCOUNTS_URL=https://accounts.zoho.eu`,
`ZOHO_API_DOMAIN=https://www.zohoapis.eu`). `tasks zoho-auth` exchanges a grant code typed in
a hidden prompt (`Read-Host -AsSecureString`) and writes `ZOHO_REFRESH_TOKEN` to `.env` without
printing or logging it; `tasks zoho-check` makes read-only calls (current user, Contacts/Deals
fields).

## Consequences

+ Real integration demonstrable; CI hermetic.
- Free-edition API limits apply (credits per day); the sync batches and backs off.
