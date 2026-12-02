#!/usr/bin/env bash
set -euo pipefail

./scripts/check-production-config.sh
./scripts/backup-postgres.sh

docker compose -f compose.yaml -f compose.prod.yaml build api worker frontend
docker compose -f compose.yaml -f compose.prod.yaml run --rm api alembic upgrade head
docker compose -f compose.yaml -f compose.prod.yaml up -d --remove-orphans

./scripts/production-smoke-test.sh
echo "Deployment completed."
