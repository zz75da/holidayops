# ADR 015: `tasks.ps1` and `Makefile` with the same task names

**Status:** Accepted (phase 1)

## Context

The target is Windows 11 where `make` is not installed by default; CI runs on Linux.

## Decision

`tasks.ps1` (works in Windows PowerShell 5.1 and PowerShell 7) is the primary runner;
the `Makefile` mirrors it. Tasks are thin wrappers over `docker compose` and `uv run`. The
Zoho tasks are implemented once in PowerShell (pwsh is cross-platform) and called by make.

## Consequences

+ No extra tool to install on Windows.
- Two files to keep in sync (small; reviewed together).
