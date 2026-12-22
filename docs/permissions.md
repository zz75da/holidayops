# Permissions matrix

Two independent levels:

1. **Role → actions**: what a user may do.
2. **Camp scope → data**: on which camps' data. `A` = all camps, `C` = only the camps
   listed in the user's token (`camps` claim), `-` = denied.

For task actions, brackets restrict the **department** of the tasks: `C[fnb]` = F&B tasks
of my camps only; no brackets = every department.

The code version lives in `packages/holidayops_core/src/holidayops_core/permissions/matrix.py`.
`tests/permissions/test_matrix_doc.py` parses the two tables below and fails if code and
document differ: **edit both together**.

## Actions

<!-- matrix:actions:start -->
| Action | reservations | fnb | housekeeping | activities | guest_relations | finance | purchasing | camp_manager | admin |
|---|---|---|---|---|---|---|---|---|---|
| request.create | A | - | - | - | - | - | - | - | - |
| request.view | A | C | C | C | A | - | - | C | - |
| request.validate | A | - | - | - | - | - | - | C | - |
| dossier.view | A | C | C | C | A | A | - | C | - |
| dossier.edit | A | - | - | - | - | - | - | C | - |
| task.view | A | C[fnb] | C[housekeeping] | C[activities] | A[guest_relations] | A[finance] | C[logistics] | C | - |
| task.update | - | C[fnb] | C[housekeeping] | C[activities] | A[guest_relations] | A[finance] | C[logistics] | C | - |
| quote.view | A | - | - | - | A | A | - | C | - |
| quote.create | A | - | - | - | - | A | - | - | - |
| invoice.view | - | - | - | - | - | A | - | - | - |
| rate.view | A | - | - | - | - | A | A | C | - |
| rate.approve | - | - | - | - | - | - | A | - | - |
| recon.view | - | - | - | - | - | A | - | C | - |
| recon.handle | - | - | - | - | - | A | - | - | - |
| headcount.view | - | - | - | - | - | - | A | C | - |
| diet_count.view | - | - | - | - | - | - | A | - | - |
| lead_time.edit | - | - | - | - | - | - | A | - | - |
| user.manage | - | - | - | - | - | - | - | - | A |
| audit.view | - | - | - | - | - | - | - | C | A |
<!-- matrix:actions:end -->

## Health data (allergies, intolerances, dietary and mobility needs)

Allergies are **health data**. Levels:

- `full`: allergen, severity, notes. **Every read is written to `audit.event`.**
- `time_bound`: `full` only from **7 days before arrival until the departure day**
  (inclusive) for a stay at one of my camps; `flag` outside that window. Always logged.
- `flag`: only a boolean *"dietary requirement to check"*, no detail.
- `none`: nothing; health data is masked.

<!-- matrix:health:start -->
| Role | Access | Scope |
|---|---|---|
| reservations | full | A |
| fnb | time_bound | C |
| housekeeping | flag | C |
| activities | flag | C |
| guest_relations | none | - |
| finance | none | - |
| purchasing | none | - |
| camp_manager | full | C |
| admin | none | - |
<!-- matrix:health:end -->

## Rules that the tables do not show

- **Admin** manages accounts and reads the audit log (metadata only; payloads of health
  events are redacted). The admin has **no** automatic access to business or health data.
- **Accounts are deactivated, never deleted** (Django refuses deletion; the API stops
  accepting the user once the 10-minute token expires).
- **Purchasing** has no access to dossiers. `headcount.view` returns **aggregated,
  anonymous** counts (adults / children per camp and per night), with no name, age or
  health information. It feeds supply forecasting (phase 5).
- **Dietary regimes are health data.** Halal and kosher reveal religious belief (GDPR art. 9),
  so every diet item (vegetarian, vegan and pescatarian too, for simplicity) is stored like an
  allergy in `ops.traveller_health`, with the same access levels and audited reads. Only the
  requirement is stored; a religion is never inferred or stored (ADR 021).
- **Purchasing diet counts** (`GET /v1/purchasing/diet-counts`, `diet_count.view`): only
  anonymous counts per camp, diet code and **whole ISO week** (fixed, non-overlapping cells:
  no arbitrary date range, no cross-camp total, so answers cannot be subtracted to isolate a
  guest). A cell below 3 guests shows "1-2" and hides its guest-nights. Every call is audited.
  Lead times for certified products are reference data Purchasing edits (`lead_time.edit`).
- **Finance** has no access to requests (customer emails); it works on dossiers,
  quotes, invoices and reconciliation, plus its own task queue, and reads rates (read-only)
  to check invoices against contracts. It never approves rates.
- An object **without a camp** (e.g. an email whose destination is not known yet) is only
  visible through an `A` grant.
- **Service accounts** (worker, Airflow, Zoho sync) authenticate with an API key whose
  scopes are a list of actions above, on all camps, and never see health data through
  `health_view` (the extraction worker *writes* extracted allergies; it cannot read them
  back).
- **Database enforcement**: the Django database role (`backoffice_app`) has no `SELECT`
  on `ops.traveller_health`. Health data is only reachable through the API, which logs
  every read.

## Decisions log

- Phase 1 review: `request.create`, `dossier.edit`, `invoice.view`, `headcount.view` (Purchasing
  all camps, camp managers own camps) approved; F&B sees the `flag` outside the 7-day window.
- Phase 1 review: **Finance keeps read-only `rate.view` (all camps)** to check invoices against
  contracts (`WRONG_CHANNEL_RATE`, reconciliation). Only Purchasing has `rate.approve`.
