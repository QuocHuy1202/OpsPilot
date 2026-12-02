# OpsPilot Architecture (Phase 1)

## 1. High-Level Topology

```mermaid
flowchart LR
    UI["Frontend (React + TS)"] -->|Bearer JWT| API["Backend API (FastAPI)"]
    API --> DB[("App PostgreSQL")]
    API --> Redis[("Redis")]
    API --> OTel["OTel Collector"]
    API -.->|Optional Profile| LF["Langfuse"]
    API -->|X-Sandbox-Token| Exec["Sandbox Executor"]
    Exec --> SDB[("Sandbox PostgreSQL")]
    Exec --> Orders["Orders API Sandbox"]
    Prom["Prometheus"] -->|Scrape /metrics| API
    Prom -->|Scrape /metrics| Orders
```

## 2. Layering & Module Boundaries

- `backend/app/api/v1/`: HTTP transport, Pydantic request/response validation, workspace RBAC dependencies.
- `backend/app/services/`: Business logic (`auth_service`, `workspace_service`, `incident_service`, `observability_service`).
- `backend/app/db/`: Async SQLAlchemy ORM models (`models.py`), session/transaction management (`session.py`), Alembic migrations, and dev-only seed (`seed.py`).
- `backend/app/core/`: Settings (`config.py`), JWT/bcrypt (`security.py`), RBAC/DI (`deps.py`), structured error handling (`exceptions.py`), and credential redaction (`redaction.py`).
- `backend/app/agent/llm.py`: Provider-agnostic `LLMGateway` backed by LiteLLM.
- `backend/app/observability/`: OpenTelemetry tracing (`otel.py`) and Prometheus metrics (`metrics.py`).

## 3. Database Isolation

- **Application PostgreSQL (`postgres`):** Runs on `backend_net` and stores users, roles, organizations, workspaces, projects, services, incidents, agent runs/steps/tool calls, and audit logs.
- **Sandbox PostgreSQL (`sandbox-postgres`):** Runs on `sandbox_net` (internal bridge network) with separate credentials (`SANDBOX_DATABASE_URL`) and is reachable only by `orders-api-sandbox` and `sandbox-executor`.
