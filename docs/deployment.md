# OpsPilot Deployment & Scaling Guide

## Profiles
- **Development**: `docker compose up -d` (`.env` from `.env.example`)
- **Public Demo**: `docker compose -f compose.yaml -f compose.demo.yaml up -d` (`.env.demo` from `.env.demo.example`)
- **Production (Single-Host VPS)**:
  1. Provision Ubuntu 24.04 LTS with Docker Engine + Compose v2, UFW (`22`, `80`, `443` only), non-root deploy user.
  2. Configure DNS A/AAAA record for `OPSPILOT_DOMAIN` and create `.env.production` from `.env.production.example`.
  3. Validate config: `./scripts/check-production-config.sh`
  4. Deploy: `./scripts/deploy.sh` (backs up Postgres, builds images, runs `alembic upgrade head`, starts Caddy TLS + API + Worker + Frontend, runs `/health/live` & `/health/ready` smoke check).

## Scaling Path
1. **Stage 1**: Single VPS with Docker Compose, local Postgres/Redis volumes.
2. **Stage 2**: Managed Postgres & Redis, multiple `worker` replicas, scheduled off-host backups.
3. **Stage 3**: Multiple `api` replicas behind load balancer.
4. **Stage 4**: Kubernetes only when multi-node orchestration is justified.
