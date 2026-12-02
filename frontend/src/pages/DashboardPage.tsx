import { useQuery } from "@tanstack/react-query";
import { EmptyState, ErrorState, LoadingState } from "../components/StateViews";
import { apiClient } from "../lib/api-client";
import { useAuth } from "../lib/auth-context";

export function DashboardPage() {
  const { activeWorkspaceId } = useAuth();

  const summaryQuery = useQuery({
    queryKey: ["workspace-summary", activeWorkspaceId],
    queryFn: () => apiClient.getWorkspaceSummary(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
  });

  if (!activeWorkspaceId) {
    return (
      <EmptyState
        title="No workspace selected"
        description="Assign or select a workspace to view operational metrics."
      />
    );
  }

  if (summaryQuery.isLoading) {
    return <LoadingState label="Loading workspace summary..." />;
  }

  if (summaryQuery.isError) {
    return <ErrorState message={summaryQuery.error.message} />;
  }

  const data = summaryQuery.data!;
  const cards = [
    { label: "Projects", value: data.project_count },
    { label: "Services", value: data.service_count },
    { label: "Open Incidents", value: data.open_incident_count },
    { label: "Total Incidents", value: data.total_incident_count },
    { label: "Agent Runs", value: data.agent_run_count },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-white">Workspace Overview</h1>
        <p className="mt-1 text-sm text-slate-400">
          Live counts from PostgreSQL. Latency and evaluation metrics appear once runs execute.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
        {cards.map((card) => (
          <div key={card.label} className="rounded-xl border border-slate-800 bg-slate-900 p-5">
            <div className="text-xs font-medium text-slate-400">{card.label}</div>
            <div className="mt-2 text-2xl font-semibold text-white">{card.value}</div>
          </div>
        ))}
      </div>

      {data.total_incident_count === 0 && (
        <EmptyState
          title="No incidents recorded yet"
          description="Create a manual incident or connect an Alertmanager webhook in Phase 2+ to start investigations."
        />
      )}
    </div>
  );
}
