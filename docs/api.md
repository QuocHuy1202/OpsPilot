# OpsPilot REST API (Phase 1)

Base prefix: `/api/v1` (plus root `/health`, `/ready`, `/metrics`).  
Error format: `{"code": "...", "message": "...", "request_id": "..."}`

| Method | Endpoint | Auth / Role | Purpose |
|---|---|---|---|
| `GET` | `/health` | Public | Process liveness |
| `GET` | `/ready` | Public | Database connectivity readiness (`SELECT 1`) |
| `GET` | `/metrics` | Public (internal) | Prometheus metrics exposition |
| `POST` | `/api/v1/auth/login` | Public | Email/password login -> Bearer JWT |
| `GET` | `/api/v1/auth/me` | Bearer | Current user profile & workspace roles |
| `GET` | `/api/v1/workspaces` | Bearer | List workspaces for current user |
| `GET` | `/api/v1/workspaces/{workspace_id}/summary` | `viewer`+ | Real DB counts for dashboard |
| `GET` | `/api/v1/workspaces/{workspace_id}/projects` | `viewer`+ | List workspace projects |
| `POST` | `/api/v1/workspaces/{workspace_id}/projects` | `investigator`, `admin` | Create project |
| `GET` | `/api/v1/workspaces/{workspace_id}/services` | `viewer`+ | List workspace services |
| `POST` | `/api/v1/workspaces/{workspace_id}/services` | `investigator`, `admin` | Create service |
| `GET` | `/api/v1/workspaces/{workspace_id}/incidents` | `viewer`+ | List workspace incidents |
| `POST` | `/api/v1/workspaces/{workspace_id}/incidents` | `investigator`, `admin` | Create manual incident |
| `GET` | `/api/v1/settings/policy` | Bearer | Non-secret policy, budget, and LLM config status |
