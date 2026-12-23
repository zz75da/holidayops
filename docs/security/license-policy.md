# License policy

Enforced by the CI job **Licenses** (`infra/ci/check_licenses.py`, report uploaded as the
`licenses` artifact) and by `tasks.ps1 merge-ready`.

## Project licenses (owner decision, 2026-12-23)

| What | License | Where it is stated |
|---|---|---|
| Code (all workspace packages, scripts, CI, docs) | **MIT** | [`LICENSE`](../../LICENSE); `license = "MIT"` (PEP 639) in `holidayops-core`, `holidayops-api` and `holidayops-backoffice`, each shipping a copy of the text, so pip-licenses and GitHub dependency review read MIT instead of "Unknown License" |
| Synthetic evaluation dataset (emails, gold labels, aggregate results) published by `publish-eval-dataset` | **CC BY 4.0** | `license: cc-by-4.0` and the licence section of the generated dataset card (`holidayops_core.evaluation.hf_publish.dataset_card`) |
| Open Food Facts allergen synonyms (`holidayops_core/domain/allergen_synonyms_off.json`) | **ODbL 1.0**, attribution kept | the file itself and [evaluation/datasets/external/README.md](../../evaluation/datasets/external/README.md); not part of the CC BY dataset |

Because the code is permissive (MIT), the dependency rules below are the strictest common
case: anything compatible with an MIT project is compatible with the others.

## Scope

The **runtime dependencies**: what the API and back-office images ship
(`uv sync --all-packages --frozen --no-dev`). Development tools (pytest, ruff, mypy,
Schemathesis, Playwright, mutmut, the mlflow-skinny client) are not distributed, so their
licenses are not gated; every one of them is still audited for vulnerabilities by pip-audit
(all groups, `infra/ci/dependency_audit.py`). The local tracking tools run outside the lock
(full mlflow, Trackio; ADR 027) are not distributed either.

## Rules

| Category | Licenses | Decision |
|---|---|---|
| Permissive | MIT, MIT-0, BSD-2/3-Clause, Apache-2.0, ISC, PSF-2.0, Unlicense, CC0-1.0, HPND, Zlib, 0BSD | allowed |
| Weak copyleft, used unmodified as a library | MPL-2.0 (file-level), LGPL-2.1+/3.0 (dynamic linking: `psycopg`) | allowed; their license texts ship in the image's site-packages; we do not modify them |
| Strong or network copyleft | GPL (without a linking exception), AGPL | **denied** |
| Source-available, non-commercial | SSPL, BUSL, Elastic License, Commons Clause, CC-BY-NC | **denied** |
| No license metadata | UNKNOWN | **fails** until reviewed by hand and recorded in `REVIEWED` with the reason |

A dual license (`A OR B`) passes when one option is allowed; a combination (`A AND B`) needs
every part allowed. Exceptions are added to `REVIEWED` in the script with a written reason
and appear in the report. `REVIEWED` is empty: the three workspace packages used to be listed
there (no metadata) and now declare MIT.

## Data and model licenses

Datasets and models are covered separately: external evaluation sets in
[evaluation/datasets/external/README.md](../../evaluation/datasets/external/README.md)
(aggregates only for sets that forbid redistribution), Ollama models in the model card.
