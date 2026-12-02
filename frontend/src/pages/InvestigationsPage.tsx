import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { EmptyState, ErrorState, LoadingState } from "../components/StateViews";
import { apiClient, ApiClientError } from "../lib/api-client";
import { useAuth } from "../lib/auth-context";

const TERMINAL_STATES = new Set([
  "COMPLETED",
  "INCONCLUSIVE",
  "FAILED",
  "CANCELLED",
  "BUDGET_EXCEEDED",
]);

export function InvestigationsPage() {
  const { activeWorkspaceId } = useAuth();
  const queryClient = useQueryClient();
  const [selectedId, setSelectedId] = useState<string>("");
  const [actionError, setActionError] = useState<string | null>(null);

  const listQuery = useQuery({
    queryKey: ["investigations", activeWorkspaceId],
    queryFn: () => apiClient.listInvestigations(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
    refetchInterval: 3000,
  });

  const activeInv =
    (listQuery.data ?? []).find((i) => i.id === selectedId) ?? listQuery.data?.[0] ?? null;
  const isRunning = activeInv ? !TERMINAL_STATES.has(activeInv.status) : false;

  const agentsQuery = useQuery({
    queryKey: ["investigation-agents", activeWorkspaceId, activeInv?.id],
    queryFn: () => apiClient.getInvestigationAgents(activeWorkspaceId!, activeInv!.id),
    enabled: Boolean(activeWorkspaceId && activeInv?.id),
    refetchInterval: isRunning ? 2000 : false,
  });

  const tasksQuery = useQuery({
    queryKey: ["investigation-tasks", activeWorkspaceId, activeInv?.id],
    queryFn: () => apiClient.getInvestigationTasks(activeWorkspaceId!, activeInv!.id),
    enabled: Boolean(activeWorkspaceId && activeInv?.id),
    refetchInterval: isRunning ? 2000 : false,
  });

  const evidenceQuery = useQuery({
    queryKey: ["investigation-evidence", activeWorkspaceId, activeInv?.id],
    queryFn: () => apiClient.getInvestigationEvidence(activeWorkspaceId!, activeInv!.id),
    enabled: Boolean(activeWorkspaceId && activeInv?.id),
    refetchInterval: isRunning ? 2000 : false,
  });

  const timelineQuery = useQuery({
    queryKey: ["investigation-timeline", activeWorkspaceId, activeInv?.id],
    queryFn: () => apiClient.getInvestigationTimeline(activeWorkspaceId!, activeInv!.id),
    enabled: Boolean(activeWorkspaceId && activeInv?.id),
    refetchInterval: isRunning ? 1500 : false,
  });

  const cancelMutation = useMutation({
    mutationFn: (id: string) => apiClient.cancelInvestigation(activeWorkspaceId!, id),
    onSuccess: () => {
      setActionError(null);
      void queryClient.invalidateQueries({ queryKey: ["investigations", activeWorkspaceId] });
    },
    onError: (err) => {
      setActionError(err instanceof ApiClientError ? `${err.code}: ${err.message}` : err.message);
    },
  });

  const resumeMutation = useMutation({
    mutationFn: (id: string) => apiClient.resumeInvestigation(activeWorkspaceId!, id),
    onSuccess: () => {
      setActionError(null);
      void queryClient.invalidateQueries({ queryKey: ["investigations", activeWorkspaceId] });
    },
    onError: (err) => {
      setActionError(err instanceof ApiClientError ? `${err.code}: ${err.message}` : err.message);
    },
  });

  if (!activeWorkspaceId) {
    return (
      <EmptyState
        title="No workspace selected"
        description="Select a workspace to view Multi-Agent investigations."
      />
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-white">Multi-Agent Investigations</h1>
        <p className="mt-1 text-sm text-slate-400">
          Supervisor–Worker LangGraph orchestration, evidence provenance, Critic review, and
          budgets.
        </p>
      </div>

      {actionError && <ErrorState message={actionError} />}

      {listQuery.isLoading ? (
        <LoadingState label="Loading investigations..." />
      ) : listQuery.isError ? (
        <ErrorState message={listQuery.error.message} />
      ) : (listQuery.data?.length ?? 0) === 0 ? (
        <EmptyState
          title="No investigations yet"
          description="Go to Incidents and click Investigate on any incident to start a Multi-Agent run."
        />
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-4">
          <div className="space-y-2">
            {listQuery.data!.map((inv) => (
              <button
                key={inv.id}
                type="button"
                onClick={() => setSelectedId(inv.id)}
                className={`w-full text-left rounded-xl border p-3.5 ${
                  activeInv?.id === inv.id
                    ? "border-emerald-500/50 bg-emerald-950/20"
                    : "border-slate-800 bg-slate-900 hover:bg-slate-800/70"
                }`}
              >
                <div className="flex items-center justify-between text-xs">
                  <span className="font-mono text-emerald-300">{inv.status}</span>
                  <span className="text-slate-500">{inv.execution_mode}</span>
                </div>
                <p className="mt-1 line-clamp-2 text-xs text-slate-200">{inv.objective}</p>
              </button>
            ))}
          </div>

          {activeInv && (
            <div className="lg:col-span-3 space-y-5">
              <div className="rounded-xl border border-slate-800 bg-slate-900 p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-xs font-medium text-emerald-300">
                        {activeInv.status}
                      </span>
                      <span className="text-xs text-slate-400">
                        Plan v{activeInv.plan_version} | Mode: {activeInv.execution_mode}
                      </span>
                    </div>
                    <h2 className="mt-2 text-sm font-semibold text-white">{activeInv.objective}</h2>
                  </div>

                  <div className="flex gap-2">
                    {!TERMINAL_STATES.has(activeInv.status) && (
                      <button
                        type="button"
                        disabled={cancelMutation.isPending}
                        onClick={() => cancelMutation.mutate(activeInv.id)}
                        className="rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-rose-500"
                      >
                        Cancel
                      </button>
                    )}
                    {(activeInv.status === "INTERRUPTED" || activeInv.status === "FAILED") && (
                      <button
                        type="button"
                        disabled={resumeMutation.isPending}
                        onClick={() => resumeMutation.mutate(activeInv.id)}
                        className="rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-amber-500"
                      >
                        Resume
                      </button>
                    )}
                  </div>
                </div>

                {activeInv.error_message && <ErrorState message={activeInv.error_message} />}

                {activeInv.summary && (
                  <div className="rounded-lg border border-slate-800 bg-slate-950 p-3 text-xs text-slate-200">
                    <div className="font-medium text-slate-400 mb-1">Investigation Summary</div>
                    {activeInv.summary}
                  </div>
                )}

                {Object.keys(activeInv.budget_snapshot ?? {}).length > 0 && (
                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 text-xs border-t border-slate-800 pt-3">
                    <div>
                      <div className="text-slate-400">Tool Calls</div>
                      <div className="font-semibold text-white">
                        {String(activeInv.budget_snapshot.tool_calls_used ?? 0)} /{" "}
                        {String(activeInv.budget_snapshot.max_tool_calls ?? 25)}
                      </div>
                    </div>
                    <div>
                      <div className="text-slate-400">LLM Calls</div>
                      <div className="font-semibold text-white">
                        {String(activeInv.budget_snapshot.llm_calls_used ?? 0)} /{" "}
                        {String(activeInv.budget_snapshot.max_llm_calls ?? 20)}
                      </div>
                    </div>
                    <div>
                      <div className="text-slate-400">Tokens</div>
                      <div className="font-semibold text-white">
                        {String(activeInv.budget_snapshot.total_tokens ?? 0)}
                      </div>
                    </div>
                    <div>
                      <div className="text-slate-400">Est. Cost (USD)</div>
                      <div className="font-semibold text-white">
                        ${String(activeInv.budget_snapshot.estimated_cost_usd ?? 0)}
                      </div>
                    </div>
                  </div>
                )}
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-900 p-5 space-y-3">
                <h3 className="text-sm font-medium text-white">Agent Activity</h3>
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
                  {(agentsQuery.data ?? []).map((a) => (
                    <div
                      key={a.agent_id}
                      className="rounded-lg border border-slate-800 bg-slate-950 p-3 text-xs"
                    >
                      <div className="font-medium text-white">{a.name}</div>
                      <div className="mt-1 flex items-center justify-between text-[11px]">
                        <span
                          className={
                            a.status === "COMPLETED"
                              ? "text-emerald-400"
                              : a.status === "NOT_SELECTED"
                                ? "text-slate-500"
                                : "text-amber-300"
                          }
                        >
                          {a.status}
                        </span>
                        <span className="text-slate-400">{a.tool_calls_used} tools</span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {Object.keys(activeInv.critic_findings ?? {}).length > 0 && (
                <div className="rounded-xl border border-slate-800 bg-slate-900 p-5 space-y-2 text-xs">
                  <h3 className="text-sm font-medium text-white">Critic Review</h3>
                  <div className="text-emerald-300 font-semibold">
                    Verdict: {String(activeInv.critic_findings.verdict ?? "UNKNOWN")}
                  </div>
                  <p className="text-slate-300">
                    {String(activeInv.critic_findings.rationale ?? "")}
                  </p>
                </div>
              )}

              <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
                <div className="rounded-xl border border-slate-800 bg-slate-900 p-5 space-y-2">
                  <h3 className="text-sm font-medium text-white">
                    Collected Evidence ({(evidenceQuery.data ?? []).length})
                  </h3>
                  <div className="max-h-60 overflow-y-auto space-y-2">
                    {(evidenceQuery.data ?? []).map((ev) => (
                      <div
                        key={ev.evidence_id}
                        className="rounded-lg border border-slate-800 bg-slate-950 p-2.5 text-[11px]"
                      >
                        <div className="font-mono text-emerald-300">
                          {ev.evidence_id} ({ev.source_type})
                        </div>
                        <div className="text-slate-400">{ev.source_ref}</div>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="rounded-xl border border-slate-800 bg-slate-900 p-5 space-y-2">
                  <h3 className="text-sm font-medium text-white">
                    Timeline ({(timelineQuery.data ?? []).length})
                  </h3>
                  <div className="max-h-60 overflow-y-auto space-y-1.5 text-[11px]">
                    {(timelineQuery.data ?? []).map((ev) => (
                      <div
                        key={ev.id}
                        className="flex items-center justify-between rounded bg-slate-950 px-2.5 py-1.5"
                      >
                        <span className="font-mono text-slate-200">
                          #{ev.sequence} {ev.event_type}
                        </span>
                        <span className="text-slate-500">
                          {new Date(ev.created_at).toLocaleTimeString()}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>

              {(tasksQuery.data ?? []).length > 0 && (
                <div className="rounded-xl border border-slate-800 bg-slate-900 p-5 space-y-2">
                  <h3 className="text-sm font-medium text-white">Specialist Tasks</h3>
                  <div className="space-y-2 text-xs">
                    {tasksQuery.data!.map((t) => (
                      <div
                        key={t.id}
                        className="rounded-lg border border-slate-800 bg-slate-950 p-3 flex items-center justify-between"
                      >
                        <div>
                          <span className="font-mono text-emerald-300">{t.assigned_agent_id}</span>
                          <span className="ml-2 text-slate-400">
                            tools={t.tool_calls_used} | evidence={t.evidence_refs.length}
                          </span>
                        </div>
                        <span className="text-slate-200">{t.status}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
