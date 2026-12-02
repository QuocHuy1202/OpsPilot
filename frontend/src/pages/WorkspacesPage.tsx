import { useQuery } from "@tanstack/react-query";
import { EmptyState, ErrorState, LoadingState } from "../components/StateViews";
import { apiClient } from "../lib/api-client";
import { useAuth } from "../lib/auth-context";

export function WorkspacesPage() {
  const { activeWorkspaceId, setActiveWorkspaceId } = useAuth();
  const workspacesQuery = useQuery({
    queryKey: ["workspaces"],
    queryFn: apiClient.listWorkspaces,
  });

  if (workspacesQuery.isLoading) {
    return <LoadingState label="Loading workspaces..." />;
  }
  if (workspacesQuery.isError) {
    return <ErrorState message={workspacesQuery.error.message} />;
  }

  const workspaces = workspacesQuery.data ?? [];

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold text-white">Workspaces</h1>
      {workspaces.length === 0 ? (
        <EmptyState
          title="No workspaces found"
          description="Ask an administrator to add you to a workspace."
        />
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {workspaces.map((ws) => {
            const isActive = ws.id === activeWorkspaceId;
            return (
              <div
                key={ws.id}
                className={`rounded-xl border p-5 ${
                  isActive
                    ? "border-emerald-500/50 bg-emerald-950/10"
                    : "border-slate-800 bg-slate-900"
                }`}
              >
                <div className="flex items-center justify-between">
                  <h2 className="text-base font-medium text-white">{ws.name}</h2>
                  <span className="rounded-full bg-slate-800 px-2.5 py-0.5 text-xs text-slate-300">
                    {ws.role}
                  </span>
                </div>
                <p className="mt-1 text-xs text-slate-400">Slug: {ws.slug}</p>
                <button
                  type="button"
                  onClick={() => setActiveWorkspaceId(ws.id)}
                  className="mt-4 rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
                >
                  {isActive ? "Active workspace" : "Select workspace"}
                </button>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
