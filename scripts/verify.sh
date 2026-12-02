#!/usr/bin/env bash
set -euo pipefail

echo "=== Validate Compose ==="
docker compose config -q

echo "=== Backend Checks ==="
(cd backend && ruff check app tests && ruff format --check app tests && mypy app && pytest)

echo "=== Frontend Checks ==="
(cd frontend && npm run lint && npm run format:check && npm run typecheck && npm run build)
