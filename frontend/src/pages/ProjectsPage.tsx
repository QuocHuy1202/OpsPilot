import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { EmptyState, ErrorState, LoadingState } from "../components/StateViews";
import { apiClient, ApiClientError } from "../lib/api-client";
import { useAuth } from "../lib/auth-context";

export function ProjectsPage() {
  const { activeWorkspaceId } = useAuth();
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [formError, setFormError] = useState<string | null>(null);

  const projectsQuery = useQuery({
    queryKey: ["projects", activeWorkspaceId],
    queryFn: () => apiClient.listProjects(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
  });

  const createMutation = useMutation({
    mutationFn: () => apiClient.createProject(activeWorkspaceId!, { name, description }),
    onSuccess: () => {
      setName("");
      setDescription("");
      setFormError(null);
      void queryClient.invalidateQueries({ queryKey: ["projects", activeWorkspaceId] });
      void queryClient.invalidateQueries({ queryKey: ["workspace-summary", activeWorkspaceId] });
    },
    onError: (err) => {
      setFormError(err instanceof ApiClientError ? `${err.code}: ${err.message}` : err.message);
    },
  });

  if (!activeWorkspaceId) {
    return (
      <EmptyState
        title="No workspace selected"
        description="Select a workspace to manage its projects."
      />
    );
  }

  const handleCreate = (e: FormEvent) => {
    e.preventDefault();
    createMutation.mutate();
  };

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-semibold text-white">Projects</h1>

      <form
        onSubmit={handleCreate}
        className="rounded-xl border border-slate-800 bg-slate-900 p-5 space-y-3"
      >
        <h2 className="text-sm font-medium text-slate-200">Create Project</h2>
        {formError && <ErrorState message={formError} />}
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <input
            type="text"
            required
            placeholder="Project name (e.g. orders-platform)"
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
          />
          <input
            type="text"
            placeholder="Description"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
          />
        </div>
        <button
          type="submit"
          disabled={createMutation.isPending}
          className="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
        >
          {createMutation.isPending ? "Creating..." : "Create Project"}
        </button>
      </form>

      {projectsQuery.isLoading ? (
        <LoadingState label="Loading projects..." />
      ) : projectsQuery.isError ? (
        <ErrorState message={projectsQuery.error.message} />
      ) : (projectsQuery.data?.length ?? 0) === 0 ? (
        <EmptyState
          title="No projects yet"
          description="Create a project above to register services and incidents."
        />
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {projectsQuery.data!.map((proj) => (
            <div key={proj.id} className="rounded-xl border border-slate-800 bg-slate-900 p-5">
              <h3 className="text-base font-medium text-white">{proj.name}</h3>
              <p className="mt-1 text-xs text-slate-400">
                {proj.description || "No description provided."}
              </p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
