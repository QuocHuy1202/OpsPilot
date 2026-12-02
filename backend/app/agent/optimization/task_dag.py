"""Validated Task Dependency DAG with cycle detection and critical path."""

from collections import deque

from app.agent.optimization.contracts import TaskDAGNode, TaskDAGSummary


class InvalidTaskDAGError(ValueError):
    """Raised when a task dependency graph contains cycles, missing deps, or duplicate IDs."""


def build_validated_task_dag(nodes: list[TaskDAGNode]) -> TaskDAGSummary:
    """Validate DAG invariants (unique IDs, valid deps, acyclic) and compute topological order + critical path."""
    by_id: dict[str, TaskDAGNode] = {}
    for n in nodes:
        if n.task_id in by_id:
            raise InvalidTaskDAGError(f"Duplicate task_id in DAG: '{n.task_id}'")
        by_id[n.task_id] = n

    in_degree: dict[str, int] = {tid: 0 for tid in by_id}
    children: dict[str, list[str]] = {tid: [] for tid in by_id}

    for tid, node in by_id.items():
        for dep in node.depends_on:
            if dep not in by_id:
                raise InvalidTaskDAGError(f"Task '{tid}' depends on missing task '{dep}'")
            in_degree[tid] += 1
            children[dep].append(tid)

    queue: deque[str] = deque(sorted(tid for tid, deg in in_degree.items() if deg == 0))
    topo: list[str] = []
    depth: dict[str, int] = {tid: 1 for tid in by_id}
    parent_best: dict[str, str | None] = {tid: None for tid in by_id}

    while queue:
        cur = queue.popleft()
        topo.append(cur)
        for nxt in sorted(children[cur]):
            if depth[cur] + 1 > depth[nxt]:
                depth[nxt] = depth[cur] + 1
                parent_best[nxt] = cur
            in_degree[nxt] -= 1
            if in_degree[nxt] == 0:
                queue.append(nxt)

    if len(topo) != len(by_id):
        raise InvalidTaskDAGError("Cycle detected in task dependency DAG")

    critical_path: list[str] = []
    if topo:
        end_node = max(topo, key=lambda t: depth[t])
        cur_p: str | None = end_node
        while cur_p is not None:
            critical_path.append(cur_p)
            cur_p = parent_best[cur_p]
        critical_path.reverse()

    return TaskDAGSummary(
        nodes=nodes,
        topological_order=topo,
        critical_path=critical_path,
        is_valid=True,
    )
