import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { AgentGraphCanvas } from "../components/AgentGraphCanvas";
import { ErrorState, LoadingState } from "../components/StateViews";
import { apiClient } from "../lib/api-client";
import { useAuth } from "../lib/auth-context";

export function AgentStudioPage() {
  const { activeWorkspaceId } = useAuth();
  const [selectedInvId, setSelectedInvId] = useState<string>("");

  const agentsQuery = useQuery({
    queryKey: ["dashboard-agents", activeWorkspaceId],
    queryFn: () => apiClient.getDashboardAgents(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
  });

  const invListQuery = useQuery({
    queryKey: ["studio-investigations", activeWorkspaceId],
    queryFn: () => apiClient.listInvestigations(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
  });

  const activeInvId = selectedInvId || invListQuery.data?.[0]?.id || "";

  const graphQuery = useQuery({
    queryKey: ["investigation-graph", activeWorkspaceId, activeInvId],
    queryFn: () => apiClient.getInvestigationGraph(activeWorkspaceId!, activeInvId),
    enabled: Boolean(activeWorkspaceId && activeInvId),
  });

  if (!activeWorkspaceId) return <LoadingState label="Selecting workspace..." />;
  if (agentsQuery.isLoading) return <LoadingState label="Loading Multi-Agent Studio..." />;
  if (agentsQuery.isError || !agentsQuery.data) {
    return (
      <ErrorState
        message={
          agentsQuery.error instanceof Error
            ? agentsQuery.error.message
            : "Failed to load agent analytics."
        }
      />
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold">Agent Studio</h1>
          <p className="text-sm text-slate-400">
            Hierarchical LangGraph topology, registered specialist contracts, and runtime metrics.
          </p>
        </div>

        {invListQuery.data && invListQuery.data.length > 0 && (
          <select
            aria-label="Select investigation graph"
            value={activeInvId}
            onChange={(e) => setSelectedInvId(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-slate-100"
          >
            {invListQuery.data.map((inv) => (
              <option key={inv.id} value={inv.id}>
                {inv.id.slice(0, 8)} — {inv.status} ({inv.execution_mode})
              </option>
            ))}
          </select>
        )}
      </div>

      {graphQuery.data ? (
        <AgentGraphCanvas snapshot={graphQuery.data} />
      ) : (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 text-xs text-slate-400">
          Start an investigation from Incidents or Investigations to inspect its live Multi-Agent
          execution graph.
        </div>
      )}

      <div className="space-y-3">
        <h2 className="text-sm font-semibold">Registered Agents ({agentsQuery.data.length})</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {agentsQuery.data.map((agent) => (
            <div
              key={agent.agent_id}
              className="opspilot-card rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-2 text-xs"
            >
              <div className="flex items-center justify-between">
                <span className="font-semibold text-sm text-slate-100">{agent.name}</span>
                <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] uppercase text-emerald-300">
                  {agent.model_role}
                </span>
              </div>
              <p className="text-slate-400">{agent.description}</p>
              <div className="grid grid-cols-3 gap-2 pt-1 text-[11px]">
                <div>
                  <div className="text-slate-500">Runs</div>
                  <div className="font-medium">{agent.total_invocations}</div>
                </div>
                <div>
                  <div className="text-slate-500">Test / LiteLLM</div>
                  <div className="font-medium">
                    {agent.deterministic_test_invocations} / {agent.litellm_invocations}
                  </div>
                </div>
                <div>
                  <div className="text-slate-500">Tools / Tokens</div>
                  <div className="font-medium">
                    {agent.total_tool_calls} / {agent.total_tokens}
                  </div>
                </div>
              </div>
              {agent.allowed_tools.length > 0 && (
                <div className="flex flex-wrap gap-1 pt-1">
                  {agent.allowed_tools.map((t) => (
                    <span
                      key={t}
                      className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-sky-300"
                    >
                      {t}
                    </span>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
