"""Centralized, allowlisted RemediationActionRegistry (strictly separate from MCP read tools)."""

from functools import lru_cache

from app.agent.remediation.contracts import (
    ActionPostcondition,
    ActionPrecondition,
    RemediationActionDefinition,
)


class UnknownRemediationActionError(KeyError):
    """Raised when resolving an unregistered remediation action."""


class RemediationActionRegistry:
    """Authoritative registry of allowed Phase 6 sandbox remediation actions."""

    def __init__(self) -> None:
        self._actions: dict[str, RemediationActionDefinition] = {}

    def register(self, action: RemediationActionDefinition) -> None:
        """Register an allowlisted remediation action."""
        self._actions[action.action_id] = action

    def resolve(self, action_id: str) -> RemediationActionDefinition:
        """Resolve a registered action by ID."""
        if action_id not in self._actions:
            raise UnknownRemediationActionError(f"Unknown remediation action: {action_id}")
        return self._actions[action_id]

    def list_actions(self, *, include_blocked: bool = True) -> list[RemediationActionDefinition]:
        """List registered remediation actions."""
        return [a for a in self._actions.values() if include_blocked or a.enabled]


def build_remediation_action_registry() -> RemediationActionRegistry:
    """Populate the Phase 6 RemediationActionRegistry."""
    reg = RemediationActionRegistry()
    actions = [
        RemediationActionDefinition(
            action_id="restore_approved_index",
            version="1.0.0",
            description="Create approved composite index ix_orders_customer_id_created_at on sandbox orders table with bounded lock/statement timeouts.",
            supported_resource_types=("postgres:orders", "sandbox-postgres"),
            min_risk_level="LOW",
            side_effect_class="schema_index",
            preconditions=[
                ActionPrecondition(
                    description="Target table orders exists in sandbox-postgres",
                    resource="postgres:orders",
                    expected_state="table_present",
                )
            ],
            postconditions=[
                ActionPostcondition(
                    description="Composite index ix_orders_customer_id_created_at is valid",
                    resource="postgres:orders",
                    expected_state="index_valid",
                )
            ],
            timeout_seconds=15,
            idempotent=True,
            reversible=True,
            rollback_action_id="drop_restored_index",
            rollback_limitation="Rollback only drops index if it did not exist prior to remediation.",
        ),
        RemediationActionDefinition(
            action_id="recover_sandbox_connection_pool",
            version="1.0.0",
            description="Release held database connections in orders-api-sandbox application pool.",
            supported_resource_types=("sqlalchemy-pool", "orders-api-sandbox"),
            min_risk_level="MEDIUM",
            side_effect_class="pool_release",
            preconditions=[
                ActionPrecondition(
                    description="orders-api-sandbox is reachable",
                    resource="orders-api-sandbox",
                    expected_state="reachable",
                )
            ],
            postconditions=[
                ActionPostcondition(
                    description="orders-api-sandbox reports healthy pool availability",
                    resource="orders-api-sandbox",
                    expected_state="healthy",
                )
            ],
            timeout_seconds=15,
            idempotent=True,
            reversible=False,
            rollback_action_id=None,
            rollback_limitation="Connection release is not automatically reversible; compensating action is load verification.",
        ),
        RemediationActionDefinition(
            action_id="restore_sandbox_dependency",
            version="1.0.0",
            description="Restore inventory-service-sandbox dependency to healthy operational mode.",
            supported_resource_types=("inventory-service-sandbox",),
            min_risk_level="MEDIUM",
            side_effect_class="service_config",
            preconditions=[
                ActionPrecondition(
                    description="inventory-service-sandbox control endpoint reachable",
                    resource="inventory-service-sandbox",
                    expected_state="reachable",
                )
            ],
            postconditions=[
                ActionPostcondition(
                    description="inventory-service-sandbox /health returns HTTP 200",
                    resource="inventory-service-sandbox",
                    expected_state="healthy",
                )
            ],
            timeout_seconds=15,
            idempotent=True,
            reversible=True,
            rollback_action_id="restore_dependency_previous_mode",
        ),
        RemediationActionDefinition(
            action_id="restore_approved_application_implementation",
            version="1.0.0",
            description="Switch orders-api-sandbox to prevalidated optimized_v1 application implementation.",
            supported_resource_types=(
                "orders-api-sandbox",
                "POST /api/orders",
                "GET /api/orders/statistics",
            ),
            min_risk_level="MEDIUM",
            side_effect_class="app_mode",
            preconditions=[
                ActionPrecondition(
                    description="orders-api-sandbox is running",
                    resource="orders-api-sandbox",
                    expected_state="reachable",
                )
            ],
            postconditions=[
                ActionPostcondition(
                    description="orders-api-sandbox /ready returns HTTP 200",
                    resource="orders-api-sandbox",
                    expected_state="ready",
                )
            ],
            timeout_seconds=15,
            idempotent=True,
            reversible=True,
            rollback_action_id="restore_application_previous_mode",
            rollback_limitation="Re-introducing faulty code requires explicit operator approval.",
        ),
        RemediationActionDefinition(
            action_id="rollback_sandbox_application_version",
            version="1.0.0",
            description="Container image version rollback for sandbox application.",
            supported_resource_types=("orders-api-sandbox",),
            min_risk_level="HIGH",
            side_effect_class="app_mode",
            reversible=True,
            enabled=False,
            availability_reason="BLOCKED: Container image switching unavailable without orchestrator or Docker socket.",
        ),
        RemediationActionDefinition(
            action_id="restart_sandbox_service_process",
            version="1.0.0",
            description="Controlled sandbox service process restart.",
            supported_resource_types=("orders-api-sandbox", "inventory-service-sandbox"),
            min_risk_level="HIGH",
            side_effect_class="service_config",
            reversible=False,
            enabled=False,
            availability_reason="BLOCKED: Host Docker socket and privileged process control are forbidden in MVP.",
        ),
    ]
    for a in actions:
        reg.register(a)
    return reg


@lru_cache(maxsize=1)
def get_remediation_action_registry() -> RemediationActionRegistry:
    """Return singleton RemediationActionRegistry."""
    return build_remediation_action_registry()
