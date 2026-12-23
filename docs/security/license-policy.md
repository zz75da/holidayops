# License policy

Enforced by the CI job **Licenses** (`infra/ci/check_licenses.py`, report uploaded as the
`licenses` artifact) and by `tasks.ps1 merge-ready`.

## Project license

The repository has **no license file yet**: choosing one is the owner's decision (open
question in the run report). Until then the policy assumes the project will be published
under a **permissive** license (MIT or Apache-2.0), the strictest common case for what its
dependencies may be: anything compatible with a permissive project is compatible with the
others.

## Scope

The **runtime dependencies**: what the API and back-office images ship
(`uv sync --all-packages --frozen --no-dev`). Development tools (pytest, ruff, mypy,
Schemathesis, Playwright, mutmut) are not distributed; their licenses are still audited for
vulnerabilities by pip-audit, not by this gate.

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
and appear in the report.

## Data and model licenses

Datasets and models are covered separately: external evaluation sets in
[evaluation/datasets/external/README.md](../../evaluation/datasets/external/README.md)
(aggregates only for sets that forbid redistribution), Ollama models in the model card.
