import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { AgentGraphCanvas } from "../components/AgentGraphCanvas";
import { EmptyState, ErrorState, LoadingState } from "../components/StateViews";
import { apiClient, ApiClientError } from "../lib/api-client";
import { useAuth } from "../lib/auth-context";
import { useInvestigationStream } from "../lib/use-investigation-stream";

const TERMINAL_STATES = new Set([
  "COMPLETED",
  "INCONCLUSIVE",
  "FAILED",
  "CANCELLED",
  "BUDGET_EXCEEDED",
]);

export function InvestigationsPage() {
  const { activeWorkspaceId, user } = useAuth();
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

  const graphQuery = useQuery({
    queryKey: ["investigation-graph", activeWorkspaceId, activeInv?.id],
    queryFn: () => apiClient.getInvestigationGraph(activeWorkspaceId!, activeInv!.id),
    enabled: Boolean(activeWorkspaceId && activeInv?.id),
    refetchInterval: isRunning ? 2500 : false,
  });

  const { status: streamStatus, events: streamedEvents } = useInvestigationStream({
    workspaceId: activeWorkspaceId ?? undefined,
    investigationId: activeInv?.id,
    enabled: isRunning,
    onEvent: () => {
      void queryClient.invalidateQueries({
        queryKey: ["investigation-timeline", activeWorkspaceId, activeInv?.id],
      });
      void queryClient.invalidateQueries({
        queryKey: ["investigation-graph", activeWorkspaceId, activeInv?.id],
      });
    },
  });

  const rcaQuery = useQuery({
    queryKey: ["investigation-rca", activeWorkspaceId, activeInv?.id],
    queryFn: () => apiClient.getInvestigationRca(activeWorkspaceId!, activeInv!.id),
    enabled: Boolean(activeWorkspaceId && activeInv?.id),
    refetchInterval: isRunning ? 2500 : false,
  });

  const optQuery = useQuery({
    queryKey: ["investigation-optimization", activeWorkspaceId, activeInv?.id],
    queryFn: () => apiClient.getInvestigationOptimization(activeWorkspaceId!, activeInv!.id),
    enabled: Boolean(activeWorkspaceId && activeInv?.id),
    refetchInterval: isRunning ? 3000 : false,
  });

  const rcaReport = rcaQuery.data?.latest_report ?? null;
  const rcaReview = rcaQuery.data?.latest_review ?? null;

  const remQuery = useQuery({
    queryKey: ["investigation-remediation", activeWorkspaceId, activeInv?.id],
    queryFn: () => apiClient.getInvestigationRemediation(activeWorkspaceId!, activeInv!.id),
    enabled: Boolean(activeWorkspaceId && activeInv?.id),
    refetchInterval: isRunning ? 3000 : false,
  });

  const remInvalidate = () =>
    void queryClient.invalidateQueries({
      queryKey: ["investigation-remediation", activeWorkspaceId, activeInv?.id],
    });

  const generateRemMutation = useMutation({
    mutationFn: (invId: string) => apiClient.createRemediationPlan(activeWorkspaceId!, invId),
    onSuccess: () => {
      setActionError(null);
      remInvalidate();
    },
    onError: (err) => {
      setActionError(err instanceof ApiClientError ? `${err.code}: ${err.message}` : err.message);
    },
  });

  const requestAprMutation = useMutation({
    mutationFn: (planId: string) =>
      apiClient.requestRemediationApproval(activeWorkspaceId!, planId),
    onSuccess: () => {
      setActionError(null);
      remInvalidate();
    },
    onError: (err) => {
      setActionError(err instanceof ApiClientError ? `${err.code}: ${err.message}` : err.message);
    },
  });

  const approveMutation = useMutation({
    mutationFn: (approvalId: string) =>
      apiClient.approveRemediation(activeWorkspaceId!, approvalId),
    onSuccess: () => {
      setActionError(null);
      remInvalidate();
    },
    onError: (err) => {
      setActionError(err instanceof ApiClientError ? `${err.code}: ${err.message}` : err.message);
    },
  });

  const executeRemMutation = useMutation({
    mutationFn: (planId: string) => apiClient.executeRemediationPlan(activeWorkspaceId!, planId),
    onSuccess: () => {
      setActionError(null);
      remInvalidate();
    },
    onError: (err) => {
      setActionError(err instanceof ApiClientError ? `${err.code}: ${err.message}` : err.message);
    },
  });

  const remState = remQuery.data ?? null;
  const latestPlan = remState?.latest_plan ?? null;
  const latestApproval = remState?.approvals?.[0] ?? null;
  const latestExecution = remState?.executions?.[0] ?? null;

  const verQuery = useQuery({
    queryKey: ["investigation-verification", activeWorkspaceId, activeInv?.id],
    queryFn: () => apiClient.getInvestigationVerification(activeWorkspaceId!, activeInv!.id),
    enabled: Boolean(activeWorkspaceId && activeInv?.id),
    refetchInterval: isRunning ? 3000 : false,
  });

  const runVerMutation = useMutation({
    mutationFn: (invId: string) =>
      apiClient.runInvestigationVerification(activeWorkspaceId!, invId),
    onSuccess: () => {
      setActionError(null);
      void queryClient.invalidateQueries({
        queryKey: ["investigation-verification", activeWorkspaceId, activeInv?.id],
      });
    },
    onError: (err) => {
      setActionError(err instanceof ApiClientError ? `${err.code}: ${err.message}` : err.message);
    },
  });

  const closeIncidentMutation = useMutation({
    mutationFn: (incidentId: string) =>
      apiClient.confirmIncidentClosure(activeWorkspaceId!, incidentId),
    onSuccess: () => {
      setActionError(null);
      void queryClient.invalidateQueries({
        queryKey: ["investigation-verification", activeWorkspaceId, activeInv?.id],
      });
    },
    onError: (err) => {
      setActionError(err instanceof ApiClientError ? `${err.code}: ${err.message}` : err.message);
    },
  });

  const verReport = verQuery.data?.latest_report ?? null;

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
              {activeInv.status === "WAITING_FOR_USER" && (
                <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-4 text-xs text-amber-100 space-y-2">
                  <div className="font-semibold text-sm text-amber-300">
                    Waiting for Antigravity Interactive MCP
                  </div>
                  <p>
                    This investigation is paused in{" "}
                    <span className="font-mono">WAITING_FOR_USER</span> (not actively running).
                    Instruct Antigravity IDE:
                  </p>
                  <div className="rounded-lg bg-slate-950/80 p-2.5 font-mono text-[11px] text-emerald-300 select-all">
                    Connect to OpsPilot MCP, claim pending task(s) for investigation {activeInv.id},
                    run authorized read-only tools, and submit structured findings.
                  </div>
                </div>
              )}
              {activeInv.status === "WAITING_FOR_USER" && (
                <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-4 text-xs text-amber-100 space-y-2">
                  <div className="font-semibold text-sm text-amber-300">
                    Waiting for Antigravity Interactive MCP
                  </div>
                  <p>
                    This investigation is paused in{" "}
                    <span className="font-mono">WAITING_FOR_USER</span> (not actively running).
                    Instruct Antigravity IDE:
                  </p>
                  <div className="rounded-lg bg-slate-950/80 p-2.5 font-mono text-[11px] text-emerald-300 select-all">
                    Connect to OpsPilot MCP, claim pending task(s) for investigation {activeInv.id},
                    run authorized read-only tools, and submit structured findings.
                  </div>
                </div>
              )}
              {graphQuery.data && (
                <div className="opspilot-card rounded-xl border border-slate-800 bg-slate-900 p-4 space-y-3">
                  <div className="flex items-center justify-between">
                    <h2 className="text-sm font-semibold text-slate-100">
                      Multi-Agent Execution Graph
                    </h2>
                    <span className="text-[11px] text-slate-400">
                      {graphQuery.data.nodes.length} nodes / {graphQuery.data.edges.length} edges
                    </span>
                  </div>
                  <AgentGraphCanvas snapshot={graphQuery.data} />
                </div>
              )}
              <div className="rounded-xl border border-slate-800 bg-slate-900 p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-xs font-medium text-emerald-300">
                        {activeInv.status}
                      </span>
                      <span className="text-xs text-slate-400">
                        Plan v{activeInv.plan_version} | Mode: {activeInv.execution_mode} | SSE:{" "}
                        {streamStatus} ({streamedEvents.length} live)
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

              {optQuery.data && (
                <div className="rounded-xl border border-slate-800 bg-slate-900 p-4 space-y-3 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-sm font-medium text-white">
                      Adaptive Reasoning &amp; Optimization Telemetry
                    </h3>
                    <span className="rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-[11px] font-medium text-emerald-300">
                      mode: {optQuery.data.policy.mode} | {optQuery.data.policy.policy_version}
                    </span>
                  </div>
                  <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
                    <div className="rounded-lg border border-slate-800 bg-slate-950 p-2">
                      <div className="text-[11px] text-slate-400">Complexity</div>
                      <div className="font-medium text-white">
                        {optQuery.data.complexity
                          ? `${optQuery.data.complexity.level} (budget ${optQuery.data.complexity.recommended_specialist_budget})`
                          : "—"}
                      </div>
                    </div>
                    <div className="rounded-lg border border-slate-800 bg-slate-950 p-2">
                      <div className="text-[11px] text-slate-400">Sufficiency</div>
                      <div className="font-medium text-white">
                        {optQuery.data.sufficiency?.outcome ?? "—"}
                      </div>
                    </div>
                    <div className="rounded-lg border border-slate-800 bg-slate-950 p-2">
                      <div className="text-[11px] text-slate-400">DAG / Dedup</div>
                      <div className="font-medium text-white">
                        {optQuery.data.task_dag
                          ? `${optQuery.data.task_dag.node_count} nodes (cp ${optQuery.data.task_dag.critical_path_length})`
                          : "0 nodes"}{" "}
                        | dedup {optQuery.data.deduplicated_tasks_count}
                      </div>
                    </div>
                    <div className="rounded-lg border border-slate-800 bg-slate-950 p-2">
                      <div className="text-[11px] text-slate-400">Skipped Agents</div>
                      <div className="font-medium text-slate-200 truncate">
                        {optQuery.data.skipped_agents.length > 0
                          ? optQuery.data.skipped_agents.join(", ")
                          : "none"}
                      </div>
                    </div>
                  </div>
                  {Object.keys(optQuery.data.reasoning_provenance).length > 0 && (
                    <div className="flex flex-wrap gap-1.5 pt-1">
                      {Object.entries(optQuery.data.reasoning_provenance).map(([agent, prov]) => (
                        <span
                          key={agent}
                          className="rounded border border-slate-700 bg-slate-950 px-2 py-0.5 text-[11px] text-slate-300"
                        >
                          {agent}: {prov}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              )}

              <div className="rounded-xl border border-slate-800 bg-slate-900 p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-medium text-white">Root Cause Analysis (RCA)</h3>
                  {rcaReport && (
                    <span className="rounded-full bg-indigo-500/15 px-2.5 py-0.5 text-xs font-medium text-indigo-300">
                      {rcaReport.rca_status} | Confidence:{" "}
                      {rcaReport.confidence_assessment.confidence_level}
                    </span>
                  )}
                </div>

                {rcaQuery.isLoading ? (
                  <LoadingState label="Loading RCA report..." />
                ) : !rcaReport ? (
                  <EmptyState
                    title="No RCA report yet"
                    description="RCA synthesis runs automatically after specialist evidence collection and Critic review."
                  />
                ) : (
                  <div className="space-y-4 text-xs">
                    <div className="rounded-lg border border-slate-800 bg-slate-950 p-3 space-y-1">
                      <div className="font-medium text-slate-400">Executive Summary</div>
                      <p className="text-slate-200">{rcaReport.executive_summary}</p>
                      <div className="text-[11px] text-slate-400 pt-1">
                        Critic Status: {rcaReport.critic_review_status} | Report v
                        {rcaReport.report_version} ({rcaReport.report_id})
                      </div>
                    </div>

                    <div className="space-y-2">
                      <div className="flex items-center justify-between">
                        <span className="font-medium text-white">Hypothesis Ranking</span>
                        <span className="text-[11px] text-amber-300">
                          Heuristic support scores (not calibrated probabilities)
                        </span>
                      </div>
                      <div className="space-y-2">
                        {[
                          ...rcaReport.selected_root_causes,
                          ...rcaReport.alternative_hypotheses,
                        ].map((h) => (
                          <div
                            key={h.hypothesis_id}
                            className="rounded-lg border border-slate-800 bg-slate-950 p-3 space-y-1"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-medium text-white">{h.title}</span>
                              <span className="font-mono text-emerald-300">
                                {h.status} | score {h.support_score}/100
                              </span>
                            </div>
                            <p className="text-slate-400">
                              {h.causal_explanation || h.description}
                            </p>
                            <div className="text-[11px] text-slate-500">
                              Supporting: {h.supporting_evidence_ids.length} | Opposing:{" "}
                              {h.opposing_evidence_ids.length} | Missing:{" "}
                              {h.missing_evidence.length}
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>

                    {rcaReport.causal_graph.nodes.length > 0 && (
                      <div className="space-y-2">
                        <div className="font-medium text-white">Causal Graph</div>
                        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                          {rcaReport.causal_graph.nodes.map((n) => (
                            <div
                              key={n.node_id}
                              className="rounded-lg border border-slate-800 bg-slate-950 p-2.5"
                            >
                              <div className="font-mono text-[11px] text-indigo-300">
                                {n.node_type}
                              </div>
                              <div className="text-slate-200">{n.title}</div>
                            </div>
                          ))}
                        </div>
                        {rcaReport.causal_graph.edges.length > 0 && (
                          <div className="space-y-1 pt-1">
                            {rcaReport.causal_graph.edges.map((e, idx) => (
                              <div
                                key={`${e.source_node_id}-${e.target_node_id}-${idx}`}
                                className="rounded bg-slate-950 px-2.5 py-1 text-[11px] text-slate-300 font-mono"
                              >
                                {e.source_node_id} --[{e.relationship_type}]--&gt;{" "}
                                {e.target_node_id}
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    )}

                    {(rcaReport.supporting_evidence.length > 0 ||
                      rcaReport.opposing_evidence.length > 0) && (
                      <div className="space-y-2">
                        <div className="font-medium text-white">Evidence Matrix</div>
                        <div className="max-h-48 overflow-y-auto space-y-1.5">
                          {[...rcaReport.supporting_evidence, ...rcaReport.opposing_evidence].map(
                            (lk, idx) => (
                              <div
                                key={`${lk.hypothesis_id}-${lk.evidence_id}-${idx}`}
                                className="rounded bg-slate-950 px-2.5 py-1.5 flex items-center justify-between gap-2"
                              >
                                <span className="font-mono text-emerald-300">{lk.evidence_id}</span>
                                <span className="text-slate-300 truncate">
                                  {lk.relationship}: {lk.relevant_observation}
                                </span>
                                <span className="text-slate-500">q={lk.quality_score}</span>
                              </div>
                            ),
                          )}
                        </div>
                      </div>
                    )}

                    {rcaReview && (
                      <div className="rounded-lg border border-slate-800 bg-slate-950 p-3 space-y-1">
                        <div className="font-medium text-white">
                          RCA Critic Review: {rcaReview.verdict}
                        </div>
                        <p className="text-slate-400">{rcaReview.rationale}</p>
                      </div>
                    )}
                  </div>
                )}
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-900 p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-medium text-white">
                    Remediation Center (Approval-Gated)
                  </h3>
                  {rcaReport && (
                    <button
                      type="button"
                      disabled={generateRemMutation.isPending}
                      onClick={() => generateRemMutation.mutate(activeInv.id)}
                      className="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-500"
                    >
                      Generate Remediation Plan
                    </button>
                  )}
                </div>

                {!remState?.has_plan ? (
                  <EmptyState
                    title="No remediation plan yet"
                    description="After RCA completes, generate a risk-assessed remediation plan for independent human approval."
                  />
                ) : (
                  <div className="space-y-3 text-xs">
                    {remState.eligibility && (
                      <div className="rounded-lg border border-slate-800 bg-slate-950 p-3">
                        <div className="font-medium text-white">
                          Eligibility: {remState.eligibility.status}
                        </div>
                        {remState.eligibility.blocking_reasons.length > 0 && (
                          <div className="text-rose-300 mt-1">
                            {remState.eligibility.blocking_reasons.join("; ")}
                          </div>
                        )}
                      </div>
                    )}

                    {latestPlan && (
                      <div className="rounded-lg border border-slate-800 bg-slate-950 p-3 space-y-2">
                        <div className="flex items-center justify-between">
                          <span className="font-medium text-white">
                            Plan v{latestPlan.plan_version}: {latestPlan.plan_objective}
                          </span>
                          <span className="font-mono text-amber-300">
                            {latestPlan.status} | Risk: {latestPlan.risk_assessment.risk_level}
                          </span>
                        </div>
                        <div className="text-[11px] text-slate-400 font-mono truncate">
                          Hash: {latestPlan.plan_hash}
                        </div>
                        <div className="flex flex-wrap gap-2 pt-1">
                          {latestPlan.status === "READY_FOR_APPROVAL" && (
                            <button
                              type="button"
                              disabled={requestAprMutation.isPending}
                              onClick={() => requestAprMutation.mutate(latestPlan.plan_id)}
                              className="rounded bg-amber-600 px-2.5 py-1 text-white hover:bg-amber-500"
                            >
                              Request Human Approval
                            </button>
                          )}
                          {latestApproval?.status === "PENDING" && (
                            <button
                              type="button"
                              disabled={
                                approveMutation.isPending ||
                                latestApproval.requested_by === user?.id
                              }
                              onClick={() => approveMutation.mutate(latestApproval.approval_id)}
                              className="rounded bg-emerald-600 px-2.5 py-1 text-white hover:bg-emerald-500 disabled:opacity-50"
                            >
                              {latestApproval.requested_by === user?.id
                                ? "Self-Approval Blocked"
                                : "Approve Plan"}
                            </button>
                          )}
                          {latestApproval?.status === "APPROVED" && (
                            <button
                              type="button"
                              disabled={executeRemMutation.isPending}
                              onClick={() => executeRemMutation.mutate(latestPlan.plan_id)}
                              className="rounded bg-emerald-700 px-2.5 py-1 text-white hover:bg-emerald-600"
                            >
                              Execute Approved Plan
                            </button>
                          )}
                        </div>
                      </div>
                    )}

                    {latestExecution && (
                      <div className="rounded-lg border border-slate-800 bg-slate-950 p-3 space-y-1">
                        <div className="font-medium text-white">
                          Execution {latestExecution.execution_id}: {latestExecution.status}
                        </div>
                        {latestExecution.post_check && (
                          <div className="text-emerald-300">
                            Post-check: {latestExecution.post_check.outcome} —{" "}
                            {latestExecution.post_check.details}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                )}
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-900 p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-medium text-white">
                    Verification Center & Incident Closure
                  </h3>
                  {rcaReport && (
                    <button
                      type="button"
                      disabled={runVerMutation.isPending}
                      onClick={() => runVerMutation.mutate(activeInv.id)}
                      className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-500"
                    >
                      Run Verification
                    </button>
                  )}
                </div>

                {!verReport ? (
                  <EmptyState
                    title="No verification report yet"
                    description="Run post-remediation verification to evaluate recovery criteria, workload comparability, and regressions."
                  />
                ) : (
                  <div className="space-y-3 text-xs">
                    <div className="rounded-lg border border-slate-800 bg-slate-950 p-3 space-y-1">
                      <div className="flex items-center justify-between">
                        <span className="font-medium text-white">
                          Recovery: {verReport.recovery.classification}
                        </span>
                        <span className="text-slate-400">
                          Critic: {verReport.critic_review.verdict}
                        </span>
                      </div>
                      <p className="text-slate-300">{verReport.recovery.summary}</p>
                      <div className="text-[11px] text-slate-400">
                        Workload comparable: {String(verReport.workload_comparability.comparable)} (
                        {verReport.workload_comparability.reason})
                      </div>
                    </div>

                    <div className="space-y-1.5">
                      {verReport.criteria_results.map((c) => (
                        <div
                          key={c.criterion_id}
                          className="rounded bg-slate-950 px-2.5 py-1.5 flex items-center justify-between gap-2"
                        >
                          <span className="text-slate-200">{c.description}</span>
                          <span
                            className={`font-mono ${
                              c.result === "PASS" ? "text-emerald-400" : "text-amber-300"
                            }`}
                          >
                            {c.result}
                          </span>
                        </div>
                      ))}
                    </div>

                    {verReport.resolution_recommendation.eligible_for_closure && (
                      <button
                        type="button"
                        disabled={closeIncidentMutation.isPending}
                        onClick={() => closeIncidentMutation.mutate(activeInv.incident_id)}
                        className="rounded bg-emerald-700 px-3 py-1.5 text-white hover:bg-emerald-600"
                      >
                        Confirm Human Incident Closure
                      </button>
                    )}
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
