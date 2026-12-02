import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { EmptyState, ErrorState, LoadingState } from "../components/StateViews";
import { PageHeader } from "../components/ui/PageHeader";
import { apiClient, ApiClientError } from "../lib/api-client";
import { useAuth } from "../lib/auth-context";

export function IncidentsPage() {
  const { t } = useTranslation();
  const { activeWorkspaceId } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [projectId, setProjectId] = useState("");
  const [severity, setSeverity] = useState<"low" | "medium" | "high" | "critical">("medium");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [formError, setFormError] = useState<string | null>(null);

  const projectsQuery = useQuery({
    queryKey: ["projects", activeWorkspaceId],
    queryFn: () => apiClient.listProjects(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
  });

  const incidentsQuery = useQuery({
    queryKey: ["incidents", activeWorkspaceId],
    queryFn: () => apiClient.listIncidents(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      apiClient.createIncident(activeWorkspaceId!, {
        project_id: projectId || projectsQuery.data?.[0]?.id || "",
        severity,
        title,
        description,
      }),
    onSuccess: () => {
      setTitle("");
      setDescription("");
      setFormError(null);
      void queryClient.invalidateQueries({ queryKey: ["incidents", activeWorkspaceId] });
      void queryClient.invalidateQueries({ queryKey: ["workspace-summary", activeWorkspaceId] });
    },
    onError: (err) => {
      setFormError(err instanceof ApiClientError ? `${err.code}: ${err.message}` : err.message);
    },
  });

  const investigateMutation = useMutation({
    mutationFn: (incidentId: string) =>
      apiClient.startInvestigation(activeWorkspaceId!, incidentId, {
        execution_mode: "deterministic_test",
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["investigations", activeWorkspaceId] });
      navigate("/investigations");
    },
    onError: (err) => {
      setFormError(err instanceof ApiClientError ? `${err.code}: ${err.message}` : err.message);
    },
  });

  if (!activeWorkspaceId) {
    return (
      <EmptyState
        title="No workspace selected"
        description="Select a workspace to view and create incidents."
      />
    );
  }

  const projects = projectsQuery.data ?? [];

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    createMutation.mutate();
  };

  return (
    <div className="space-y-6">
      <PageHeader title={t("incidents.title")} subtitle={t("incidents.subtitle")} />

      {projects.length > 0 && (
        <form
          onSubmit={handleSubmit}
          className="rounded-xl border border-slate-800 bg-slate-900 p-5 space-y-3"
        >
          <h2 className="text-sm font-medium text-slate-200">Create Manual Incident</h2>
          {formError && <ErrorState message={formError} />}
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <select
              value={projectId || projects[0].id}
              onChange={(e) => setProjectId(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            >
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
            <select
              value={severity}
              onChange={(e) =>
                setSeverity(e.target.value as "low" | "medium" | "high" | "critical")
              }
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            >
              <option value="low">low</option>
              <option value="medium">medium</option>
              <option value="high">high</option>
              <option value="critical">critical</option>
            </select>
            <input
              type="text"
              required
              placeholder="Incident title"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            />
          </div>
          <textarea
            rows={2}
            placeholder="Observed symptoms..."
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
          />
          <button
            type="submit"
            disabled={createMutation.isPending}
            className="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
          >
            {createMutation.isPending ? "Creating..." : "Create Incident"}
          </button>
        </form>
      )}

      {incidentsQuery.isLoading ? (
        <LoadingState label="Loading incidents..." />
      ) : incidentsQuery.isError ? (
        <ErrorState message={incidentsQuery.error.message} />
      ) : (incidentsQuery.data?.length ?? 0) === 0 ? (
        <EmptyState
          title="No incidents in this workspace"
          description="Create a manual incident above or wait for alert ingestion."
        />
      ) : (
        <div className="space-y-3">
          {incidentsQuery.data!.map((inc) => (
            <div
              key={inc.id}
              className="rounded-xl border border-slate-800 bg-slate-900 p-4 flex items-center justify-between gap-4"
            >
              <div>
                <h3 className="text-sm font-medium text-white">{inc.title}</h3>
                <p className="mt-1 text-xs text-slate-400">{inc.description || "No details"}</p>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <span className="rounded-full bg-slate-800 px-2.5 py-0.5 text-xs text-slate-300">
                  {inc.severity}
                </span>
                <span className="rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-xs text-emerald-300">
                  {inc.status}
                </span>
                <button
                  type="button"
                  disabled={investigateMutation.isPending}
                  onClick={() => investigateMutation.mutate(inc.id)}
                  className="rounded-lg bg-emerald-600 px-3 py-1 text-xs font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
                >
                  Investigate
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
