import { Background, Controls, MiniMap, ReactFlow, type Edge, type Node } from "@xyflow/react";
import { useMemo, useState } from "react";
import type { AgentGraphSnapshot, GraphNode } from "../lib/api-client";

const STATUS_BORDER: Record<string, string> = {
  COMPLETED: "#10b981",
  VERIFIED_RECOVERED: "#10b981",
  ELIGIBLE: "#10b981",
  RUNNING: "#38bdf8",
  PENDING: "#f59e0b",
  WAITING_APPROVAL: "#f59e0b",
  BLOCKED: "#f43f5e",
  FAILED: "#f43f5e",
  IDLE: "#64748b",
};

function computeNodePositions(nodes: GraphNode[]): Map<string, { x: number; y: number }> {
  const positions = new Map<string, { x: number; y: number }>();
  const supervisors = nodes.filter((n) => n.role === "supervisor");
  const specialists = nodes.filter((n) => n.role === "specialist");
  const downstream = nodes.filter((n) => n.role !== "supervisor" && n.role !== "specialist");

  supervisors.forEach((n, idx) => {
    positions.set(n.id, { x: 320 + idx * 240, y: 20 });
  });

  const specSpacing = 220;
  const startX = Math.max(20, 320 - ((specialists.length - 1) * specSpacing) / 2);
  specialists.forEach((n, idx) => {
    positions.set(n.id, { x: startX + idx * specSpacing, y: 170 });
  });

  downstream.forEach((n, idx) => {
    positions.set(n.id, { x: 140 + idx * 240, y: 330 });
  });

  return positions;
}

export function AgentGraphCanvas({ snapshot }: { snapshot: AgentGraphSnapshot }) {
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);

  const { flowNodes, flowEdges } = useMemo(() => {
    const posMap = computeNodePositions(snapshot.nodes);
    const fNodes: Node[] = snapshot.nodes.map((n) => {
      const pos = posMap.get(n.id) ?? { x: 100, y: 100 };
      const borderColor = STATUS_BORDER[n.status] ?? "#64748b";
      return {
        id: n.id,
        position: pos,
        data: {
          label: (
            <div className="text-left">
              <div className="text-[10px] uppercase tracking-wider text-slate-400">{n.role}</div>
              <div className="text-xs font-semibold text-slate-100">{n.label}</div>
              <div className="mt-1 flex items-center justify-between gap-2 text-[10px]">
                <span className="rounded bg-slate-800 px-1.5 py-0.5 text-emerald-300">
                  {n.status}
                </span>
                <span className="text-slate-400">{n.tool_calls_used} tools</span>
              </div>
            </div>
          ),
        },
        style: {
          background: "#0f172a",
          border: `2px solid ${borderColor}`,
          borderRadius: "10px",
          padding: "8px 10px",
          width: 190,
          color: "#f8fafc",
        },
      };
    });

    const fEdges: Edge[] = snapshot.edges.map((e) => ({
      id: e.id,
      source: e.source,
      target: e.target,
      label: e.label,
      animated: e.edge_type === "delegation",
      style: { stroke: e.edge_type === "static" ? "#64748b" : "#10b981" },
      labelStyle: { fill: "#cbd5e1", fontSize: 10 },
    }));

    return { flowNodes: fNodes, flowEdges: fEdges };
  }, [snapshot]);

  return (
    <div className="space-y-3">
      {snapshot.is_static_preview && (
        <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
          Static Architecture Preview — no runtime specialist tasks recorded for this investigation
          yet.
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 h-[430px] rounded-xl border border-slate-800 bg-slate-950 overflow-hidden">
          <ReactFlow
            nodes={flowNodes}
            edges={flowEdges}
            fitView
            onNodeClick={(_, node) => {
              const found = snapshot.nodes.find((item) => item.id === node.id) ?? null;
              setSelectedNode(found);
            }}
          >
            <Background color="#1e293b" gap={18} />
            <Controls />
            <MiniMap nodeColor="#10b981" maskColor="rgba(2, 6, 23, 0.7)" />
          </ReactFlow>
        </div>

        <div className="opspilot-card rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-3 text-xs">
          <div className="font-semibold text-slate-100">Node Inspector</div>
          {!selectedNode ? (
            <p className="text-slate-400">
              Click any node in the graph to inspect its state, tools, and token usage.
            </p>
          ) : (
            <div className="space-y-2">
              <div>
                <div className="text-slate-400">Agent</div>
                <div className="font-semibold text-slate-100">{selectedNode.label}</div>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <div className="text-slate-400">Status</div>
                  <div className="font-mono text-emerald-300">{selectedNode.status}</div>
                </div>
                <div>
                  <div className="text-slate-400">Mode</div>
                  <div className="font-mono text-slate-200">{selectedNode.execution_mode}</div>
                </div>
                <div>
                  <div className="text-slate-400">Tool Calls</div>
                  <div>{selectedNode.tool_calls_used}</div>
                </div>
                <div>
                  <div className="text-slate-400">Evidence Refs</div>
                  <div>{selectedNode.evidence_count}</div>
                </div>
                <div>
                  <div className="text-slate-400">Tokens</div>
                  <div>{selectedNode.tokens_used}</div>
                </div>
                <div>
                  <div className="text-slate-400">Est. Cost</div>
                  <div>${selectedNode.estimated_cost_usd.toFixed(4)}</div>
                </div>
              </div>
              {selectedNode.summary && (
                <div>
                  <div className="text-slate-400">Summary</div>
                  <p className="text-slate-200 mt-0.5">{selectedNode.summary}</p>
                </div>
              )}
              {selectedNode.allowed_tools.length > 0 && (
                <div>
                  <div className="text-slate-400">Allowed Tools</div>
                  <div className="flex flex-wrap gap-1 mt-1">
                    {selectedNode.allowed_tools.map((tool) => (
                      <span
                        key={tool}
                        className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-sky-300"
                      >
                        {tool}
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
