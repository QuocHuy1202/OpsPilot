# Multi-Agent Architecture (Phase 4)

Approved per [ADR-0006](adr/0006-hierarchical-multi-agent-langgraph.md), OpsPilot uses a **Hierarchical Supervisor–Worker** architecture orchestrated by LangGraph (`0.6.11`):

```mermaid
flowchart TD
    API["FastAPI (/incidents/{id}/investigations)"] -->|RPUSH| Redis[("Redis Queue")]
    Redis -->|BLPOP| Worker["Investigation Worker"]
    Worker --> Graph["LangGraph StateGraph + AsyncPostgresSaver"]
    Graph --> Sup["Supervisor Agent"]
    Sup -->|Send Fan-Out| M["Metrics Agent"]
    Sup -->|Send Fan-Out| L["Log Agent"]
    Sup -->|Send Fan-Out| D["Database Agent"]
    Sup -->|Send Fan-Out| C["Code Agent"]
    Sup -->|Send Fan-Out| S["Service Agent"]
    M & L & D & C & S -->|ToolExecutionGateway| Tools["20 Read-Only Tools"]
    M & L & D & C & S --> Merge["Merge + Validate Evidence"]
    Merge --> Sup
    Sup -->|REQUEST_CRITIC_REVIEW| Critic["Critic Agent"]
    Critic --> Sup
```

- **No unrestricted agent-to-agent chat** and **no recursive worker spawning**.
- **Durable execution:** `worker` processes jobs asynchronously with Redis + `AsyncPostgresSaver` checkpoints.
- **Future Phases:** Extension protocols `RootCauseAgentInterface` (Phase 5), `RemediationAgentInterface` (Phase 6), and `VerificationAgentInterface` (Phase 7) are defined in `backend/app/agent/contracts.py`.
