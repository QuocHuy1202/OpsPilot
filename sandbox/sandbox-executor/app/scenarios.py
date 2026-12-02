"""Typed scenario registry and lifecycle state machine for Sandbox Executor."""

from dataclasses import dataclass
from typing import Literal

ScenarioLifecycleState = Literal[
    "INACTIVE",
    "ACTIVATING",
    "ACTIVE",
    "RESETTING",
    "FAILED",
]


@dataclass(frozen=True)
class ScenarioDefinition:
    """Typed fault-injection scenario metadata (investigation-safe fields only)."""

    scenario_id: str
    name: str
    description: str
    affected_service: str
    fault_category: str
    activation_mechanism: str
    expected_symptoms: list[str]
    reset_mechanism: str
    max_duration_seconds: int
    default_load_target: str


SCENARIO_REGISTRY: dict[str, ScenarioDefinition] = {
    "INC-001": ScenarioDefinition(
        scenario_id="INC-001",
        name="Customer Orders Query Latency Spike",
        description="Drops non-critical composite index ix_orders_customer_id_created_at on sandbox orders table.",
        affected_service="orders-api-sandbox",
        fault_category="database_index",
        activation_mechanism="allowlisted_drop_sandbox_index",
        expected_symptoms=[
            "Increased DB query duration on /api/orders/customer/{customer_id}",
            "Increased API p95 latency for customer order lookups",
            "Sequential scan in PostgreSQL EXPLAIN plan",
        ],
        reset_mechanism="allowlisted_create_sandbox_index",
        max_duration_seconds=180,
        default_load_target="customer_orders",
    ),
    "INC-002": ScenarioDefinition(
        scenario_id="INC-002",
        name="Order Creation HTTP 500 Regression",
        description="Activates deterministic KeyError regression in POST /api/orders pricing path.",
        affected_service="orders-api-sandbox",
        fault_category="application_regression",
        activation_mechanism="orders_api_fault_toggle:code_regression",
        expected_symptoms=[
            "Elevated HTTP 500 rate on POST /api/orders",
            "KeyError exceptions in structured application logs",
        ],
        reset_mechanism="orders_api_fault_toggle:reset",
        max_duration_seconds=180,
        default_load_target="create_order",
    ),
    "INC-003": ScenarioDefinition(
        scenario_id="INC-003",
        name="Sandbox DB Connection Pool Exhaustion",
        description="Holds bounded sandbox-postgres connections to trigger pool contention and timeouts.",
        affected_service="orders-api-sandbox",
        fault_category="connection_pool_exhaustion",
        activation_mechanism="orders_api_fault_toggle:pool_exhaustion",
        expected_symptoms=[
            "orders_db_pool_checked_out near pool capacity",
            "DB connection acquisition timeouts (HTTP 503)",
            "Increased API latency under concurrency",
        ],
        reset_mechanism="orders_api_fault_toggle:release_connections",
        max_duration_seconds=120,
        default_load_target="list_orders",
    ),
    "INC-004": ScenarioDefinition(
        scenario_id="INC-004",
        name="Inventory Dependency Failure",
        description="Configures inventory-service-sandbox to return 503 / timeout on stock checks.",
        affected_service="inventory-service-sandbox",
        fault_category="dependency_failure",
        activation_mechanism="inventory_fault_toggle:error_503",
        expected_symptoms=[
            "inventory-service-sandbox /health returns 503",
            "orders-api-sandbox /ready reports degraded",
            "POST /api/orders fails with HTTP 502/504 and dependency failure metrics",
        ],
        reset_mechanism="inventory_fault_toggle:healthy",
        max_duration_seconds=180,
        default_load_target="create_order",
    ),
    "INC-005": ScenarioDefinition(
        scenario_id="INC-005",
        name="Statistics Endpoint CPU-Bound Degradation",
        description="Enables bounded CPU-intensive checksum loop in GET /api/orders/statistics.",
        affected_service="orders-api-sandbox",
        fault_category="cpu_bound_computation",
        activation_mechanism="orders_api_fault_toggle:cpu_regression",
        expected_symptoms=[
            "Elevated orders_process_cpu_percent",
            "Increased response latency on GET /api/orders/statistics",
            "DB query duration remains healthy",
        ],
        reset_mechanism="orders_api_fault_toggle:reset",
        max_duration_seconds=120,
        default_load_target="order_statistics",
    ),
}
