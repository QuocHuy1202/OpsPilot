# Development Setup Guide

## Prerequisites

- **Windows (Docker Desktop)** or **Linux** with Docker Compose v2.20+
- **Python 3.11+**
- **Node.js 22+** and **npm 10+**

## 1. Environment Configuration

```bash
cp .env.example .env
# Edit .env and set local development secrets (JWT_SECRET_KEY, POSTGRES_PASSWORD,
# DEV_SEED_INVESTIGATOR_PASSWORD, DEV_SEED_APPROVER_PASSWORD, and optionally LLM_API_KEY).
```

> Never commit `.env` or real credentials. The application starts without `LLM_API_KEY`; LLM-dependent calls return a structured `CONFIGURATION_ERROR` (`503`) until configured.

## 2. Docker Compose (Full Phase 1 Stack)

```bash
# Start core services (postgres, sandbox-postgres, redis, otel-collector, prometheus, api, orders-api-sandbox, sandbox-executor, frontend)
docker compose up -d --build

# Run Alembic migrations
docker compose exec api alembic upgrade head

# Seed development accounts (investigator & approver)
docker compose exec api python -m app.db.seed
```

Optional profiles:
- `docker compose --profile grafana up -d` (Grafana on `http://localhost:13001`)
- `docker compose --profile langfuse up -d` (Langfuse on `http://localhost:13000`)

## 3. Local Backend & Frontend Development

### Backend
```bash
cd backend
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate
pip install -e ".[dev]"
ruff check app tests migrations
mypy app
pytest
```

### Frontend
```bash
cd frontend
npm ci
npm run lint
npm run format:check
npm run typecheck
npm run build
```

## 4. Verification Script
- Windows PowerShell: `.\scripts\verify.ps1`
- Linux/macOS: `./scripts/verify.sh`
