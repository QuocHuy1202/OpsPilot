"""Structured causal graph construction and deterministic validation."""

from app.agent.rca.contracts import CausalEdge, CausalGraph, CausalNode


def validate_causal_graph(
    graph: CausalGraph,
    *,
    valid_evidence_ids: set[str],
) -> CausalGraph:
    """Validate node/edge references, forbid self-loops, and detect cycles."""
    errors: list[str] = []
    uncertainty: list[str] = list(graph.uncertainty_notes)
    node_ids = {n.node_id for n in graph.nodes}

    for node in graph.nodes:
        bad_refs = [r for r in node.evidence_refs if r not in valid_evidence_ids]
        if bad_refs:
            errors.append(f"Node '{node.node_id}' references unknown evidence: {bad_refs}")

    valid_edges: list[CausalEdge] = []
    adj: dict[str, list[str]] = {nid: [] for nid in node_ids}
    for edge in graph.edges:
        if edge.source_node_id == edge.target_node_id:
            errors.append(f"Self-reference edge forbidden on node '{edge.source_node_id}'")
            continue
        if edge.source_node_id not in node_ids or edge.target_node_id not in node_ids:
            errors.append(
                f"Edge '{edge.source_node_id}->{edge.target_node_id}' references unknown node"
            )
            continue
        bad_refs = [r for r in edge.evidence_refs if r not in valid_evidence_ids]
        if bad_refs:
            errors.append(
                f"Edge '{edge.source_node_id}->{edge.target_node_id}' has unknown evidence: {bad_refs}"
            )
        valid_edges.append(edge)
        adj[edge.source_node_id].append(edge.target_node_id)

    # Cycle detection via DFS
    visiting: set[str] = set()
    visited: set[str] = set()
    has_cycle = False

    def _dfs(u: str) -> None:
        nonlocal has_cycle
        visiting.add(u)
        for v in adj.get(u, []):
            if v in visiting:
                has_cycle = True
            elif v not in visited:
                _dfs(v)
        visiting.remove(u)
        visited.add(u)

    for nid in node_ids:
        if nid not in visited:
            _dfs(nid)

    if has_cycle:
        uncertainty.append(
            "Causal graph contains a feedback loop; cycle preserved explicitly with uncertainty."
        )

    return CausalGraph(
        nodes=graph.nodes,
        edges=valid_edges,
        has_feedback_loop=has_cycle,
        validation_errors=errors,
        uncertainty_notes=uncertainty,
    )


def build_causal_graph_from_hypothesis(
    *,
    hypothesis_title: str,
    proposed_cause: str,
    triggering_events: list[str],
    contributing_factors: list[str],
    observed_symptoms: list[str],
    evidence_refs: list[str],
    confidence_level: str,
    valid_evidence_ids: set[str],
) -> CausalGraph:
    """Build and validate a structured causal graph from the leading hypothesis and facts."""
    nodes: list[CausalNode] = [
        CausalNode(
            node_id="n_root",
            node_type="ROOT_CAUSE",
            title=hypothesis_title[:240],
            description=proposed_cause[:1000],
            evidence_refs=evidence_refs[:4],
            confidence_level=confidence_level,
        )
    ]
    edges: list[CausalEdge] = []

    for idx, trig in enumerate(triggering_events[:2], start=1):
        nid = f"n_trig_{idx}"
        nodes.append(
            CausalNode(
                node_id=nid,
                node_type="TRIGGER",
                title=trig[:240],
                description=trig[:1000],
                evidence_refs=evidence_refs[:2],
                confidence_level=confidence_level,
            )
        )
        edges.append(
            CausalEdge(
                source_node_id=nid,
                target_node_id="n_root",
                relationship_type="TRIGGERS",
                evidence_refs=evidence_refs[:2],
                explanation="Triggering event preceded or initiated the root cause.",
                confidence_level=confidence_level,
            )
        )

    for idx, factor in enumerate(contributing_factors[:2], start=1):
        nid = f"n_factor_{idx}"
        nodes.append(
            CausalNode(
                node_id=nid,
                node_type="CONTRIBUTING_FACTOR",
                title=factor[:240],
                description=factor[:1000],
                evidence_refs=evidence_refs[:2],
                confidence_level="LOW",
            )
        )
        edges.append(
            CausalEdge(
                source_node_id=nid,
                target_node_id="n_root",
                relationship_type="CONTRIBUTES_TO",
                evidence_refs=evidence_refs[:2],
                explanation="Contributing factor amplified impact without being the primary cause.",
                confidence_level="LOW",
            )
        )

    for idx, sym in enumerate(observed_symptoms[:3], start=1):
        nid = f"n_sym_{idx}"
        nodes.append(
            CausalNode(
                node_id=nid,
                node_type="SYMPTOM",
                title=sym[:240],
                description=sym[:1000],
                evidence_refs=evidence_refs[:2],
                confidence_level=confidence_level,
            )
        )
        edges.append(
            CausalEdge(
                source_node_id="n_root",
                target_node_id=nid,
                relationship_type="CAUSES",
                evidence_refs=evidence_refs[:2],
                explanation="Root cause explains observed operational symptom.",
                confidence_level=confidence_level,
            )
        )

    return validate_causal_graph(
        CausalGraph(nodes=nodes, edges=edges),
        valid_evidence_ids=valid_evidence_ids,
    )
