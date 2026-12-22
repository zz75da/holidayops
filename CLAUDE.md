# HolidayOps — instructions for Claude Code

- Local-first, zero-cost project. Never add paid services or anything requiring a credit card.
- Target machine: Windows 11 + Docker Desktop (WSL2), 4 GB VRAM. Prefer lightweight images; use Compose profiles (core, ai, data, mocks).
- FastAPI owns the `ops` schema and all business logic (Alembic migrations only). Django reads with managed=False models and writes only through the API.
- Auth: Django issues RS256 JWT (role + allowed camps); FastAPI verifies. Respect docs/permissions.md; allergies are health data.
- LLM: Ollama only, behind the LLMClient interface. Every extracted field must carry an exact quote verified against the source text.
- No sensitive action without human validation.
- Before finishing any task: run ruff, mypy, pytest; update README/docs; log corrections to generated code in docs/ai-validation-log.md.
- Work phase by phase and stop for review at the end of each phase.
- Code and comments in English.
