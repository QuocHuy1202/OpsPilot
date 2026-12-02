# ADR-0005: Read-Only Git Fixture Provider for MVP

- **Status:** Accepted
- **Date:** 2026-12-02

## Context
Tools `get_recent_deployments` and `get_git_diff` are required to correlate latency regressions and config errors with recent code/deployment changes, without introducing external GitHub/GitLab API token dependencies or fragile external calls in MVP.

## Decision
- Define a `GitProvider` interface in `backend/app/integrations/git_meta.py` to support future external integrations (GitHub/GitLab).
- For MVP, implement a `LocalGitFixtureProvider` backed by a **local read-only Git fixture repository** mounted read-only into the worker/API container, containing realistic commit history aligned with incident scenarios (`S01`–`S07`).
- `get_git_diff` must execute real read-only Git diff operations against the fixture repository.
- `get_recent_deployments` must read explicit deployment event fixtures or deployment manifests—never inferring deployments from commit timestamps.
- Label all fixture data clearly as demo/testing/evaluation data, never production data.

## Consequences
- **Positive:** Deterministic, offline-capable, zero external API secrets needed for MVP while keeping real Git diff behavior.
- **Negative:** External repository hosting integration is deferred to post-MVP.
