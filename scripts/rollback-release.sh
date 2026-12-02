#!/usr/bin/env bash
set -euo pipefail

echo "Rollback procedure:"
echo "1. Checkout target previous release tag/commit (e.g. git checkout <prev-sha>)."
echo "2. Rebuild and restart application containers without downgrading PostgreSQL automatically:"
echo "   docker compose -f compose.yaml -f compose.prod.yaml up -d --build api worker frontend"
echo "3. If schema rollback is required, restore verified pre-deploy backup into a clean DB via ./scripts/restore-postgres.sh"
