import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ErrorState, LoadingState } from "../components/StateViews";
import { apiClient } from "../lib/api-client";
import { useAuth } from "../lib/auth-context";

export function AnalyticsPage() {
  const { activeWorkspaceId } = useAuth();

  const usageQuery = useQuery({
    queryKey: ["dashboard-usage", activeWorkspaceId],
    queryFn: () => apiClient.getDashboardUsage(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
  });

  if (!activeWorkspaceId) return <LoadingState label="Selecting workspace..." />;
  if (usageQuery.isLoading) return <LoadingState label="Loading token & cost analytics..." />;
  if (usageQuery.isError || !usageQuery.data) {
    return (
      <ErrorState
        message={
          usageQuery.error instanceof Error
            ? usageQuery.error.message
            : "Failed to load usage analytics."
        }
      />
    );
  }

  const data = usageQuery.data;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold">Analytics & Cost Tracking</h1>
        <p className="text-sm text-slate-400">
          Token usage, estimated LLM cost, and tool execution latency separated by execution mode.
        </p>
      </div>

      <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200">
        Cost Tracking Status: <span className="font-semibold">{data.cost_tracking_status}</span> |
        LLM Configured: <span className="font-semibold">{String(data.llm_configured)}</span>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="opspilot-card rounded-xl border border-slate-800 bg-slate-900/70 p-4 text-xs">
          <div className="text-slate-400">Recent Tool Calls</div>
          <div className="mt-2 text-2xl font-semibold">{data.tool_call_summary.recent_count}</div>
        </div>
        <div className="opspilot-card rounded-xl border border-slate-800 bg-slate-900/70 p-4 text-xs">
          <div className="text-slate-400">Avg Tool Duration</div>
          <div className="mt-2 text-2xl font-semibold">
            {data.tool_call_summary.avg_duration_ms} ms
          </div>
        </div>
        <div className="opspilot-card rounded-xl border border-slate-800 bg-slate-900/70 p-4 text-xs">
          <div className="text-slate-400">Tool Call Errors</div>
          <div className="mt-2 text-2xl font-semibold">{data.tool_call_summary.error_count}</div>
        </div>
      </div>

      <div className="opspilot-card rounded-xl border border-slate-800 bg-slate-900/70 p-4">
        <div className="text-sm font-medium mb-3">Token Usage by Agent</div>
        {data.by_agent.length === 0 ? (
          <div className="text-xs text-slate-500 py-8 text-center">No agent runs recorded yet.</div>
        ) : (
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.by_agent}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="agent_id" stroke="#94a3b8" fontSize={11} />
                <YAxis stroke="#94a3b8" fontSize={11} />
                <Tooltip />
                <Bar dataKey="tokens" fill="#10b981" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>
    </div>
  );
}
