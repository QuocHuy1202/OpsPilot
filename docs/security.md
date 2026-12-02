# Security Controls & Threat Boundaries (Phase 1)

## 1. Authentication & Authorization
- **Password Hashing:** `bcrypt` via `app/core/security.py`.
- **JWT Bearer Tokens:** Signed with `JWT_SECRET_KEY` and `HS256`, enforcing `exp` and `iat` UTC claims.
- **Workspace Isolation:** Every workspace-scoped endpoint resolves membership via `WorkspaceMember(workspace_id, user_id)` and fails closed with `403 FORBIDDEN`.
- **RBAC Roles:** `viewer`, `investigator`, `approver`, `admin` enforced server-side via `require_workspace_role`.
- **Separation of Duties:** `ALLOW_SELF_APPROVAL=false` and `REQUIRE_APPROVAL_FOR_MUTATIONS=true` are enforced by default. Two separate dev accounts (`investigator` and `approver`) are seeded only when `APP_ENV` is `development` or `test`.

## 2. Sandbox Isolation
- `sandbox-executor` and `orders-api-sandbox` run as non-root container users (`executor`, `sandboxuser`).
- **No host Docker socket** (`/var/run/docker.sock`) is mounted.
- **No privileged containers**, no arbitrary shell execution, and no host filesystem mounts.
- `sandbox-postgres` is attached exclusively to `sandbox_net` (`internal: true`) with separate credentials from the application database.
- `sandbox-executor` requires `X-Sandbox-Token` validated via `hmac.compare_digest` and restricts actions to a typed allowlist.

## 3. Secrets & Redaction
- `app/core/redaction.py` redacts Bearer tokens, `sk-...` API keys, DSN passwords, and sensitive dictionary keys before logging or persisting `tool_calls` and `audit_logs`.
- Global exception handlers (`app/core/exceptions.py`) return structured `{code, message, request_id}` without leaking stack traces.
