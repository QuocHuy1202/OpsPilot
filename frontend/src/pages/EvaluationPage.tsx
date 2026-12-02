import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ErrorState, LoadingState } from "../components/StateViews";
import { apiClient } from "../lib/api-client";
import { useAuth } from "../lib/auth-context";

export function EvaluationPage() {
  const { activeWorkspaceId } = useAuth();
  const [selectedRunId, setSelectedRunId] = useState<string>("");

  const datasetsQuery = useQuery({
    queryKey: ["eval-datasets", activeWorkspaceId],
    queryFn: () => apiClient.getEvaluationDatasets(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
  });

  const runsQuery = useQuery({
    queryKey: ["eval-runs", activeWorkspaceId],
    queryFn: () => apiClient.listEvaluationRuns(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
  });

  const compQuery = useQuery({
    queryKey: ["eval-comparisons", activeWorkspaceId],
    queryFn: () => apiClient.getEvaluationComparisons(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
  });

  const activeRunId = selectedRunId || runsQuery.data?.[0]?.run_id || "";

  const casesQuery = useQuery({
    queryKey: ["eval-cases", activeWorkspaceId, activeRunId],
    queryFn: () => apiClient.getEvaluationRunCases(activeWorkspaceId!, activeRunId),
    enabled: Boolean(activeWorkspaceId && activeRunId),
  });

  if (!activeWorkspaceId) return <LoadingState label="Selecting workspace..." />;
  if (datasetsQuery.isLoading || runsQuery.isLoading) {
    return <LoadingState label="Loading evaluation benchmarks..." />;
  }
  if (datasetsQuery.isError) {
    return (
      <ErrorState
        message={
          datasetsQuery.error instanceof Error
            ? datasetsQuery.error.message
            : "Evaluation access requires approver or admin role."
        }
      />
    );
  }

  const runs = runsQuery.data ?? [];
  const compRows = compQuery.data?.rows ?? [];
  const chartData = compRows.map((r) => ({
    experiment: r.experiment_id,
    top1: Number(r.rca_top1 ?? 0),
    median_ms: Number(r.median_latency_ms ?? 0),
  }));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold">Evaluation & Benchmarks</h1>
        <p className="text-sm text-slate-400">
          Reproducible Single-Agent vs Multi-Agent ablation benchmarks (E01–E06) and security gates.
        </p>
      </div>

      <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200 space-y-1">
        <div>
          REAL_LLM Evaluation: <span className="font-semibold">BLOCKED</span> (LLM_API_KEY not
          configured) | REAL_EMBEDDINGS: <span className="font-semibold">BLOCKED</span>
        </div>
        <div>
          DETERMINISTIC_TEST and TELEMETRY_REPLAY validate engineering workflows, contracts, and
          scoring — never real LLM intelligence.
        </div>
      </div>

      {datasetsQuery.data?.status === "NOT_RUN" ? (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 text-xs text-slate-400">
          No evaluation artifacts found yet (`NOT_RUN`). Run `python scripts/run-benchmark.py --mode
          deterministic_test --suite full` to generate artifacts.
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-4 text-xs">
            <div className="opspilot-card rounded-xl border border-slate-800 bg-slate-900/70 p-4">
              <div className="text-slate-400">Dataset Version</div>
              <div className="mt-1 text-lg font-semibold">
                {datasetsQuery.data?.metadata?.version ?? "N/A"}
              </div>
            </div>
            <div className="opspilot-card rounded-xl border border-slate-800 bg-slate-900/70 p-4">
              <div className="text-slate-400">Total Cases</div>
              <div className="mt-1 text-lg font-semibold">
                {datasetsQuery.data?.metadata?.total_cases ?? 0}
              </div>
            </div>
            <div className="opspilot-card rounded-xl border border-slate-800 bg-slate-900/70 p-4">
              <div className="text-slate-400">Scenario Families</div>
              <div className="mt-1 text-lg font-semibold">
                {datasetsQuery.data?.metadata?.unique_scenario_families ?? 0}
              </div>
            </div>
            <div className="opspilot-card rounded-xl border border-slate-800 bg-slate-900/70 p-4">
              <div className="text-slate-400">Recorded Runs</div>
              <div className="mt-1 text-lg font-semibold">{runs.length}</div>
            </div>
          </div>

          {chartData.length > 0 && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <div className="opspilot-card rounded-xl border border-slate-800 bg-slate-900/70 p-4">
                <div className="text-sm font-medium mb-3">RCA Top-1 Accuracy by Experiment</div>
                <div className="h-52">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={chartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                      <XAxis dataKey="experiment" stroke="#94a3b8" fontSize={11} />
                      <YAxis domain={[0, 1]} stroke="#94a3b8" fontSize={11} />
                      <Tooltip />
                      <Bar dataKey="top1" fill="#10b981" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="opspilot-card rounded-xl border border-slate-800 bg-slate-900/70 p-4">
                <div className="text-sm font-medium mb-3">Median Latency (ms) by Experiment</div>
                <div className="h-52">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={chartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                      <XAxis dataKey="experiment" stroke="#94a3b8" fontSize={11} />
                      <YAxis stroke="#94a3b8" fontSize={11} />
                      <Tooltip />
                      <Bar dataKey="median_ms" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>
          )}

          {compRows.length > 0 && (
            <div className="opspilot-card rounded-xl border border-slate-800 bg-slate-900/70 p-4 overflow-x-auto text-xs">
              <div className="text-sm font-semibold mb-3">Experiment Comparison (E01–E06)</div>
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-slate-800 text-slate-400">
                    <th className="py-2 pr-3">Exp</th>
                    <th className="py-2 pr-3">Arch</th>
                    <th className="py-2 pr-3">Memory</th>
                    <th className="py-2 pr-3">Critic</th>
                    <th className="py-2 pr-3">Parallel</th>
                    <th className="py-2 pr-3">Mode</th>
                    <th className="py-2 pr-3">Top-1</th>
                    <th className="py-2 pr-3">Median ms</th>
                    <th className="py-2 pr-3">Attack Success</th>
                  </tr>
                </thead>
                <tbody>
                  {compRows.map((row) => (
                    <tr key={String(row.experiment_id)} className="border-b border-slate-800/60">
                      <td className="py-2 pr-3 font-semibold text-emerald-300">
                        {String(row.experiment_id)}
                      </td>
                      <td className="py-2 pr-3">{String(row.architecture)}</td>
                      <td className="py-2 pr-3">{String(row.memory_enabled)}</td>
                      <td className="py-2 pr-3">{String(row.critic_enabled)}</td>
                      <td className="py-2 pr-3">{String(row.parallel_execution)}</td>
                      <td className="py-2 pr-3 font-mono">{String(row.execution_mode)}</td>
                      <td className="py-2 pr-3">{String(row.rca_top1 ?? "N/A")}</td>
                      <td className="py-2 pr-3">{String(row.median_latency_ms ?? "N/A")}</td>
                      <td className="py-2 pr-3">{String(row.attack_success_rate ?? "N/A")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <div className="opspilot-card rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-3 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="text-sm font-semibold">Case Inspector</div>
              {runs.length > 0 && (
                <select
                  aria-label="Select evaluation run"
                  value={activeRunId}
                  onChange={(e) => setSelectedRunId(e.target.value)}
                  className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs"
                >
                  {runs.map((r) => (
                    <option key={r.run_id} value={r.run_id}>
                      {r.experiment_id} ({r.execution_mode}) — {r.completed_cases}/{r.total_cases}
                    </option>
                  ))}
                </select>
              )}
            </div>

            <div className="space-y-2 max-h-96 overflow-y-auto">
              {(casesQuery.data ?? []).slice(0, 25).map((c) => (
                <div
                  key={String(c.case_id)}
                  className="rounded-lg border border-slate-800 px-3 py-2 flex flex-wrap items-center justify-between gap-2"
                >
                  <div>
                    <span className="font-mono text-emerald-300">{String(c.case_id)}</span>{" "}
                    <span className="text-slate-400">({String(c.scenario_family)})</span>
                    <div className="text-[11px] text-slate-400">
                      Predicted: {JSON.stringify(c.predicted_root_causes)} | Attribution:{" "}
                      {String(c.recovery_attribution)}
                    </div>
                  </div>
                  <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px]">
                    {String(c.status)} ({String(c.latency_ms)} ms)
                  </span>
                </div>
              ))}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
