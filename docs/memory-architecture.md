# Long-term Memory Architecture (Phase 7)

- **Memory Types:**
  - `EPISODIC`: Historical incident outcomes (`VERIFIED_SUCCESS`, `FAILED_EXPERIENCE`, `BLOCKED_EXPERIENCE`, `INCONCLUSIVE_EXPERIENCE`).
  - `SEMANTIC`: Verified operational patterns (promoted only from `COMPLETED` RCA + `VERIFIED_RECOVERED`).
  - `PROCEDURAL`: Advisory runbooks (`REVIEW_REQUIRED` until human review; never bypasses Action Registry or Approval).
- **Retrieval:** Workspace-scoped lexical retrieval (mandatory baseline) + optional RRF hybrid fusion (`MEMORY_EMBEDDINGS_ENABLED=false` by default -> `semantic_status=BLOCKED`).
- **Security:** `sanitize_memory_text()` redacts credentials and neutralizes prompt injection / scenario IDs before persistence.
