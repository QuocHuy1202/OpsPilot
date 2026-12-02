# Contributing to OpsPilot

## Local Development Setup
1. Copy `.env.example` to `.env`.
2. Start core services: `docker compose up -d`
3. Backend checks (`backend/`):
   - `ruff check app tests migrations ../evaluation`
   - `ruff format --check app tests migrations ../evaluation`
   - `mypy app ../evaluation`
   - `pytest -q`
4. Frontend checks (`frontend/`):
   - `npm run lint`
   - `npm run format:check`
   - `npm run typecheck`
   - `npm test`
   - `npm run build`

## Pull Request Expectations
- Keep changes minimal, typed, and tested.
- Preserve all security invariants (`ALLOW_SELF_APPROVAL=false`, `ALLOW_PRODUCTION_MUTATIONS=false`, ground-truth isolation).
- Do not commit `.env`, credentials, or large benchmark artifacts.
