"""Isolated Sandbox Executor service for Phase 2 fault injection and load testing."""

import asyncio
import hmac
import json
import os
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import asyncpg
import httpx
from fastapi import FastAPI, Header, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.load_generator import (
    MAX_CONCURRENCY,
    MAX_DURATION_SECONDS,
    MAX_RPS,
    AllowedLoadTarget,
    LoadTestRun,
    create_load_test_run,
    execute_load_test,
)
from app.scenarios import SCENARIO_REGISTRY, ScenarioLifecycleState

app = FastAPI(title="OpsPilot Sandbox Executor", version="0.2.0")

ALLOWED_ACTIONS = frozenset(
    {
        "activate_scenario",
        "reset_scenario",
        "sandbox_health_check",
        "drop_sandbox_index",
        "restore_sandbox_index",
        "start_load_test",
    }
)


def _orders_url() -> str:
    return os.getenv("ORDERS_API_SANDBOX_URL", "http://orders-api-sandbox:8001")


def _inventory_url() -> str:
    return os.getenv("INVENTORY_SERVICE_SANDBOX_URL", "http://inventory-service-sandbox:8003")


def _sandbox_dsn() -> str:
    dsn = os.getenv(
        "SANDBOX_DATABASE_URL",
        "postgresql://sandbox:CHANGE_ME@sandbox-postgres:5432/orders_sandbox",
    )
    return dsn.replace("postgresql+asyncpg://", "postgresql://").replace(
        "postgresql+psycopg://", "postgresql://"
    )


def _verify_internal_token(x_sandbox_token: str | None) -> None:
    expected = os.getenv("INTERNAL_SANDBOX_TOKEN", "")
    if not expected or not x_sandbox_token or not hmac.compare_digest(x_sandbox_token, expected):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing internal sandbox token",
        )


class ExecutorState:
    """In-memory lifecycle state for active scenario and load test runs."""

    def __init__(self) -> None:
        self.lifecycle: ScenarioLifecycleState = "INACTIVE"
        self.active_scenario_id: str | None = None
        self.activated_at: str | None = None
        self.expires_at: str | None = None
        self.last_error: str | None = None
        self.lock = asyncio.Lock()
        self.expiry_task: asyncio.Task[None] | None = None
        self.load_runs: dict[str, LoadTestRun] = {}
        self.idempotency_keys: dict[str, dict[str, Any]] = {}


STATE = ExecutorState()


class ScenarioActivateRequest(BaseModel):
    """Typed scenario activation request."""

    idempotency_key: str = Field(min_length=8, max_length=128)
    approval_id: str = Field(min_length=1, max_length=128)
    duration_seconds: int = Field(default=120, ge=10, le=300)


class LoadTestCreateRequest(BaseModel):
    """Bounded load test request."""

    target: AllowedLoadTarget = "customer_orders"
    concurrency: int = Field(default=5, ge=1, le=MAX_CONCURRENCY)
    rps: int = Field(default=20, ge=1, le=MAX_RPS)
    duration_seconds: int = Field(default=10, ge=1, le=MAX_DURATION_SECONDS)
    timeout_seconds: float = Field(default=3.0, ge=0.2, le=15.0)
    warmup_seconds: int = Field(default=1, ge=0, le=5)
    seed: int = Field(default=42)


class SandboxExecuteRequest(BaseModel):
    """Typed allowlisted execution request."""

    action: Literal[
        "activate_scenario",
        "reset_scenario",
        "sandbox_health_check",
        "drop_sandbox_index",
        "restore_sandbox_index",
        "start_load_test",
    ]
    target_id: str = Field(min_length=1, max_length=128)
    plan_hash: str = Field(min_length=16, max_length=128)
    idempotency_key: str = Field(min_length=8, max_length=128)
    approval_id: str = Field(min_length=1, max_length=128)


async def _run_sandbox_ddl(statement: str) -> None:
    """Execute a pre-approved allowlisted DDL statement against sandbox-postgres only."""
    conn = await asyncpg.connect(_sandbox_dsn(), timeout=5.0)
    try:
        await conn.execute(statement)
    finally:
        await conn.close()


async def _set_orders_faults(payload: dict[str, Any]) -> None:
    token = os.getenv("INTERNAL_SANDBOX_TOKEN", "")
    async with httpx.AsyncClient(timeout=5.0) as client:
        resp = await client.post(
            f"{_orders_url()}/internal/faults/state",
            headers={"X-Sandbox-Token": token},
            json=payload,
        )
        resp.raise_for_status()


async def _set_inventory_faults(payload: dict[str, Any]) -> None:
    token = os.getenv("INTERNAL_SANDBOX_TOKEN", "")
    async with httpx.AsyncClient(timeout=5.0) as client:
        resp = await client.post(
            f"{_inventory_url()}/internal/faults/state",
            headers={"X-Sandbox-Token": token},
            json=payload,
        )
        resp.raise_for_status()


async def _reset_all_faults() -> None:
    await _run_sandbox_ddl(
        "CREATE INDEX IF NOT EXISTS ix_orders_customer_id_created_at "
        "ON orders (customer_id, created_at)"
    )
    await _set_orders_faults({"reset_all": True})
    await _set_inventory_faults({"mode": "healthy"})


async def _auto_expire_after(seconds: int) -> None:
    try:
        await asyncio.sleep(seconds)
        async with STATE.lock:
            if STATE.lifecycle == "ACTIVE":
                STATE.lifecycle = "RESETTING"
                try:
                    await _reset_all_faults()
                    STATE.lifecycle = "INACTIVE"
                    STATE.active_scenario_id = None
                    STATE.activated_at = None
                    STATE.expires_at = None
                except Exception as exc:
                    STATE.lifecycle = "FAILED"
                    STATE.last_error = type(exc).__name__
    except asyncio.CancelledError:
        return


@app.get("/health")
def health() -> dict[str, str]:
    """Health check endpoint."""
    return {"status": "ok", "service": "sandbox-executor", "mode": "isolated"}


@app.get("/scenarios")
def list_scenarios(
    x_sandbox_token: str | None = Header(default=None),
) -> list[dict[str, Any]]:
    """Return allowlisted scenario catalog (no ground-truth answers)."""
    _verify_internal_token(x_sandbox_token)
    return [
        {
            "scenario_id": s.scenario_id,
            "name": s.name,
            "description": s.description,
            "affected_service": s.affected_service,
            "fault_category": s.fault_category,
            "expected_symptoms": s.expected_symptoms,
            "max_duration_seconds": s.max_duration_seconds,
            "default_load_target": s.default_load_target,
        }
        for s in SCENARIO_REGISTRY.values()
    ]


@app.get("/status")
async def get_status(
    x_sandbox_token: str | None = Header(default=None),
) -> dict[str, Any]:
    """Return active scenario lifecycle and sandbox dependency health."""
    _verify_internal_token(x_sandbox_token)
    orders_health = "unknown"
    inventory_health = "unknown"
    async with httpx.AsyncClient(timeout=2.0) as client:
        try:
            r1 = await client.get(f"{_orders_url()}/health")
            orders_health = "ok" if r1.status_code == 200 else f"http_{r1.status_code}"
        except Exception:
            orders_health = "unreachable"
        try:
            r2 = await client.get(f"{_inventory_url()}/health")
            inventory_health = "ok" if r2.status_code == 200 else f"http_{r2.status_code}"
        except Exception:
            inventory_health = "unreachable"

    return {
        "lifecycle": STATE.lifecycle,
        "active_scenario_id": STATE.active_scenario_id,
        "activated_at": STATE.activated_at,
        "expires_at": STATE.expires_at,
        "last_error": STATE.last_error,
        "orders_api_health": orders_health,
        "inventory_service_health": inventory_health,
    }


@app.post("/scenarios/{scenario_id}/activate")
async def activate_scenario(
    scenario_id: str,
    payload: ScenarioActivateRequest,
    x_sandbox_token: str | None = Header(default=None),
) -> dict[str, Any]:
    """Activate a single allowlisted incident scenario with bounded TTL."""
    _verify_internal_token(x_sandbox_token)
    if scenario_id not in SCENARIO_REGISTRY:
        raise HTTPException(status_code=404, detail=f"Unknown scenario: {scenario_id}")

    if payload.idempotency_key in STATE.idempotency_keys:
        return STATE.idempotency_keys[payload.idempotency_key]

    scenario = SCENARIO_REGISTRY[scenario_id]
    ttl = min(payload.duration_seconds, scenario.max_duration_seconds)

    async with STATE.lock:
        if STATE.lifecycle in ("ACTIVE", "ACTIVATING", "RESETTING"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot activate while sandbox lifecycle is {STATE.lifecycle}",
            )

        STATE.lifecycle = "ACTIVATING"
        STATE.last_error = None
        try:
            if scenario_id == "INC-001":
                await _run_sandbox_ddl(
                    "DROP INDEX IF EXISTS ix_orders_customer_id_created_at"
                )
            elif scenario_id == "INC-002":
                await _set_orders_faults({"code_regression_enabled": True, "ttl_seconds": ttl})
            elif scenario_id == "INC-003":
                await _set_orders_faults(
                    {
                        "pool_exhaustion_enabled": True,
                        "held_connections_target": 7,
                        "ttl_seconds": ttl,
                    }
                )
            elif scenario_id == "INC-004":
                await _set_inventory_faults({"mode": "error_503", "ttl_seconds": ttl})
            elif scenario_id == "INC-005":
                await _set_orders_faults(
                    {
                        "cpu_regression_enabled": True,
                        "cpu_iterations": 2_500_000,
                        "ttl_seconds": ttl,
                    }
                )
        except Exception as exc:
            STATE.lifecycle = "FAILED"
            STATE.last_error = type(exc).__name__
            raise HTTPException(
                status_code=500, detail=f"Scenario activation failed: {type(exc).__name__}"
            ) from exc

        now = datetime.now(UTC)
        STATE.lifecycle = "ACTIVE"
        STATE.active_scenario_id = scenario_id
        STATE.activated_at = now.isoformat()
        STATE.expires_at = (now + timedelta(seconds=ttl)).isoformat()

        if STATE.expiry_task and not STATE.expiry_task.done():
            STATE.expiry_task.cancel()
        STATE.expiry_task = asyncio.create_task(_auto_expire_after(ttl))

        result = {
            "lifecycle": STATE.lifecycle,
            "active_scenario_id": STATE.active_scenario_id,
            "activated_at": STATE.activated_at,
            "expires_at": STATE.expires_at,
        }
        STATE.idempotency_keys[payload.idempotency_key] = result
        return result


@app.post("/scenarios/reset")
async def reset_scenario(
    x_sandbox_token: str | None = Header(default=None),
) -> dict[str, Any]:
    """Safely reset any active or failed sandbox fault back to healthy baseline."""
    _verify_internal_token(x_sandbox_token)
    async with STATE.lock:
        if STATE.expiry_task and not STATE.expiry_task.done():
            STATE.expiry_task.cancel()
        STATE.lifecycle = "RESETTING"
        try:
            await _reset_all_faults()
        except Exception as exc:
            STATE.lifecycle = "FAILED"
            STATE.last_error = type(exc).__name__
            raise HTTPException(
                status_code=500, detail=f"Scenario reset failed: {type(exc).__name__}"
            ) from exc

        STATE.lifecycle = "INACTIVE"
        STATE.active_scenario_id = None
        STATE.activated_at = None
        STATE.expires_at = None
        STATE.last_error = None
        return {"lifecycle": STATE.lifecycle, "active_scenario_id": None}


@app.post("/load-tests", status_code=202)
async def start_load_test(
    payload: LoadTestCreateRequest,
    x_sandbox_token: str | None = Header(default=None),
) -> dict[str, Any]:
    """Start a bounded load test against orders-api-sandbox."""
    _verify_internal_token(x_sandbox_token)
    run = create_load_test_run(
        target=payload.target,
        concurrency=payload.concurrency,
        rps=payload.rps,
        duration_seconds=payload.duration_seconds,
        timeout_seconds=payload.timeout_seconds,
    )
    STATE.load_runs[run.run_id] = run
    run._task = asyncio.create_task(
        execute_load_test(
            run,
            orders_base_url=_orders_url(),
            warmup_seconds=payload.warmup_seconds,
            seed=payload.seed,
        )
    )
    return run.summary()


@app.get("/load-tests/{run_id}")
def get_load_test(
    run_id: str,
    x_sandbox_token: str | None = Header(default=None),
) -> dict[str, Any]:
    """Fetch load test progress and measured latency/error summary."""
    _verify_internal_token(x_sandbox_token)
    run = STATE.load_runs.get(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Load test run not found")
    return run.summary()


@app.post("/load-tests/{run_id}/cancel")
async def cancel_load_test(
    run_id: str,
    x_sandbox_token: str | None = Header(default=None),
) -> dict[str, Any]:
    """Cancel an in-progress load test cleanly."""
    _verify_internal_token(x_sandbox_token)
    run = STATE.load_runs.get(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Load test run not found")
    if run.status == "running":
        run.status = "cancelled"
        if run._task and not run._task.done():
            run._task.cancel()
    return run.summary()


@app.get("/explain/customer-orders")
async def explain_customer_orders(
    x_sandbox_token: str | None = Header(default=None),
) -> dict[str, Any]:
    """Run bounded read-only EXPLAIN (ANALYZE, BUFFERS) on customer orders lookup."""
    _verify_internal_token(x_sandbox_token)
    conn = await asyncpg.connect(_sandbox_dsn(), timeout=5.0)
    try:
        cid = await conn.fetchval("SELECT id FROM customers LIMIT 1")
        if cid is None:
            raise HTTPException(status_code=404, detail="No seeded customers in sandbox DB")
        plan_json = await conn.fetchval(
            "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) "
            "SELECT id, status, total_amount, created_at "
            "FROM orders WHERE customer_id = $1 "
            "ORDER BY created_at DESC LIMIT 50",
            cid,
        )
        parsed = json.loads(plan_json) if isinstance(plan_json, str) else plan_json
        return {"customer_id": str(cid), "plan": parsed}
    finally:
        await conn.close()


@app.get("/logs/orders")
async def get_orders_logs(
    limit: int = Query(default=50, ge=1, le=200),
    level: str | None = Query(default=None),
    x_sandbox_token: str | None = Header(default=None),
) -> dict[str, Any]:
    """Fetch bounded structured logs from orders-api-sandbox without Docker socket."""
    _verify_internal_token(x_sandbox_token)
    token = os.getenv("INTERNAL_SANDBOX_TOKEN", "")
    async with httpx.AsyncClient(timeout=5.0) as client:
        resp = await client.get(
            f"{_orders_url()}/internal/logs",
            headers={"X-Sandbox-Token": token},
            params={"limit": limit, **({"level": level} if level else {})},
        )
        resp.raise_for_status()
        result: dict[str, Any] = resp.json()
        return result


@app.post("/execute")
def execute_action(
    payload: SandboxExecuteRequest,
    x_sandbox_token: str | None = Header(default=None),
) -> dict[str, str]:
    """Validate internal auth and allowlist for generic action boundary."""
    _verify_internal_token(x_sandbox_token)
    if payload.action not in ALLOWED_ACTIONS:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Action not in allowlist",
        )
    return {"status": "accepted", "action": payload.action, "target_id": payload.target_id}


class RemediationActionRequest(BaseModel):
    """Typed, allowlisted Phase 6 remediation execution request (never scenario reset)."""

    action_id: Literal[
        "restore_approved_index",
        "recover_sandbox_connection_pool",
        "restore_sandbox_dependency",
        "restore_approved_application_implementation",
    ]
    parameters: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str = Field(min_length=8, max_length=128)
    plan_id: str = Field(min_length=1, max_length=128)
    plan_hash: str = Field(min_length=16, max_length=128)
    approval_id: str = Field(min_length=1, max_length=128)


class RemediationRollbackRequest(BaseModel):
    """Typed, allowlisted Phase 6 rollback execution request."""

    action_id: Literal[
        "drop_restored_index",
        "restore_dependency_previous_mode",
        "restore_application_previous_mode",
    ]
    pre_state: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str = Field(min_length=8, max_length=128)
    execution_id: str = Field(min_length=1, max_length=128)


_REMEDIATION_RECEIPTS: dict[str, dict[str, Any]] = {}


@app.get("/internal/remediation/state")
async def get_remediation_resource_state(
    x_sandbox_token: str | None = Header(default=None),
) -> dict[str, Any]:
    """Inspect current sandbox resource state for preflight and reconciliation."""
    _verify_internal_token(x_sandbox_token)
    index_exists = False
    conn = await asyncpg.connect(_sandbox_dsn(), timeout=5.0)
    try:
        row = await conn.fetchrow(
            "SELECT i.relname, ix.indisvalid FROM pg_index ix "
            "JOIN pg_class i ON i.oid = ix.indexrelid "
            "WHERE i.relname = 'ix_orders_customer_id_created_at'"
        )
        index_exists = bool(row and row["indisvalid"])
    finally:
        await conn.close()

    orders_ok = False
    inventory_ok = False
    async with httpx.AsyncClient(timeout=3.0) as client:
        try:
            r1 = await client.get(f"{_orders_url()}/ready")
            orders_ok = r1.status_code == 200
        except Exception:
            orders_ok = False
        try:
            r2 = await client.get(f"{_inventory_url()}/health")
            inventory_ok = r2.status_code == 200
        except Exception:
            inventory_ok = False

    return {
        "index_ix_orders_customer_id_created_at_valid": index_exists,
        "orders_api_ready": orders_ok,
        "inventory_service_healthy": inventory_ok,
        "checked_at": datetime.now(UTC).isoformat(),
    }


@app.post("/internal/remediation/execute")
async def execute_remediation_action(
    payload: RemediationActionRequest,
    x_sandbox_token: str | None = Header(default=None),
) -> dict[str, Any]:
    """Execute one allowlisted Phase 6 sandbox remediation action (separate from reset_scenario)."""
    _verify_internal_token(x_sandbox_token)
    if payload.idempotency_key in _REMEDIATION_RECEIPTS:
        return _REMEDIATION_RECEIPTS[payload.idempotency_key]

    token = os.getenv("INTERNAL_SANDBOX_TOKEN", "")
    pre_state: dict[str, Any] = {}
    post_state: dict[str, Any] = {}
    details = ""

    if payload.action_id == "restore_approved_index":
        index_name = str(
            payload.parameters.get("index_name", "ix_orders_customer_id_created_at")
        )
        if index_name != "ix_orders_customer_id_created_at":
            raise HTTPException(status_code=400, detail="Index identifier not in allowlist")
        conn = await asyncpg.connect(_sandbox_dsn(), timeout=5.0)
        try:
            async with conn.transaction():
                await conn.execute("SET LOCAL statement_timeout = '5000ms'")
                await conn.execute("SET LOCAL lock_timeout = '2000ms'")
                existing = await conn.fetchrow(
                    "SELECT ix.indisvalid FROM pg_index ix "
                    "JOIN pg_class i ON i.oid = ix.indexrelid "
                    "WHERE i.relname = $1",
                    index_name,
                )
                pre_state = {"index_name": index_name, "existed": bool(existing)}
                if not existing:
                    await conn.execute(
                        "CREATE INDEX IF NOT EXISTS ix_orders_customer_id_created_at "
                        "ON orders (customer_id, created_at)"
                    )
                verified = await conn.fetchrow(
                    "SELECT ix.indisvalid FROM pg_index ix "
                    "JOIN pg_class i ON i.oid = ix.indexrelid "
                    "WHERE i.relname = $1",
                    index_name,
                )
                valid = bool(verified and verified["indisvalid"])
                post_state = {"index_name": index_name, "valid": valid}
                details = (
                    "Index already existed (idempotent)."
                    if pre_state["existed"]
                    else "Created and verified sandbox index ix_orders_customer_id_created_at."
                )
        finally:
            await conn.close()

    elif payload.action_id == "recover_sandbox_connection_pool":
        pre_state = {"pool_recovery_requested": True}
        await _set_orders_faults({"pool_exhaustion_enabled": False})
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.get(f"{_orders_url()}/health")
            post_state = {"orders_health_status": r.status_code, "pool_released": True}
        details = "Released held sandbox DB connections in orders-api-sandbox."

    elif payload.action_id == "restore_sandbox_dependency":
        async with httpx.AsyncClient(timeout=5.0) as client:
            pre_r = await client.get(f"{_inventory_url()}/health")
            pre_state = {"inventory_healthy_before": pre_r.status_code == 200}
            await _set_inventory_faults({"mode": "healthy"})
            post_r = await client.get(f"{_inventory_url()}/health")
            post_state = {"inventory_healthy_after": post_r.status_code == 200}
        details = "Restored inventory-service-sandbox dependency to healthy mode."

    elif payload.action_id == "restore_approved_application_implementation":
        mode = str(payload.parameters.get("target_mode", "optimized_v1"))
        if mode != "optimized_v1":
            raise HTTPException(status_code=400, detail="Unsupported implementation mode")
        pre_state = {"implementation_mode_before": "degraded"}
        await _set_orders_faults(
            {"code_regression_enabled": False, "cpu_regression_enabled": False}
        )
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.get(f"{_orders_url()}/ready")
            post_state = {"orders_ready_status": r.status_code, "implementation_mode": mode}
        details = "Switched orders-api-sandbox to prevalidated optimized_v1 implementation."

    receipt = {
        "status": "SUCCEEDED",
        "action_id": payload.action_id,
        "idempotency_key": payload.idempotency_key,
        "plan_id": payload.plan_id,
        "approval_id": payload.approval_id,
        "pre_state": pre_state,
        "post_state": post_state,
        "details": details,
        "executed_at": datetime.now(UTC).isoformat(),
    }
    _REMEDIATION_RECEIPTS[payload.idempotency_key] = receipt
    return receipt


@app.post("/internal/remediation/rollback")
async def rollback_remediation_action(
    payload: RemediationRollbackRequest,
    x_sandbox_token: str | None = Header(default=None),
) -> dict[str, Any]:
    """Execute one allowlisted Phase 6 rollback action using captured pre_state."""
    _verify_internal_token(x_sandbox_token)
    if payload.action_id == "drop_restored_index":
        if payload.pre_state.get("existed") is True:
            return {
                "status": "SKIPPED",
                "details": "Index existed before remediation; refusing destructive drop.",
            }
        conn = await asyncpg.connect(_sandbox_dsn(), timeout=5.0)
        try:
            async with conn.transaction():
                await conn.execute("SET LOCAL statement_timeout = '5000ms'")
                await conn.execute("DROP INDEX IF EXISTS ix_orders_customer_id_created_at")
        finally:
            await conn.close()
        return {"status": "ROLLED_BACK", "details": "Dropped restored index."}

    if payload.action_id == "restore_dependency_previous_mode":
        if payload.pre_state.get("inventory_healthy_before") is False:
            await _set_inventory_faults({"mode": "error_503"})
            return {"status": "ROLLED_BACK", "details": "Restored inventory pre-remediation state."}
        return {"status": "SKIPPED", "details": "Inventory was already healthy before action."}

    if payload.action_id == "restore_application_previous_mode":
        return {
            "status": "SKIPPED",
            "details": "Automatic re-injection of application fault requires explicit operator action.",
        }
    raise HTTPException(status_code=400, detail="Unsupported rollback action")
