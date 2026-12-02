"""Read-only PostgreSQL database investigation provider using sandbox_readonly role."""

import json
import re
from typing import Any, Literal

import asyncpg
import httpx
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.tools.contracts import (
    EvidenceRecord,
    ExecutionContext,
    ProviderFailureError,
    ProviderOutput,
    utc_now,
)

ALLOWED_SANDBOX_TABLES = frozenset({"customers", "products", "orders", "order_items"})
EXPLAIN_TEMPLATES: dict[str, str] = {
    "customer_orders_lookup": (
        "SELECT id, status, total_amount, created_at FROM orders "
        "WHERE customer_id = $1 ORDER BY created_at DESC LIMIT 50"
    ),
    "orders_by_status": (
        "SELECT id, customer_id, total_amount, created_at FROM orders "
        "WHERE status = $1 ORDER BY created_at DESC LIMIT 50"
    ),
    "order_statistics_agg": (
        "SELECT status, COUNT(*), COALESCE(SUM(total_amount), 0) FROM orders GROUP BY status"
    ),
}
_LITERAL_RE = re.compile(r"'[^']*'")


class EmptyInput(BaseModel):
    """Empty input schema."""


class SlowQueriesInput(BaseModel):
    """Input for get_slow_queries."""

    limit: int = Field(default=10, ge=1, le=50)


class TableIndexesInput(BaseModel):
    """Input for get_table_indexes."""

    table_name: Literal["customers", "products", "orders", "order_items"] = "orders"


class ExplainQueryInput(BaseModel):
    """Template-restricted EXPLAIN input (no arbitrary SQL)."""

    template_id: Literal["customer_orders_lookup", "orders_by_status", "order_statistics_agg"] = (
        "customer_orders_lookup"
    )
    analyze: bool = False


def _ro_dsn() -> str:
    dsn = get_settings().sandbox_readonly_database_url
    return dsn.replace("postgresql+asyncpg://", "postgresql://").replace(
        "postgresql+psycopg://", "postgresql://"
    )


async def _connect_ro() -> asyncpg.Connection:
    try:
        conn = await asyncpg.connect(_ro_dsn(), timeout=5.0)
        await conn.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
        await conn.execute("SET statement_timeout = '5000'")
        return conn
    except TimeoutError as exc:
        raise ProviderFailureError(
            status="TIMEOUT", code="SANDBOX_DB_TIMEOUT", message="Sandbox DB connection timed out"
        ) from exc
    except Exception as exc:
        raise ProviderFailureError(
            status="UNAVAILABLE",
            code="SANDBOX_DB_UNAVAILABLE",
            message=f"Sandbox DB unavailable: {type(exc).__name__}",
        ) from exc


async def handle_get_database_stats(_args: BaseModel, _ctx: ExecutionContext) -> ProviderOutput:
    """Retrieve cumulative PostgreSQL statistics from sandbox-postgres."""
    conn = await _connect_ro()
    try:
        db_row = await conn.fetchrow(
            "SELECT pg_database_size(current_database()) AS db_bytes, "
            "xact_commit, xact_rollback, blks_read, blks_hit "
            "FROM pg_stat_database WHERE datname = current_database()"
        )
        active_conns = await conn.fetchval(
            "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database()"
        )
        table_rows = await conn.fetch(
            "SELECT relname, seq_scan, idx_scan, n_live_tup "
            "FROM pg_stat_user_tables WHERE schemaname = 'public' ORDER BY relname"
        )
    finally:
        await conn.close()

    blks_hit = int(db_row["blks_hit"]) if db_row else 0
    blks_read = int(db_row["blks_read"]) if db_row else 0
    hit_ratio = round(blks_hit / (blks_hit + blks_read), 4) if (blks_hit + blks_read) > 0 else 1.0

    obs = {
        "database": "orders_sandbox",
        "db_size_mb": round(int(db_row["db_bytes"]) / (1024 * 1024), 2) if db_row else 0.0,
        "active_server_connections": int(active_conns or 0),
        "xact_commit": int(db_row["xact_commit"]) if db_row else 0,
        "xact_rollback": int(db_row["xact_rollback"]) if db_row else 0,
        "cache_hit_ratio": hit_ratio,
        "tables": [
            {
                "table": r["relname"],
                "seq_scan": int(r["seq_scan"] or 0),
                "idx_scan": int(r["idx_scan"] or 0),
                "live_tuples": int(r["n_live_tup"] or 0),
            }
            for r in table_rows
        ],
    }
    ev = EvidenceRecord(
        evidence_id="ev_db_stats_sandbox",
        source_type="postgres",
        source_service="sandbox-postgres",
        collected_at=utc_now(),
        resource_id="orders_sandbox",
        observation=obs,
        source_ref="sandbox-postgres:pg_stat_database",
    )
    return ProviderOutput(
        data=obs,
        evidence=[ev],
        source="sandbox-postgres-readonly",
        warnings=["PostgreSQL statistics are cumulative since last stats reset"],
    )


async def handle_get_slow_queries(args: BaseModel, _ctx: ExecutionContext) -> ProviderOutput:
    """Retrieve slow-query observations from pg_stat_statements or fallback telemetry."""
    parsed = SlowQueriesInput.model_validate(args)
    conn = await _connect_ro()
    warnings: list[str] = []
    source_used = "pg_stat_statements"
    queries: list[dict[str, Any]] = []
    try:
        has_pgss = await conn.fetchval(
            "SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'pg_stat_statements')"
        )
        if has_pgss:
            rows = await conn.fetch(
                "SELECT queryid::text, query, calls, mean_exec_time, total_exec_time, max_exec_time "
                "FROM pg_stat_statements ORDER BY mean_exec_time DESC LIMIT $1",
                parsed.limit,
            )
            for r in rows:
                queries.append(
                    {
                        "fingerprint": r["queryid"],
                        "normalized_query": _LITERAL_RE.sub("'?'", str(r["query"]))[:300],
                        "calls": int(r["calls"]),
                        "mean_ms": round(float(r["mean_exec_time"]), 2),
                        "total_ms": round(float(r["total_exec_time"]), 2),
                        "max_ms": round(float(r["max_exec_time"]), 2),
                    }
                )
        else:
            source_used = "pg_stat_user_tables+pg_stat_activity"
            warnings.append(
                "pg_stat_statements extension is not enabled; reporting table scan & active query telemetry"
            )
            act_rows = await conn.fetch(
                "SELECT pid, state, EXTRACT(EPOCH FROM (now() - query_start))*1000 AS duration_ms, query "
                "FROM pg_stat_activity WHERE datname = current_database() AND state != 'idle' "
                "ORDER BY duration_ms DESC NULLS LAST LIMIT $1",
                parsed.limit,
            )
            for r in act_rows:
                queries.append(
                    {
                        "fingerprint": f"pid:{r['pid']}",
                        "normalized_query": _LITERAL_RE.sub("'?'", str(r["query"]))[:300],
                        "state": r["state"],
                        "duration_ms": round(float(r["duration_ms"] or 0), 2),
                    }
                )
    finally:
        await conn.close()

    obs = {
        "source": source_used,
        "queries": queries,
    }
    ev = EvidenceRecord(
        evidence_id="ev_db_slow_queries",
        source_type="postgres",
        source_service="sandbox-postgres",
        collected_at=utc_now(),
        resource_id="orders_sandbox",
        observation={"source": source_used, "count": len(queries)},
        source_ref=f"sandbox-postgres:{source_used}",
        completeness="complete" if queries else "empty",
    )
    return ProviderOutput(
        data=obs,
        evidence=[ev],
        source=f"sandbox-postgres:{source_used}",
        warnings=warnings,
    )


async def handle_get_connection_pool_stats(
    _args: BaseModel, _ctx: ExecutionContext
) -> ProviderOutput:
    """Distinguish application SQLAlchemy pool telemetry from PostgreSQL server connections."""
    settings = get_settings()
    app_pool: dict[str, float | None] = {
        "pool_size": None,
        "checked_out": None,
        "timeouts_total": None,
    }
    warnings: list[str] = []
    try:
        async with httpx.AsyncClient(
            base_url=settings.orders_api_sandbox_url, timeout=3.0
        ) as client:
            resp = await client.get("/metrics")
            resp.raise_for_status()
            for line in resp.text.splitlines():
                if line.startswith("orders_db_pool_size "):
                    app_pool["pool_size"] = float(line.split()[-1])
                elif line.startswith("orders_db_pool_checked_out "):
                    app_pool["checked_out"] = float(line.split()[-1])
                elif line.startswith("orders_db_pool_timeouts_total "):
                    app_pool["timeouts_total"] = float(line.split()[-1])
    except Exception as exc:
        warnings.append(f"Application pool metrics unavailable: {type(exc).__name__}")

    conn = await _connect_ro()
    try:
        server_active = await conn.fetchval(
            "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database()"
        )
        server_max = await conn.fetchval("SHOW max_connections")
    finally:
        await conn.close()

    pool_size = app_pool["pool_size"] or 0.0
    checked_out = app_pool["checked_out"] or 0.0
    utilization = round(checked_out / pool_size, 4) if pool_size > 0 else None

    obs = {
        "application_pool": {
            "pool_size": app_pool["pool_size"],
            "checked_out": app_pool["checked_out"],
            "available": max(0.0, pool_size - checked_out) if pool_size > 0 else None,
            "utilization": utilization,
            "acquisition_timeouts_total": app_pool["timeouts_total"],
        },
        "postgres_server": {
            "active_connections": int(server_active or 0),
            "max_connections": int(server_max or 0),
        },
    }
    ev = EvidenceRecord(
        evidence_id="ev_db_pool_stats",
        source_type="postgres+metrics",
        source_service="orders-api-sandbox",
        collected_at=utc_now(),
        resource_id="orders_sandbox_pool",
        observation=obs,
        source_ref="orders-api-sandbox:/metrics + pg_stat_activity",
    )
    return ProviderOutput(
        data=obs,
        evidence=[ev],
        source="sandbox-pool-telemetry",
        warnings=warnings,
    )


async def handle_get_table_indexes(args: BaseModel, _ctx: ExecutionContext) -> ProviderOutput:
    """Inspect index metadata for an allowlisted sandbox table."""
    parsed = TableIndexesInput.model_validate(args)
    if parsed.table_name not in ALLOWED_SANDBOX_TABLES:
        raise ProviderFailureError(
            status="FORBIDDEN", code="TABLE_FORBIDDEN", message="Table not in allowlist"
        )

    conn = await _connect_ro()
    try:
        rows = await conn.fetch(
            "SELECT i.relname AS index_name, am.amname AS index_type, "
            "ix.indisunique AS is_unique, ix.indisvalid AS is_valid, "
            "pg_get_indexdef(ix.indexrelid) AS index_def, "
            "COALESCE(st.idx_scan, 0) AS idx_scan "
            "FROM pg_class t "
            "JOIN pg_index ix ON t.oid = ix.indrelid "
            "JOIN pg_class i ON i.oid = ix.indexrelid "
            "JOIN pg_am am ON i.relam = am.oid "
            "LEFT JOIN pg_stat_user_indexes st ON st.indexrelid = i.oid "
            "WHERE t.relname = $1 AND t.relnamespace = 'public'::regnamespace "
            "ORDER BY i.relname",
            parsed.table_name,
        )
    finally:
        await conn.close()

    indexes = [
        {
            "index_name": r["index_name"],
            "index_type": r["index_type"],
            "is_unique": bool(r["is_unique"]),
            "is_valid": bool(r["is_valid"]),
            "index_def": r["index_def"],
            "idx_scan": int(r["idx_scan"] or 0),
        }
        for r in rows
    ]
    obs = {"table_name": parsed.table_name, "indexes": indexes}
    ev = EvidenceRecord(
        evidence_id=f"ev_db_indexes_{parsed.table_name}",
        source_type="postgres",
        source_service="sandbox-postgres",
        collected_at=utc_now(),
        resource_id=parsed.table_name,
        observation={"table_name": parsed.table_name, "index_count": len(indexes)},
        source_ref=f"sandbox-postgres:pg_index:{parsed.table_name}",
    )
    return ProviderOutput(data=obs, evidence=[ev], source="sandbox-postgres-readonly")


async def handle_explain_query(args: BaseModel, _ctx: ExecutionContext) -> ProviderOutput:
    """Run EXPLAIN (or bounded EXPLAIN ANALYZE) on an approved read-only query template."""
    parsed = ExplainQueryInput.model_validate(args)
    sql = EXPLAIN_TEMPLATES[parsed.template_id]
    explain_prefix = (
        "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " if parsed.analyze else "EXPLAIN (FORMAT JSON) "
    )

    conn = await _connect_ro()
    try:
        if parsed.template_id == "customer_orders_lookup":
            cid = await conn.fetchval("SELECT id FROM customers LIMIT 1")
            if cid is None:
                raise ProviderFailureError(
                    status="UNAVAILABLE", code="NO_SEED_DATA", message="No customers seeded"
                )
            raw_plan = await conn.fetchval(explain_prefix + sql, cid)
        elif parsed.template_id == "orders_by_status":
            raw_plan = await conn.fetchval(explain_prefix + sql, "confirmed")
        else:
            raw_plan = await conn.fetchval(explain_prefix + sql)
    finally:
        await conn.close()

    plan_obj = json.loads(raw_plan) if isinstance(raw_plan, str) else raw_plan
    obs = {
        "template_id": parsed.template_id,
        "analyze": parsed.analyze,
        "plan": plan_obj,
    }
    ev = EvidenceRecord(
        evidence_id=f"ev_db_explain_{parsed.template_id}",
        source_type="postgres",
        source_service="sandbox-postgres",
        collected_at=utc_now(),
        resource_id=parsed.template_id,
        observation={"template_id": parsed.template_id, "analyze": parsed.analyze},
        source_ref=f"sandbox-postgres:explain:{parsed.template_id}",
    )
    return ProviderOutput(data=obs, evidence=[ev], source="sandbox-postgres-readonly")
