import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { EmptyState, ErrorState, LoadingState } from "../components/StateViews";
import { apiClient, ApiClientError } from "../lib/api-client";
import { useAuth } from "../lib/auth-context";

export function SandboxLabPage() {
  const { user, activeWorkspaceId } = useAuth();
  const queryClient = useQueryClient();
  const [actionError, setActionError] = useState<string | null>(null);
  const [loadTarget, setLoadTarget] = useState("customer_orders");
  const [concurrency, setConcurrency] = useState(5);
  const [rps, setRps] = useState(20);
  const [durationSeconds, setDurationSeconds] = useState(10);
  const [activeLoadRunId, setActiveLoadRunId] = useState<string | null>(null);

  const activeRole =
    user?.workspaces.find((w) => w.workspace_id === activeWorkspaceId)?.role ?? "viewer";
  const canInvestigate = activeRole === "investigator" || activeRole === "admin";
  const canApprove = activeRole === "approver" || activeRole === "admin";

  const statusQuery = useQuery({
    queryKey: ["sandbox-status", activeWorkspaceId],
    queryFn: () => apiClient.getSandboxStatus(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
    refetchInterval: 5000,
  });

  const scenariosQuery = useQuery({
    queryKey: ["sandbox-scenarios", activeWorkspaceId],
    queryFn: () => apiClient.listSandboxScenarios(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
  });

  const approvalsQuery = useQuery({
    queryKey: ["sandbox-approvals", activeWorkspaceId],
    queryFn: () => apiClient.listSandboxApprovals(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
    refetchInterval: 5000,
  });

  const loadRunQuery = useQuery({
    queryKey: ["sandbox-load-run", activeWorkspaceId, activeLoadRunId],
    queryFn: () => apiClient.getLoadTest(activeWorkspaceId!, activeLoadRunId!),
    enabled: Boolean(activeWorkspaceId && activeLoadRunId),
    refetchInterval: (q) => (q.state.data?.status === "running" ? 1500 : false),
  });

  const incidentsQuery = useQuery({
    queryKey: ["incidents", activeWorkspaceId],
    queryFn: () => apiClient.listIncidents(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
  });

  const projectsQuery = useQuery({
    queryKey: ["projects", activeWorkspaceId],
    queryFn: () => apiClient.listProjects(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
  });

  const refreshSandbox = () => {
    void queryClient.invalidateQueries({ queryKey: ["sandbox-status", activeWorkspaceId] });
    void queryClient.invalidateQueries({ queryKey: ["sandbox-approvals", activeWorkspaceId] });
  };

  const requestMutation = useMutation({
    mutationFn: (scenarioId: string) =>
      apiClient.requestSandboxActivation(activeWorkspaceId!, scenarioId, 120),
    onSuccess: () => {
      setActionError(null);
      refreshSandbox();
    },
    onError: (err) => {
      setActionError(err instanceof ApiClientError ? `${err.code}: ${err.message}` : err.message);
    },
  });

  const activateMutation = useMutation({
    mutationFn: (args: { scenarioId: string; approvalId: string; planHash: string }) =>
      apiClient.activateSandboxScenario(activeWorkspaceId!, args.scenarioId, {
        approval_id: args.approvalId,
        plan_hash: args.planHash,
        duration_seconds: 120,
      }),
    onSuccess: () => {
      setActionError(null);
      refreshSandbox();
    },
    onError: (err) => {
      setActionError(err instanceof ApiClientError ? `${err.code}: ${err.message}` : err.message);
    },
  });

  const resetMutation = useMutation({
    mutationFn: () => apiClient.resetSandbox(activeWorkspaceId!),
    onSuccess: () => {
      setActionError(null);
      refreshSandbox();
    },
    onError: (err) => {
      setActionError(err instanceof ApiClientError ? `${err.code}: ${err.message}` : err.message);
    },
  });

  const startLoadMutation = useMutation({
    mutationFn: () =>
      apiClient.startLoadTest(activeWorkspaceId!, {
        target: loadTarget,
        concurrency,
        rps,
        duration_seconds: durationSeconds,
      }),
    onSuccess: (run) => {
      setActionError(null);
      setActiveLoadRunId(run.run_id);
    },
    onError: (err) => {
      setActionError(err instanceof ApiClientError ? `${err.code}: ${err.message}` : err.message);
    },
  });

  const cancelLoadMutation = useMutation({
    mutationFn: (runId: string) => apiClient.cancelLoadTest(activeWorkspaceId!, runId),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: ["sandbox-load-run", activeWorkspaceId, activeLoadRunId],
      });
    },
  });

  const createIncidentMutation = useMutation({
    mutationFn: (payload: {
      project_id: string;
      severity: "low" | "medium" | "high" | "critical";
      title: string;
      observed_symptoms: string;
    }) => apiClient.createIncidentFromSymptoms(activeWorkspaceId!, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["incidents", activeWorkspaceId] });
      void queryClient.invalidateQueries({ queryKey: ["workspace-summary", activeWorkspaceId] });
    },
    onError: (err) => {
      setActionError(err instanceof ApiClientError ? `${err.code}: ${err.message}` : err.message);
    },
  });

  if (!activeWorkspaceId) {
    return (
      <EmptyState
        title="No workspace selected"
        description="Select a workspace to access the Sandbox Lab."
      />
    );
  }

  const sandboxStatus = statusQuery.data;
  const scenarios = scenariosQuery.data ?? [];
  const approvals = approvalsQuery.data ?? [];
  const loadRun = loadRunQuery.data;
  const firstProjectId = projectsQuery.data?.[0]?.id;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-xl font-semibold text-white">Sandbox Lab</h1>
            <span className="rounded-full border border-amber-500/40 bg-amber-500/10 px-2.5 py-0.5 text-[11px] font-medium text-amber-300">
              SANDBOX ONLY (DEV)
            </span>
          </div>
          <p className="mt-1 text-sm text-slate-400">
            Controlled fault simulation &amp; load generation against isolated sandbox services.
          </p>
        </div>

        <button
          type="button"
          disabled={resetMutation.isPending}
          onClick={() => {
            if (window.confirm("Reset all sandbox faults back to healthy baseline?")) {
              resetMutation.mutate();
            }
          }}
          className="rounded-lg border border-rose-500/40 bg-rose-950/30 px-4 py-2 text-xs font-medium text-rose-300 hover:bg-rose-900/40 disabled:opacity-50"
        >
          {resetMutation.isPending ? "Resetting..." : "Reset Sandbox"}
        </button>
      </div>

      {actionError && <ErrorState message={actionError} />}

      {statusQuery.isLoading ? (
        <LoadingState label="Checking sandbox status..." />
      ) : statusQuery.isError ? (
        <ErrorState message={statusQuery.error.message} />
      ) : sandboxStatus ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
          <div className="rounded-xl border border-slate-800 bg-slate-900 p-4">
            <div className="text-xs text-slate-400">Lifecycle State</div>
            <div className="mt-1 text-lg font-semibold text-white">{sandboxStatus.lifecycle}</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900 p-4">
            <div className="text-xs text-slate-400">Active Scenario</div>
            <div className="mt-1 text-lg font-semibold text-emerald-400">
              {sandboxStatus.active_scenario_id ?? "None (Healthy)"}
            </div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900 p-4">
            <div className="text-xs text-slate-400">Orders API Sandbox</div>
            <div className="mt-1 text-lg font-semibold text-white">
              {sandboxStatus.orders_api_health}
            </div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900 p-4">
            <div className="text-xs text-slate-400">Inventory Dependency</div>
            <div className="mt-1 text-lg font-semibold text-white">
              {sandboxStatus.inventory_service_health}
            </div>
          </div>
        </div>
      ) : null}

      <section className="space-y-3">
        <h2 className="text-base font-medium text-white">Incident Scenarios (Approval-Gated)</h2>
        {scenariosQuery.isLoading ? (
          <LoadingState label="Loading scenarios..." />
        ) : (
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {scenarios.map((sc) => {
              const pendingApproval = approvals.find(
                (a) => a.scenario_id === sc.scenario_id && a.status === "pending",
              );
              const isBusy = sandboxStatus?.lifecycle === "ACTIVE";
              return (
                <div
                  key={sc.scenario_id}
                  className="rounded-xl border border-slate-800 bg-slate-900 p-5 flex flex-col justify-between gap-4"
                >
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-xs text-emerald-400">{sc.scenario_id}</span>
                      <span className="rounded-full bg-slate-800 px-2.5 py-0.5 text-[11px] text-slate-300">
                        {sc.fault_category}
                      </span>
                    </div>
                    <h3 className="mt-2 text-sm font-semibold text-white">{sc.name}</h3>
                    <p className="mt-1 text-xs text-slate-400">{sc.description}</p>
                    <ul className="mt-3 list-disc list-inside space-y-1 text-xs text-slate-400">
                      {sc.expected_symptoms.map((sym) => (
                        <li key={sym}>{sym}</li>
                      ))}
                    </ul>
                  </div>

                  <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-slate-800">
                    <button
                      type="button"
                      disabled={!canInvestigate || isBusy || requestMutation.isPending}
                      onClick={() => {
                        if (
                          window.confirm(
                            `Request activation approval for ${sc.scenario_id} (${sc.name})?`,
                          )
                        ) {
                          requestMutation.mutate(sc.scenario_id);
                        }
                      }}
                      className="rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700 disabled:opacity-40"
                    >
                      1. Request Activation
                    </button>

                    {pendingApproval && (
                      <button
                        type="button"
                        disabled={!canApprove || isBusy || activateMutation.isPending}
                        onClick={() => {
                          if (
                            window.confirm(
                              `Approve & activate ${sc.scenario_id} (approval ${pendingApproval.id})?`,
                            )
                          ) {
                            activateMutation.mutate({
                              scenarioId: sc.scenario_id,
                              approvalId: pendingApproval.id,
                              planHash: pendingApproval.plan_hash,
                            });
                          }
                        }}
                        className="rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-amber-500 disabled:opacity-40"
                      >
                        2. Approve &amp; Activate
                      </button>
                    )}

                    {pendingApproval && (
                      <span className="text-[11px] text-amber-300">
                        Pending approval ({pendingApproval.id.slice(0, 8)})
                      </span>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>

      <section className="rounded-xl border border-slate-800 bg-slate-900 p-5 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-medium text-white">Bounded Load Generator</h2>
          {loadRun?.status === "running" && (
            <button
              type="button"
              onClick={() => cancelLoadMutation.mutate(loadRun.run_id)}
              className="rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-rose-500"
            >
              Cancel Load Test
            </button>
          )}
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
          <select
            value={loadTarget}
            onChange={(e) => setLoadTarget(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
          >
            <option value="customer_orders">GET /api/orders/customer/:id</option>
            <option value="list_orders">GET /api/orders</option>
            <option value="order_statistics">GET /api/orders/statistics</option>
            <option value="create_order">POST /api/orders</option>
            <option value="health">GET /health</option>
          </select>
          <input
            type="number"
            min={1}
            max={50}
            value={concurrency}
            onChange={(e) => setConcurrency(Number(e.target.value))}
            aria-label="Concurrency"
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
          />
          <input
            type="number"
            min={1}
            max={200}
            value={rps}
            onChange={(e) => setRps(Number(e.target.value))}
            aria-label="RPS"
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
          />
          <input
            type="number"
            min={1}
            max={120}
            value={durationSeconds}
            onChange={(e) => setDurationSeconds(Number(e.target.value))}
            aria-label="Duration seconds"
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
          />
        </div>

        <div className="flex items-center gap-3">
          <button
            type="button"
            disabled={!canInvestigate || startLoadMutation.isPending}
            onClick={() => startLoadMutation.mutate()}
            className="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-medium text-white hover:bg-emerald-500 disabled:opacity-40"
          >
            {startLoadMutation.isPending ? "Starting..." : "Start Load Test"}
          </button>

          {loadRun && firstProjectId && (
            <button
              type="button"
              disabled={!canInvestigate || createIncidentMutation.isPending}
              onClick={() =>
                createIncidentMutation.mutate({
                  project_id: firstProjectId,
                  severity: loadRun.failed_requests > 0 ? "high" : "medium",
                  title: `Observed degradation on ${loadRun.target}`,
                  observed_symptoms: `Measured p95=${loadRun.p95_latency_ms}ms, failed=${loadRun.failed_requests}/${loadRun.total_requests}, status_codes=${JSON.stringify(loadRun.status_codes)}`,
                })
              }
              className="rounded-lg border border-slate-700 bg-slate-800 px-4 py-2 text-xs font-medium text-slate-200 hover:bg-slate-700 disabled:opacity-40"
            >
              Record Incident from Symptoms
            </button>
          )}
        </div>

        {loadRun && (
          <div className="grid grid-cols-2 gap-3 pt-2 border-t border-slate-800 sm:grid-cols-6 text-xs">
            <div>
              <div className="text-slate-400">Status</div>
              <div className="font-semibold text-white">{loadRun.status}</div>
            </div>
            <div>
              <div className="text-slate-400">Requests</div>
              <div className="font-semibold text-white">
                {loadRun.successful_requests}/{loadRun.total_requests} ok
              </div>
            </div>
            <div>
              <div className="text-slate-400">Failed / Timeouts</div>
              <div className="font-semibold text-rose-300">
                {loadRun.failed_requests} / {loadRun.timeout_count}
              </div>
            </div>
            <div>
              <div className="text-slate-400">p50 / p95 (ms)</div>
              <div className="font-semibold text-white">
                {loadRun.p50_latency_ms} / {loadRun.p95_latency_ms}
              </div>
            </div>
            <div>
              <div className="text-slate-400">p99 (ms)</div>
              <div className="font-semibold text-white">{loadRun.p99_latency_ms}</div>
            </div>
            <div>
              <div className="text-slate-400">Status Codes</div>
              <div className="font-mono text-slate-200">{JSON.stringify(loadRun.status_codes)}</div>
            </div>
          </div>
        )}
      </section>

      <section className="space-y-2">
        <h2 className="text-base font-medium text-white">Recent Incidents</h2>
        {(incidentsQuery.data?.length ?? 0) === 0 ? (
          <EmptyState
            title="No incidents recorded"
            description="Record an incident from observed load-test symptoms above."
          />
        ) : (
          <div className="space-y-2">
            {incidentsQuery.data!.slice(0, 5).map((inc) => (
              <div
                key={inc.id}
                className="rounded-lg border border-slate-800 bg-slate-900 px-4 py-3 flex items-center justify-between text-xs"
              >
                <div>
                  <div className="font-medium text-white">{inc.title}</div>
                  <div className="text-slate-400">{inc.description}</div>
                </div>
                <span className="rounded-full bg-slate-800 px-2.5 py-0.5 text-slate-300">
                  {inc.severity}
                </span>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
