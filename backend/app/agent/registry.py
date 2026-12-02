"""Centralized AgentRegistry for all 7 Phase 4 Supervisor-Worker agents."""

from functools import lru_cache

from app.agent.contracts import AgentDefinition, AgentId


class DuplicateAgentError(ValueError):
    """Raised when registering an agent ID twice."""


class UnknownAgentError(KeyError):
    """Raised when resolving an unregistered agent ID."""


class AgentRegistry:
    """Static registry of trusted Phase 4 agents and their tool allowlists."""

    def __init__(self) -> None:
        self._agents: dict[AgentId, AgentDefinition] = {}

    def register(self, agent: AgentDefinition) -> None:
        """Register an agent definition, rejecting duplicates."""
        if agent.agent_id in self._agents:
            raise DuplicateAgentError(f"Agent '{agent.agent_id}' is already registered")
        self._agents[agent.agent_id] = agent

    def resolve(self, agent_id: AgentId | str) -> AgentDefinition:
        """Resolve a registered agent by ID."""
        if agent_id not in self._agents:
            raise UnknownAgentError(f"Unknown agent ID: {agent_id}")
        return self._agents[agent_id]

    def list_agents(self, *, include_disabled: bool = False) -> list[AgentDefinition]:
        """Return all registered agents."""
        return [a for a in self._agents.values() if include_disabled or a.enabled]

    def list_specialists(self) -> list[AgentDefinition]:
        """Return enabled specialist worker agents."""
        return [a for a in self._agents.values() if a.enabled and a.model_role == "specialist"]


def build_agent_registry() -> AgentRegistry:
    """Create and populate the authoritative 7-agent registry."""
    registry = AgentRegistry()

    agents = [
        AgentDefinition(
            agent_id="supervisor",
            name="Supervisor Agent",
            version="1.0.0",
            prompt_version="supervisor-v1",
            description="Central investigation coordinator that plans, delegates to specialists, replans, and triggers Critic review.",
            responsibilities=[
                "Create and update investigation plans",
                "Select relevant specialists based on symptoms and evidence",
                "Detect duplicate tasks and contradictions",
                "Decide when to invoke Critic review or finalize",
            ],
            allowed_tools=(),
            required_permissions=("investigator", "approver", "admin"),
            model_role="supervisor",
            max_tool_calls=0,
            max_llm_calls=8,
            max_duration_seconds=60,
        ),
        AgentDefinition(
            agent_id="metrics_agent",
            name="Metrics Agent",
            version="1.0.0",
            prompt_version="metrics-v1",
            description="Specialist for Prometheus service, API latency/error, and process CPU/memory metrics.",
            responsibilities=[
                "Analyze request throughput, error rates, and p50/p95/p99 latencies",
                "Inspect process CPU/memory utilization",
                "Identify affected endpoints and temporal correlations",
            ],
            allowed_tools=(
                "get_service_metrics",
                "get_api_metrics",
                "get_system_metrics",
                "query_prometheus",
            ),
            required_permissions=("investigator", "approver", "admin"),
            model_role="specialist",
            max_tool_calls=4,
            max_llm_calls=4,
            max_duration_seconds=45,
        ),
        AgentDefinition(
            agent_id="log_agent",
            name="Log Agent",
            version="1.0.0",
            prompt_version="logs-v1",
            description="Specialist for structured service logs, error summaries, and distributed traces.",
            responsibilities=[
                "Inspect service logs and deterministic error aggregations",
                "Correlate request IDs and distributed traces",
                "Identify exception patterns and affected code paths",
            ],
            allowed_tools=(
                "get_service_logs",
                "search_logs",
                "get_error_summary",
                "get_request_trace",
            ),
            required_permissions=("investigator", "approver", "admin"),
            model_role="specialist",
            max_tool_calls=4,
            max_llm_calls=4,
            max_duration_seconds=45,
        ),
        AgentDefinition(
            agent_id="database_agent",
            name="Database Agent",
            version="1.0.0",
            prompt_version="database-v1",
            description="Specialist for read-only PostgreSQL statistics, slow queries, pool saturation, indexes, and EXPLAIN plans.",
            responsibilities=[
                "Analyze DB statistics and slow query telemetry",
                "Distinguish app connection pool from server connections",
                "Inspect table indexes and approved EXPLAIN execution plans",
            ],
            allowed_tools=(
                "get_database_stats",
                "get_slow_queries",
                "get_connection_pool_stats",
                "get_table_indexes",
                "explain_query",
            ),
            required_permissions=("investigator", "approver", "admin"),
            model_role="specialist",
            max_tool_calls=5,
            max_llm_calls=4,
            max_duration_seconds=45,
        ),
        AgentDefinition(
            agent_id="code_agent",
            name="Code Agent",
            version="1.0.0",
            prompt_version="code-v1",
            description="Specialist for read-only Git commits, diffs, deployment manifests, and bounded source files.",
            responsibilities=[
                "Inspect recent deployments and commit history",
                "Analyze Git diffs and bounded source code",
                "Correlate code changes with incident symptoms without assuming causation",
            ],
            allowed_tools=(
                "get_recent_commits",
                "get_git_diff",
                "get_recent_deployments",
                "get_source_file",
            ),
            required_permissions=("investigator", "approver", "admin"),
            model_role="specialist",
            max_tool_calls=4,
            max_llm_calls=4,
            max_duration_seconds=45,
        ),
        AgentDefinition(
            agent_id="service_agent",
            name="Service Agent",
            version="1.0.0",
            prompt_version="service-v1",
            description="Specialist for live service health, readiness, dependency status, and safe endpoint probes.",
            responsibilities=[
                "Check service /health and /ready endpoints",
                "Inspect configured dependencies and distinguish dependency vs app failures",
                "Run bounded GET endpoint probes",
            ],
            allowed_tools=(
                "check_service_health",
                "get_service_dependencies",
                "probe_endpoint",
            ),
            required_permissions=("investigator", "approver", "admin"),
            model_role="specialist",
            max_tool_calls=3,
            max_llm_calls=3,
            max_duration_seconds=30,
        ),
        AgentDefinition(
            agent_id="critic_agent",
            name="Critic Agent",
            version="1.0.0",
            prompt_version="critic-v1",
            description="Reviews collected findings, evidence references, and RCA results for validity and completeness.",
            responsibilities=[
                "Verify every factual claim references existing evidence IDs",
                "Identify contradictions, missing evidence, and premature conclusions",
                "Validate RCA hypotheses, causal explanations, and confidence levels",
            ],
            allowed_tools=(),
            required_permissions=("investigator", "approver", "admin"),
            model_role="critic",
            max_tool_calls=0,
            max_llm_calls=6,
            max_duration_seconds=45,
        ),
        AgentDefinition(
            agent_id="root_cause_agent",
            name="Root Cause Agent",
            version="1.0.0",
            prompt_version="root_cause-v1",
            description="Evidence-grounded synthesis agent generating competing hypotheses, causal graphs, and RCA reports.",
            responsibilities=[
                "Generate competing hypotheses from collected telemetry and findings",
                "Map supporting and opposing evidence with quality assessment",
                "Build temporal timelines and validated causal graphs",
                "Submit Supervisor-mediated follow-up requests when evidence is missing",
            ],
            allowed_tools=(),
            required_permissions=("investigator", "approver", "admin"),
            model_role="rca",
            max_tool_calls=0,
            max_llm_calls=6,
            max_duration_seconds=60,
        ),
        AgentDefinition(
            agent_id="remediation_agent",
            name="Remediation Agent",
            version="1.0.0",
            prompt_version="remediation-v1",
            description="Approval-gated planning agent generating risk-assessed remediation candidates, immutable plans, and rollback steps.",
            responsibilities=[
                "Evaluate RCA eligibility deterministically before proposing mutations",
                "Generate remediation candidates and non-execution alternatives",
                "Construct immutable, hash-bound execution and rollback plans",
                "Never execute mutations directly; defer to human approval and trusted executor",
            ],
            allowed_tools=(),
            required_permissions=("investigator", "approver", "admin"),
            model_role="remediation",
            max_tool_calls=0,
            max_llm_calls=4,
            max_duration_seconds=60,
        ),
        AgentDefinition(
            agent_id="verification_agent",
            name="Verification Agent",
            version="1.0.0",
            prompt_version="verification-v1",
            description="Post-remediation verification agent assessing sustained recovery, workload comparability, regressions, recurrence, and closure eligibility.",
            responsibilities=[
                "Build immutable verification plans from RCA and remediation receipts",
                "Evaluate deterministic recovery and regression criteria",
                "Compare healthy, degraded, and post-remediation baselines",
                "Recommend rollback or human-confirmed incident closure",
            ],
            allowed_tools=(),
            required_permissions=("investigator", "approver", "admin"),
            model_role="verification",
            max_tool_calls=0,
            max_llm_calls=4,
            max_duration_seconds=60,
        ),
    ]

    for agent in agents:
        registry.register(agent)
    return registry


@lru_cache(maxsize=1)
def get_agent_registry() -> AgentRegistry:
    """Return singleton AgentRegistry."""
    return build_agent_registry()
