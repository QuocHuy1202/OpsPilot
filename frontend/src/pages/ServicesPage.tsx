import { useQuery } from "@tanstack/react-query";
import { ErrorState, LoadingState } from "../components/StateViews";
import { apiClient } from "../lib/api-client";
import { useAuth } from "../lib/auth-context";

export function ServicesPage() {
  const { activeWorkspaceId } = useAuth();

  const servicesQuery = useQuery({
    queryKey: ["dashboard-services", activeWorkspaceId],
    queryFn: () => apiClient.getDashboardServices(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
  });

  if (!activeWorkspaceId) return <LoadingState label="Selecting workspace..." />;
  if (servicesQuery.isLoading) return <LoadingState label="Loading services & sandbox health..." />;
  if (servicesQuery.isError || !servicesQuery.data) {
    return (
      <ErrorState
        message={
          servicesQuery.error instanceof Error
            ? servicesQuery.error.message
            : "Failed to load services."
        }
      />
    );
  }

  const { services, sandbox_status } = servicesQuery.data;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold">Services & Sandbox Inventory</h1>
        <p className="text-sm text-slate-400">
          Monitored workspace services, open incident counts, and live sandbox health.
        </p>
      </div>

      <div className="opspilot-card rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-2 text-xs">
        <div className="font-semibold text-sm text-slate-100">Live Sandbox Environment</div>
        <pre className="overflow-x-auto rounded-lg bg-slate-950 p-3 font-mono text-[11px] text-emerald-300">
          {JSON.stringify(sandbox_status, null, 2)}
        </pre>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {services.length === 0 ? (
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 text-xs text-slate-400">
            No services registered in this workspace.
          </div>
        ) : (
          services.map((svc) => (
            <div
              key={svc.id}
              className="opspilot-card rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-2 text-xs"
            >
              <div className="flex items-center justify-between">
                <span className="font-semibold text-sm">{svc.name}</span>
                <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] uppercase text-sky-300">
                  {svc.environment}
                </span>
              </div>
              <div className="text-slate-400">
                Open Incidents:{" "}
                <span className="font-semibold text-slate-100">{svc.open_incidents}</span>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
