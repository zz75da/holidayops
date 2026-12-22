# Autonomous run log (2026-12-22 → 2026-12-23)

Started 22:16 local time; planned end about 06:15. Each decision lists the
time, the decision, the alternatives and the reason. Progress lines are added
at least every hour.

## Setup

- 22:16 — Created `.claude/settings.local.json` (not committed; ignored by the
  user's global git ignore and now also by `.gitignore`) with 59 deny rules:
  push to main, force push (`--force`, `-f`, `+refspec`), `git merge`,
  `gh pr merge`, `git reset --hard`, `git rebase` onto main, reads of `.env`
  and of the adversarial hold-out, edits of the user's comments file, of
  `.wslconfig`, of the sibling projects and of system folders, and
  `ollama rm`.
  - Limitation: deny rules cannot express "everything outside the repo"
    (no negation), so the outside roots are listed one by one. The session
    scratchpad and the memory folder stay writable on purpose.
  - Limitation: a shell command that writes files through a script is not
    matched by `Edit(...)` rules; the run keeps such writes inside the repo
    and the scratchpad.

## Progress
- 22:45 — Package 0 (data hygiene) done in about 30 min. Checks: ruff, mypy (86 files), 817 unit tests, coverage 98 %.

## Decisions

- 22:20 — **Which texts to freeze.** Decision: the current generator output (after the
  rename), i.e. exactly what the prompt `.6` phi4-mini run used. Alternatives: the
  pre-rename texts that the qwen3 `.5` cassettes quote. Reason: prompt `.6` is the frozen
  prompt for the benchmark; the old texts mention the old domain and would not match the
  `.6` prompt; phi4-mini answers stay valid (offline replay: identical report). The qwen3
  re-run under `.6` (package 2) was already required.
- 22:25 — **Hash method.** SHA-256 of canonical JSON (sorted keys, compact) instead of the raw
  bytes. Reason: `.gitattributes` normalises line endings, so byte hashes could differ between
  a Windows checkout and CI without any content change.
- 22:30 — **Hold-out not in the manifest.** `adversarial_holdout.json` is not hashed, because
  hashing means opening it, which is forbidden.
- 22:35 — **Generator references.** Each email owns a block of 40 reference numbers derived from
  its rank, so references stay unique without a shared counter.
- 23:35 — Package 1 (domain configuration) done (~45 min). Full `tasks check` on PostgreSQL: 1085 passed, coverage 98 %.
- 23:15 — **Docker start failure.** Docker Desktop started but its VM stayed stopped (API 500) for 5 min. Decision: quit the Docker processes I had started, `wsl --shutdown`, start again (worked at once). Alternative: skip integration tests; rejected because the seed and dossier router changed.
- 23:20 — **Where the configuration lives.** Inside the core package (`holidayops_core/domain/domain.json`) rather than a repo-level `config/` folder, so the API and back-office images that install the core package carry it. Resort activities stay in the API seed, keyed by resort code: they are synthetic operations data, not brand text.
