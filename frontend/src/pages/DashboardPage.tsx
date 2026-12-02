import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ErrorState, LoadingState } from "../components/StateViews";
import { apiClient } from "../lib/api-client";
import { useAuth } from "../lib/auth-context";

type WindowRange = "24h" | "7d" | "30d" | "all";

export function DashboardPage() {
  const { activeWorkspaceId } = useAuth();
  const [windowRange, setWindowRange] = useState<WindowRange>("7d");

  const overviewQuery = useQuery({
    queryKey: ["dashboard-overview", activeWorkspaceId, windowRange],
    queryFn: () => apiClient.getDashboardOverview(activeWorkspaceId!, windowRange),
    enabled: Boolean(activeWorkspaceId),
  });

  if (!activeWorkspaceId) return <LoadingState label="Selecting workspace..." />;
  if (overviewQuery.isLoading) return <LoadingState label="Loading operations overview..." />;
  if (overviewQuery.isError || !overviewQuery.data) {
    return (
      <ErrorState
        message={
          overviewQuery.error instanceof Error
            ? overviewQuery.error.message
            : "Failed to load dashboard overview."
        }
      />
    );
  }

  const data = overviewQuery.data;
  const c = data.counts;

  const attributionChartData = Object.entries(data.recovery_attribution_breakdown).map(
    ([name, count]) => ({ name, count }),
  );
  const severityChartData = Object.entries(data.incident_severity_breakdown).map(
    ([name, count]) => ({ name, count }),
  );

  const cards = [
    { label: "Open Incidents", value: c.open_incidents, sub: `${c.total_incidents} total` },
    {
      label: "Active Investigations",
      value: c.active_investigations,
      sub: `${c.completed_investigations} completed`,
    },
    { label: "Pending Approvals", value: c.pending_approvals, sub: "Human gate" },
    {
      label: "Agent-Remediated",
      value: c.agent_remediated_recoveries,
      sub: `${c.blocked_remediations} blocked / ${c.external_or_cleanup_recoveries} external/cleanup`,
    },
    { label: "Verified Memories", value: c.verified_memories, sub: `${c.total_memories} total` },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold">Operations Overview</h1>
          <p className="text-sm text-slate-400">
            Workspace-scoped incident, investigation, recovery attribution, and memory metrics.
          </p>
        </div>

        <div className="flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-900 p-1">
          {(["24h", "7d", "30d", "all"] as const).map((w) => (
            <button
              key={w}
              type="button"
              onClick={() => setWindowRange(w)}
              className={`rounded-md px-3 py-1 text-xs font-medium ${
                windowRange === w
                  ? "bg-emerald-500 text-slate-950"
                  : "text-slate-400 hover:text-slate-100"
              }`}
            >
              {w.toUpperCase()}
            </button>
          ))}
        </div>
      </div>

      {data.limitations.length > 0 && (
        <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200 space-y-1">
          {data.limitations.map((item) => (
            <div key={item}>{item}</div>
          ))}
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        {cards.map((card) => (
          <div
            key={card.label}
            className="opspilot-card rounded-xl border border-slate-800 bg-slate-900/70 p-4"
          >
            <div className="text-xs text-slate-400">{card.label}</div>
            <div className="mt-2 text-2xl font-semibold">{card.value}</div>
            <div className="mt-1 text-[11px] text-slate-400">{card.sub}</div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="opspilot-card rounded-xl border border-slate-800 bg-slate-900/70 p-4">
          <div className="text-sm font-medium mb-3">Incident Severity Breakdown</div>
          {severityChartData.length === 0 ? (
            <div className="text-xs text-slate-500 py-8 text-center">No incidents in window.</div>
          ) : (
            <div className="h-52">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={severityChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="name" stroke="#94a3b8" fontSize={11} />
                  <YAxis stroke="#94a3b8" fontSize={11} allowDecimals={false} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#10b981" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="opspilot-card rounded-xl border border-slate-800 bg-slate-900/70 p-4">
          <div className="text-sm font-medium mb-3">Recovery Attribution Breakdown</div>
          {attributionChartData.length === 0 ? (
            <div className="text-xs text-slate-500 py-8 text-center">
              No verification runs in window.
            </div>
          ) : (
            <div className="h-52">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={attributionChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="name" stroke="#94a3b8" fontSize={10} />
                  <YAxis stroke="#94a3b8" fontSize={11} allowDecimals={false} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="opspilot-card rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold">Recent Incidents</h2>
            <Link to="/incidents" className="text-xs text-emerald-400 hover:underline">
              View all
            </Link>
          </div>
          {data.recent_incidents.length === 0 ? (
            <div className="text-xs text-slate-500">No recent incidents.</div>
          ) : (
            <div className="space-y-2">
              {data.recent_incidents.map((inc) => (
                <div
                  key={inc.id}
                  className="flex items-center justify-between rounded-lg border border-slate-800 px-3 py-2 text-xs"
                >
                  <span className="truncate font-medium">{inc.title}</span>
                  <span className="text-slate-400 uppercase">{inc.severity}</span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="opspilot-card rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold">Recent Investigations</h2>
            <Link to="/investigations" className="text-xs text-emerald-400 hover:underline">
              Open workspace
            </Link>
          </div>
          {data.recent_investigations.length === 0 ? (
            <div className="text-xs text-slate-500">No investigations yet.</div>
          ) : (
            <div className="space-y-2">
              {data.recent_investigations.map((inv) => (
                <div
                  key={inv.id}
                  className="flex items-center justify-between rounded-lg border border-slate-800 px-3 py-2 text-xs gap-2"
                >
                  <span className="truncate">{inv.summary || inv.id}</span>
                  <span className="shrink-0 rounded bg-slate-800 px-2 py-0.5 text-[10px] text-emerald-300">
                    {inv.status} ({inv.execution_mode})
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
