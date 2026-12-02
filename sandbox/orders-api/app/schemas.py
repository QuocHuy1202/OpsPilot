"""Pydantic request and response schemas for Orders API sandbox."""

from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class CustomerOut(BaseModel):
    """Customer summary."""

    id: UUID
    code: str
    name: str
    tier: str
    created_at: datetime


class ProductOut(BaseModel):
    """Product summary."""

    id: UUID
    sku: str
    name: str
    category: str
    price: Decimal
    stock_qty: int
    created_at: datetime


class OrderItemCreate(BaseModel):
    """Order line item creation payload."""

    product_id: UUID
    quantity: int = Field(ge=1, le=50)


class OrderCreate(BaseModel):
    """Create order request."""

    customer_id: UUID
    items: list[OrderItemCreate] = Field(min_length=1, max_length=20)


class OrderItemOut(BaseModel):
    """Order line item response."""

    id: UUID
    product_id: UUID
    quantity: int
    unit_price: Decimal


class OrderOut(BaseModel):
    """Order summary response."""

    id: UUID
    customer_id: UUID
    status: str
    total_amount: Decimal
    created_at: datetime


class OrderDetailOut(OrderOut):
    """Order detail with line items."""

    items: list[OrderItemOut]


class OrderStatisticsOut(BaseModel):
    """Aggregated order statistics."""

    total_orders: int
    total_revenue: Decimal
    by_status: dict[str, int]
    computation_checksum: int | None = None


class FaultStateUpdate(BaseModel):
    """Internal fault toggle request."""

    code_regression_enabled: bool | None = None
    cpu_regression_enabled: bool | None = None
    cpu_iterations: int | None = Field(default=None, ge=10_000, le=10_000_000)
    pool_exhaustion_enabled: bool | None = None
    held_connections_target: int | None = Field(default=None, ge=1, le=10)
    ttl_seconds: int = Field(default=120, ge=10, le=300)
    reset_all: bool = False


class PaginatedCustomers(BaseModel):
    """Paginated customer list."""

    items: list[CustomerOut]
    total: int
    limit: int
    offset: int


class PaginatedProducts(BaseModel):
    """Paginated product list."""

    items: list[ProductOut]
    total: int
    limit: int
    offset: int


class PaginatedOrders(BaseModel):
    """Paginated order list."""

    items: list[OrderOut]
    total: int
    limit: int
    offset: int


OrderStatusFilter = Literal["pending", "confirmed", "shipped", "delivered", "cancelled"]
