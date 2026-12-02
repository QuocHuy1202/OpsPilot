"""Orders API Sandbox FastAPI application."""

import hmac
import time
from collections.abc import Awaitable, Callable
from decimal import Decimal
from typing import Annotated, Any
from uuid import UUID, uuid4

import httpx
import structlog
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import func, select, text
from sqlalchemy.exc import TimeoutError as SATimeoutError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import get_orders_settings
from app.db import get_sandbox_db, get_sandbox_engine
from app.faults import FAULT_STATE
from app.models import Customer, Order, OrderItem, Product
from app.observability import (
    ORDERS_DB_POOL_CHECKED_OUT,
    ORDERS_DB_POOL_SIZE,
    ORDERS_DB_POOL_TIMEOUTS_TOTAL,
    ORDERS_DB_QUERY_DURATION_SECONDS,
    ORDERS_DEPENDENCY_DURATION_SECONDS,
    ORDERS_DEPENDENCY_FAILURES_TOTAL,
    ORDERS_HTTP_DURATION_SECONDS,
    ORDERS_HTTP_ERRORS_TOTAL,
    ORDERS_HTTP_REQUESTS_TOTAL,
    append_log_entry,
    configure_orders_logging,
    configure_orders_otel,
    current_trace_id,
    get_recent_logs,
    get_recent_traces,
    render_metrics,
    sanitize_log_text,
    utc_iso,
)
from app.schemas import (
    CustomerOut,
    FaultStateUpdate,
    OrderCreate,
    OrderDetailOut,
    OrderItemOut,
    OrderOut,
    OrderStatisticsOut,
    OrderStatusFilter,
    PaginatedCustomers,
    PaginatedOrders,
    PaginatedProducts,
    ProductOut,
)


def _verify_internal_token(x_sandbox_token: str | None) -> None:
    expected = get_orders_settings().internal_sandbox_token
    if not expected or not x_sandbox_token or not hmac.compare_digest(x_sandbox_token, expected):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing internal sandbox token",
        )


def _update_pool_gauges() -> None:
    try:
        pool = get_sandbox_engine().pool
        checked_out = getattr(pool, "checkedout", None)
        size = getattr(pool, "size", None)
        if callable(checked_out):
            ORDERS_DB_POOL_CHECKED_OUT.set(float(checked_out()))
        if callable(size):
            ORDERS_DB_POOL_SIZE.set(float(size()))
    except Exception:
        pass


def _route_label(request: Request) -> str:
    route = request.scope.get("route")
    path = getattr(route, "path", None)
    return str(path or request.url.path)


def _bounded_cpu_work(iterations: int) -> int:
    """Bounded deterministic CPU computation for INC-005 simulation."""
    acc = 0
    for i in range(1, iterations + 1):
        acc = (acc + (i * 2654435761)) % 1_000_000_007
    return acc


def create_orders_app() -> FastAPI:
    """Construct the Orders API sandbox FastAPI application."""
    settings = get_orders_settings()
    configure_orders_logging(settings.log_level)

    app = FastAPI(title="Orders API (Sandbox)", version="0.2.0")
    configure_orders_otel(app, settings)
    logger = structlog.get_logger("orders-api-sandbox")

    @app.middleware("http")
    async def observability_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        request_id = request.headers.get("X-Request-ID") or str(uuid4())
        request.state.request_id = request_id
        trace_id = current_trace_id()
        from opentelemetry import trace as otel_trace

        otel_trace.get_current_span().set_attribute("http.request_id", request_id)
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id, trace_id=trace_id)

        start = time.perf_counter()
        exc_type: str | None = None
        err_detail: str | None = None
        try:
            response = await call_next(request)
            status_code = response.status_code
        except Exception as exc:
            status_code = 500
            exc_type = type(exc).__name__
            err_detail = sanitize_log_text(str(exc))
            response = JSONResponse(
                status_code=500,
                content={
                    "code": "INTERNAL_ERROR",
                    "message": "Unhandled sandbox application error",
                    "request_id": request_id,
                },
            )

        elapsed = time.perf_counter() - start
        endpoint = _route_label(request)
        status_str = str(status_code)

        ORDERS_HTTP_REQUESTS_TOTAL.labels(
            method=request.method,
            endpoint=endpoint,
            status_code=status_str,
        ).inc()
        ORDERS_HTTP_DURATION_SECONDS.labels(method=request.method, endpoint=endpoint).observe(
            elapsed
        )
        if status_code >= 400:
            ORDERS_HTTP_ERRORS_TOTAL.labels(
                method=request.method,
                endpoint=endpoint,
                status_code=status_str,
            ).inc()

        _update_pool_gauges()
        response.headers["X-Request-ID"] = request_id

        severity = "ERROR" if status_code >= 500 else ("WARNING" if status_code >= 400 else "INFO")
        log_entry = {
            "timestamp": utc_iso(),
            "severity": severity,
            "service_name": settings.otel_service_name,
            "request_id": request_id,
            "trace_id": trace_id,
            "method": request.method,
            "endpoint": endpoint,
            "status": status_code,
            "duration_ms": round(elapsed * 1000, 2),
            "exception_type": exc_type,
            "error": err_detail,
        }
        append_log_entry(log_entry)
        if status_code >= 500:
            logger.error("http_request_failed", **log_entry)
        else:
            logger.info("http_request", **log_entry)
        return response

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "orders-api-sandbox"}

    @app.get("/ready")
    async def ready(
        session: Annotated[AsyncSession, Depends(get_sandbox_db)],
    ) -> JSONResponse:
        db_ok = False
        dep_ok = False
        try:
            await session.execute(text("SELECT 1"))
            db_ok = True
        except Exception:
            db_ok = False

        try:
            async with httpx.AsyncClient(timeout=settings.inventory_timeout_seconds) as client:
                resp = await client.get(f"{settings.inventory_service_url}/health")
                dep_ok = resp.status_code == 200
        except Exception:
            dep_ok = False

        overall_ok = db_ok and dep_ok
        return JSONResponse(
            status_code=200 if overall_ok else 503,
            content={
                "status": "ready" if overall_ok else "degraded",
                "database": "ok" if db_ok else "unavailable",
                "inventory_service": "ok" if dep_ok else "unavailable",
            },
        )

    @app.get("/metrics")
    def metrics() -> Response:
        payload, content_type = render_metrics()
        return Response(content=payload, media_type=content_type)

    @app.get("/api/customers", response_model=PaginatedCustomers)
    async def list_customers(
        session: Annotated[AsyncSession, Depends(get_sandbox_db)],
        limit: int = Query(default=20, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
        tier: str | None = Query(default=None),
    ) -> PaginatedCustomers:
        t0 = time.perf_counter()
        stmt = select(Customer)
        count_stmt = select(func.count(Customer.id))
        if tier:
            stmt = stmt.where(Customer.tier == tier)
            count_stmt = count_stmt.where(Customer.tier == tier)
        total = int((await session.execute(count_stmt)).scalar_one() or 0)
        rows = (
            (await session.execute(stmt.order_by(Customer.created_at.desc()).limit(limit).offset(offset)))
            .scalars()
            .all()
        )
        ORDERS_DB_QUERY_DURATION_SECONDS.labels(operation="list_customers").observe(
            time.perf_counter() - t0
        )
        return PaginatedCustomers(
            items=[
                CustomerOut(
                    id=c.id, code=c.code, name=c.name, tier=c.tier, created_at=c.created_at
                )
                for c in rows
            ],
            total=total,
            limit=limit,
            offset=offset,
        )

    @app.get("/api/products", response_model=PaginatedProducts)
    async def list_products(
        session: Annotated[AsyncSession, Depends(get_sandbox_db)],
        limit: int = Query(default=20, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
        category: str | None = Query(default=None),
    ) -> PaginatedProducts:
        t0 = time.perf_counter()
        stmt = select(Product)
        count_stmt = select(func.count(Product.id))
        if category:
            stmt = stmt.where(Product.category == category)
            count_stmt = count_stmt.where(Product.category == category)
        total = int((await session.execute(count_stmt)).scalar_one() or 0)
        rows = (
            (await session.execute(stmt.order_by(Product.sku.asc()).limit(limit).offset(offset)))
            .scalars()
            .all()
        )
        ORDERS_DB_QUERY_DURATION_SECONDS.labels(operation="list_products").observe(
            time.perf_counter() - t0
        )
        return PaginatedProducts(
            items=[
                ProductOut(
                    id=p.id,
                    sku=p.sku,
                    name=p.name,
                    category=p.category,
                    price=p.price,
                    stock_qty=p.stock_qty,
                    created_at=p.created_at,
                )
                for p in rows
            ],
            total=total,
            limit=limit,
            offset=offset,
        )

    @app.get("/api/orders", response_model=PaginatedOrders)
    async def list_orders(
        session: Annotated[AsyncSession, Depends(get_sandbox_db)],
        limit: int = Query(default=20, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
        status_filter: OrderStatusFilter | None = Query(default=None, alias="status"),
    ) -> PaginatedOrders:
        t0 = time.perf_counter()
        try:
            stmt = select(Order)
            count_stmt = select(func.count(Order.id))
            if status_filter:
                stmt = stmt.where(Order.status == status_filter)
                count_stmt = count_stmt.where(Order.status == status_filter)
            total = int((await session.execute(count_stmt)).scalar_one() or 0)
            rows = (
                (
                    await session.execute(
                        stmt.order_by(Order.created_at.desc()).limit(limit).offset(offset)
                    )
                )
                .scalars()
                .all()
            )
        except SATimeoutError as exc:
            ORDERS_DB_POOL_TIMEOUTS_TOTAL.inc()
            raise HTTPException(
                status_code=503, detail="Database connection pool timeout"
            ) from exc
        finally:
            ORDERS_DB_QUERY_DURATION_SECONDS.labels(operation="list_orders").observe(
                time.perf_counter() - t0
            )
        return PaginatedOrders(
            items=[
                OrderOut(
                    id=o.id,
                    customer_id=o.customer_id,
                    status=o.status,
                    total_amount=o.total_amount,
                    created_at=o.created_at,
                )
                for o in rows
            ],
            total=total,
            limit=limit,
            offset=offset,
        )

    @app.get("/api/orders/statistics", response_model=OrderStatisticsOut)
    async def get_order_statistics(
        session: Annotated[AsyncSession, Depends(get_sandbox_db)],
    ) -> OrderStatisticsOut:
        t0 = time.perf_counter()
        try:
            rows = (
                await session.execute(
                    select(Order.status, func.count(Order.id), func.coalesce(func.sum(Order.total_amount), 0))
                    .group_by(Order.status)
                )
            ).all()
        except SATimeoutError as exc:
            ORDERS_DB_POOL_TIMEOUTS_TOTAL.inc()
            raise HTTPException(
                status_code=503, detail="Database connection pool timeout"
            ) from exc
        finally:
            ORDERS_DB_QUERY_DURATION_SECONDS.labels(operation="order_statistics").observe(
                time.perf_counter() - t0
            )

        by_status: dict[str, int] = {}
        total_orders = 0
        total_revenue = Decimal("0.00")
        for st, cnt, rev in rows:
            c = int(cnt or 0)
            by_status[str(st)] = c
            total_orders += c
            total_revenue += Decimal(str(rev or 0))

        checksum: int | None = None
        if FAULT_STATE.cpu_regression_enabled:
            checksum = _bounded_cpu_work(FAULT_STATE.cpu_iterations)

        return OrderStatisticsOut(
            total_orders=total_orders,
            total_revenue=total_revenue,
            by_status=by_status,
            computation_checksum=checksum,
        )

    @app.get("/api/orders/customer/{customer_id}", response_model=list[OrderOut])
    async def get_orders_by_customer(
        customer_id: UUID,
        session: Annotated[AsyncSession, Depends(get_sandbox_db)],
        limit: int = Query(default=50, ge=1, le=200),
    ) -> list[OrderOut]:
        t0 = time.perf_counter()
        try:
            rows = (
                (
                    await session.execute(
                        select(Order)
                        .where(Order.customer_id == customer_id)
                        .order_by(Order.created_at.desc())
                        .limit(limit)
                    )
                )
                .scalars()
                .all()
            )
        except SATimeoutError as exc:
            ORDERS_DB_POOL_TIMEOUTS_TOTAL.inc()
            raise HTTPException(
                status_code=503, detail="Database connection pool timeout"
            ) from exc
        finally:
            ORDERS_DB_QUERY_DURATION_SECONDS.labels(operation="orders_by_customer").observe(
                time.perf_counter() - t0
            )

        return [
            OrderOut(
                id=o.id,
                customer_id=o.customer_id,
                status=o.status,
                total_amount=o.total_amount,
                created_at=o.created_at,
            )
            for o in rows
        ]

    @app.get("/api/orders/{order_id}", response_model=OrderDetailOut)
    async def get_order_detail(
        order_id: UUID,
        session: Annotated[AsyncSession, Depends(get_sandbox_db)],
    ) -> OrderDetailOut:
        t0 = time.perf_counter()
        try:
            order = (
                await session.execute(
                    select(Order)
                    .options(selectinload(Order.items))
                    .where(Order.id == order_id)
                )
            ).scalar_one_or_none()
        except SATimeoutError as exc:
            ORDERS_DB_POOL_TIMEOUTS_TOTAL.inc()
            raise HTTPException(
                status_code=503, detail="Database connection pool timeout"
            ) from exc
        finally:
            ORDERS_DB_QUERY_DURATION_SECONDS.labels(operation="get_order_detail").observe(
                time.perf_counter() - t0
            )

        if order is None:
            raise HTTPException(status_code=404, detail="Order not found")

        return OrderDetailOut(
            id=order.id,
            customer_id=order.customer_id,
            status=order.status,
            total_amount=order.total_amount,
            created_at=order.created_at,
            items=[
                OrderItemOut(
                    id=i.id,
                    product_id=i.product_id,
                    quantity=i.quantity,
                    unit_price=i.unit_price,
                )
                for i in order.items
            ],
        )

    @app.post("/api/orders", response_model=OrderDetailOut, status_code=201)
    async def create_order(
        payload: OrderCreate,
        session: Annotated[AsyncSession, Depends(get_sandbox_db)],
    ) -> OrderDetailOut:
        if FAULT_STATE.code_regression_enabled:
            # Deterministic regression simulating a Null/KeyError bug in pricing calculation
            discount_map: dict[str, Decimal] = {}
            _ = discount_map["default_tier_rate"]  # raises KeyError -> real HTTP 500

        customer = (
            await session.execute(select(Customer).where(Customer.id == payload.customer_id))
        ).scalar_one_or_none()
        if customer is None:
            raise HTTPException(status_code=404, detail="Customer not found")

        product_ids = [item.product_id for item in payload.items]
        products = (
            (await session.execute(select(Product).where(Product.id.in_(product_ids))))
            .scalars()
            .all()
        )
        products_by_id = {p.id: p for p in products}
        if len(products_by_id) != len(set(product_ids)):
            raise HTTPException(status_code=404, detail="One or more products not found")

        # Call downstream inventory dependency with bounded timeout
        dep_start = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=settings.inventory_timeout_seconds) as client:
                for item in payload.items:
                    resp = await client.get(
                        f"{settings.inventory_service_url}/api/inventory/{item.product_id}/check",
                        params={"quantity": item.quantity},
                    )
                    if resp.status_code >= 500:
                        ORDERS_DEPENDENCY_FAILURES_TOTAL.labels(
                            dependency="inventory-service", reason="http_5xx"
                        ).inc()
                        raise HTTPException(
                            status_code=502,
                            detail="Downstream inventory service returned an error",
                        )
        except httpx.TimeoutException as exc:
            ORDERS_DEPENDENCY_FAILURES_TOTAL.labels(
                dependency="inventory-service", reason="timeout"
            ).inc()
            raise HTTPException(
                status_code=504, detail="Downstream inventory service timed out"
            ) from exc
        except httpx.RequestError as exc:
            ORDERS_DEPENDENCY_FAILURES_TOTAL.labels(
                dependency="inventory-service", reason="connection_error"
            ).inc()
            raise HTTPException(
                status_code=502, detail="Downstream inventory service unreachable"
            ) from exc
        finally:
            ORDERS_DEPENDENCY_DURATION_SECONDS.labels(dependency="inventory-service").observe(
                time.perf_counter() - dep_start
            )

        total = Decimal("0.00")
        order = Order(customer_id=customer.id, status="confirmed", total_amount=Decimal("0.00"))
        session.add(order)
        await session.flush()

        created_items: list[OrderItem] = []
        for item in payload.items:
            prod = products_by_id[item.product_id]
            total += prod.price * item.quantity
            oi = OrderItem(
                order_id=order.id,
                product_id=prod.id,
                quantity=item.quantity,
                unit_price=prod.price,
            )
            session.add(oi)
            created_items.append(oi)

        order.total_amount = total
        await session.flush()

        return OrderDetailOut(
            id=order.id,
            customer_id=order.customer_id,
            status=order.status,
            total_amount=order.total_amount,
            created_at=order.created_at,
            items=[
                OrderItemOut(
                    id=i.id,
                    product_id=i.product_id,
                    quantity=i.quantity,
                    unit_price=i.unit_price,
                )
                for i in created_items
            ],
        )

    @app.get("/internal/faults/state")
    def get_fault_state(
        x_sandbox_token: str | None = Header(default=None),
    ) -> dict[str, Any]:
        _verify_internal_token(x_sandbox_token)
        return FAULT_STATE.snapshot()

    @app.post("/internal/faults/state")
    async def update_fault_state(
        payload: FaultStateUpdate,
        x_sandbox_token: str | None = Header(default=None),
    ) -> dict[str, Any]:
        _verify_internal_token(x_sandbox_token)
        if payload.reset_all:
            return await FAULT_STATE.reset_all()
        return await FAULT_STATE.apply(
            code_regression_enabled=payload.code_regression_enabled,
            cpu_regression_enabled=payload.cpu_regression_enabled,
            cpu_iterations=payload.cpu_iterations,
            pool_exhaustion_enabled=payload.pool_exhaustion_enabled,
            held_connections_target=payload.held_connections_target,
            ttl_seconds=payload.ttl_seconds,
        )

    @app.get("/internal/logs")
    def read_internal_logs(
        limit: int = Query(default=100, ge=1, le=500),
        level: str | None = Query(default=None),
        x_sandbox_token: str | None = Header(default=None),
    ) -> dict[str, Any]:
        _verify_internal_token(x_sandbox_token)
        return {"items": get_recent_logs(limit=limit, level=level)}

    @app.get("/internal/traces")
    def read_internal_traces(
        trace_id: str | None = Query(default=None),
        request_id: str | None = Query(default=None),
        limit: int = Query(default=50, ge=1, le=200),
        x_sandbox_token: str | None = Header(default=None),
    ) -> dict[str, Any]:
        _verify_internal_token(x_sandbox_token)
        return {"items": get_recent_traces(trace_id=trace_id, request_id=request_id, limit=limit)}

    return app


app = create_orders_app()
