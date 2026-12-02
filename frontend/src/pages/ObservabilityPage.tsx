import { useQuery } from "@tanstack/react-query";
import { ErrorState, LoadingState } from "../components/StateViews";
import { apiClient } from "../lib/api-client";
import { useAuth } from "../lib/auth-context";

export function ObservabilityPage({ mode }: { mode: "logs" | "metrics" | "traces" }) {
  const { activeWorkspaceId } = useAuth();

  const obsQuery = useQuery({
    queryKey: ["observability-summary", activeWorkspaceId],
    queryFn: () => apiClient.getObservabilitySummary(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
  });

  if (!activeWorkspaceId) return <LoadingState label="Selecting workspace..." />;
  if (obsQuery.isLoading) return <LoadingState label="Loading observability telemetry..." />;
  if (obsQuery.isError || !obsQuery.data) {
    return (
      <ErrorState
        message={
          obsQuery.error instanceof Error ? obsQuery.error.message : "Failed to load telemetry."
        }
      />
    );
  }

  const { audit_logs, tool_traces, prometheus_url } = obsQuery.data;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold capitalize">{mode} Explorer</h1>
        <p className="text-sm text-slate-400">
          Workspace-scoped sanitized audit logs, tool execution traces, and Prometheus endpoint
          status.
        </p>
      </div>

      {mode === "metrics" && (
        <div className="opspilot-card rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-2 text-xs">
          <div className="font-semibold text-sm">Prometheus Target</div>
          <div className="font-mono text-emerald-300">{prometheus_url}</div>
          <p className="text-slate-400">
            Use Tool Playground (`query_prometheus`, `get_service_metrics`) or Investigations for
            live PromQL queries.
          </p>
        </div>
      )}

      {mode === "logs" && (
        <div className="opspilot-card rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-2 text-xs">
          <div className="font-semibold text-sm">Sanitized Audit Logs ({audit_logs.length})</div>
          <div className="space-y-1.5 max-h-[500px] overflow-y-auto">
            {audit_logs.map((log) => (
              <div
                key={log.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 px-3 py-2"
              >
                <div>
                  <span className="font-mono text-emerald-300">{log.action}</span>{" "}
                  <span className="text-slate-400">
                    ({log.target_type}: {log.target_id})
                  </span>
                </div>
                <span className="text-slate-500">{new Date(log.created_at).toLocaleString()}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {mode === "traces" && (
        <div className="opspilot-card rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-2 text-xs">
          <div className="font-semibold text-sm">Tool Call Traces ({tool_traces.length})</div>
          <div className="space-y-1.5 max-h-[500px] overflow-y-auto">
            {tool_traces.map((tr) => (
              <div
                key={tr.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 px-3 py-2"
              >
                <div className="space-x-2">
                  <span className="font-mono text-sky-300">{tr.tool_name}</span>
                  <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px]">
                    {tr.status}
                  </span>
                  <span className="text-slate-500 font-mono">trace={tr.trace_id || "n/a"}</span>
                </div>
                <span className="text-slate-400">{tr.duration_ms} ms</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
