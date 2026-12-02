"""Deterministic synthetic dataset seeder for Orders API sandbox."""

import argparse
import asyncio
import random
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_sandbox_session_factory
from app.models import Customer, Order, OrderItem, Product

ORDER_STATUSES = ("pending", "confirmed", "shipped", "delivered", "cancelled")
TIERS = ("standard", "plus", "enterprise")
CATEGORIES = ("compute", "storage", "networking", "observability", "security")


@dataclass(frozen=True)
class SeedProfile:
    """Dataset volume profile."""

    customers: int
    products: int
    orders: int
    items_per_order: int = 3


SEED_PROFILES: dict[str, SeedProfile] = {
    "small": SeedProfile(customers=500, products=100, orders=5_000, items_per_order=3),
    "default": SeedProfile(customers=10_000, products=1_000, orders=100_000, items_per_order=3),
    "perf": SeedProfile(customers=20_000, products=2_000, orders=200_000, items_per_order=3),
}


def _det_uuid(rng: random.Random) -> UUID:
    return UUID(int=rng.getrandbits(128), version=4)


async def seed_sandbox_dataset(
    session: AsyncSession,
    *,
    profile_name: str = "small",
    seed: int = 42,
    reset: bool = False,
) -> dict[str, int]:
    """Deterministically seed synthetic customers, products, orders, and order items."""
    if profile_name not in SEED_PROFILES:
        raise ValueError(f"Unknown seed profile: {profile_name}")

    profile = SEED_PROFILES[profile_name]

    if reset:
        await session.execute(text("DELETE FROM order_items"))
        await session.execute(text("DELETE FROM orders"))
        await session.execute(text("DELETE FROM products"))
        await session.execute(text("DELETE FROM customers"))
        await session.commit()
    else:
        existing = (await session.execute(select(func.count(Customer.id)))).scalar_one()
        if existing and existing > 0:
            orders_count = (await session.execute(select(func.count(Order.id)))).scalar_one()
            items_count = (await session.execute(select(func.count(OrderItem.id)))).scalar_one()
            products_count = (await session.execute(select(func.count(Product.id)))).scalar_one()
            return {
                "customers": int(existing),
                "products": int(products_count or 0),
                "orders": int(orders_count or 0),
                "order_items": int(items_count or 0),
            }

    rng = random.Random(seed)  # noqa: S311
    base_time = datetime(2026, 1, 1, tzinfo=UTC)

    customer_rows: list[tuple[Any, ...]] = []
    customer_ids: list[UUID] = []
    for idx in range(profile.customers):
        cid = _det_uuid(rng)
        customer_ids.append(cid)
        created = base_time + timedelta(minutes=idx % 60_000)
        customer_rows.append(
            (cid, f"CUST-{idx:06d}", f"Synthetic Customer {idx}", rng.choice(TIERS), created)
        )

    product_rows: list[tuple[Any, ...]] = []
    product_catalog: list[tuple[UUID, Decimal]] = []
    for idx in range(profile.products):
        pid = _det_uuid(rng)
        price = Decimal(f"{rng.randint(10, 500)}.{rng.randint(0, 99):02d}")
        product_catalog.append((pid, price))
        created = base_time + timedelta(minutes=idx % 10_000)
        product_rows.append(
            (
                pid,
                f"SKU-{idx:05d}",
                f"Synthetic Item {idx}",
                rng.choice(CATEGORIES),
                price,
                rng.randint(50, 5000),
                created,
            )
        )

    order_rows: list[tuple[Any, ...]] = []
    item_rows: list[tuple[Any, ...]] = []
    for idx in range(profile.orders):
        oid = _det_uuid(rng)
        cid = customer_ids[rng.randrange(len(customer_ids))]
        status = rng.choices(ORDER_STATUSES, weights=(10, 20, 25, 35, 10), k=1)[0]
        created = base_time + timedelta(seconds=idx * 30)

        total = Decimal("0.00")
        num_items = rng.randint(1, profile.items_per_order + 2)
        for _ in range(num_items):
            pid, unit_price = product_catalog[rng.randrange(len(product_catalog))]
            qty = rng.randint(1, 5)
            total += unit_price * qty
            item_rows.append((_det_uuid(rng), oid, pid, qty, unit_price))

        order_rows.append((oid, cid, status, total, created))

    bind = session.get_bind()
    dialect_name = bind.dialect.name if bind is not None else "sqlite"

    if dialect_name == "postgresql":
        raw_conn = await session.connection()
        asyncpg_conn = (await raw_conn.get_raw_connection()).driver_connection
        assert asyncpg_conn is not None
        await asyncpg_conn.copy_records_to_table(
            "customers",
            records=customer_rows,
            columns=["id", "code", "name", "tier", "created_at"],
        )
        await asyncpg_conn.copy_records_to_table(
            "products",
            records=product_rows,
            columns=["id", "sku", "name", "category", "price", "stock_qty", "created_at"],
        )
        await asyncpg_conn.copy_records_to_table(
            "orders",
            records=order_rows,
            columns=["id", "customer_id", "status", "total_amount", "created_at"],
        )
        await asyncpg_conn.copy_records_to_table(
            "order_items",
            records=item_rows,
            columns=["id", "order_id", "product_id", "quantity", "unit_price"],
        )
        await session.commit()
    else:
        session.add_all(
            [
                Customer(id=r[0], code=r[1], name=r[2], tier=r[3], created_at=r[4])
                for r in customer_rows
            ]
        )
        session.add_all(
            [
                Product(
                    id=r[0],
                    sku=r[1],
                    name=r[2],
                    category=r[3],
                    price=r[4],
                    stock_qty=r[5],
                    created_at=r[6],
                )
                for r in product_rows
            ]
        )
        session.add_all(
            [
                Order(id=r[0], customer_id=r[1], status=r[2], total_amount=r[3], created_at=r[4])
                for r in order_rows
            ]
        )
        session.add_all(
            [
                OrderItem(
                    id=r[0], order_id=r[1], product_id=r[2], quantity=r[3], unit_price=r[4]
                )
                for r in item_rows
            ]
        )
        await session.commit()

    return {
        "customers": len(customer_rows),
        "products": len(product_rows),
        "orders": len(order_rows),
        "order_items": len(item_rows),
    }


async def _cli_main() -> None:
    parser = argparse.ArgumentParser(description="Seed synthetic sandbox orders dataset")
    parser.add_argument("--profile", choices=list(SEED_PROFILES.keys()), default="default")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--reset", action="store_true")
    args = parser.parse_args()

    factory = get_sandbox_session_factory()
    async with factory() as session:
        counts = await seed_sandbox_dataset(
            session, profile_name=args.profile, seed=args.seed, reset=args.reset
        )
        print(f"Seeded profile={args.profile}: {counts}")


if __name__ == "__main__":
    asyncio.run(_cli_main())
