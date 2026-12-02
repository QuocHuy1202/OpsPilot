# ADR-0010: Workspace-Scoped Operational Memory & Hybrid Retrieval

## Status
Accepted (Phase 7)

## Context
OpsPilot needs to retain historical incident experiences, verified patterns, and advisory runbooks across investigations without introducing a separate mandatory vector database or leaking cross-workspace/untrusted content.

## Decision
1. Store Episodic, Semantic, and Procedural memories in PostgreSQL (`memory_records`, `memory_feedback`) with strict `workspace_id` isolation and SHA-256 `content_hash` deduplication.
2. Enforce deterministic **Memory Quality Gates**: failed/inconclusive outcomes are preserved as `EPISODIC` warnings (`FAILED_EXPERIENCE`) and never promoted as `VERIFIED` semantic knowledge; `PROCEDURAL` runbooks default to `REVIEW_REQUIRED` and are strictly advisory.
3. Use PostgreSQL / lexical retrieval as the mandatory baseline, with optional cosine-similarity RRF hybrid fusion when `MEMORY_EMBEDDINGS_ENABLED=true` and an embedding provider is configured. When disabled, explicitly report `semantic_status=BLOCKED`.
4. Inject bounded retrieved memories into `Supervisor` context (`load_context_node`) strictly as untrusted advisory context.
