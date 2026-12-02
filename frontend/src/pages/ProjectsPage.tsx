import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FolderGit2, Plug, RefreshCw, ShieldCheck, Unplug } from "lucide-react";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import {
  FriendlyEmptyState,
  FriendlyErrorState,
  LoadingSkeleton,
} from "../components/ui/DataState";
import { PageHeader } from "../components/ui/PageHeader";
import { StatusBadge } from "../components/ui/StatusBadge";
import { apiClient, ApiClientError } from "../lib/api-client";
import { useAuth } from "../lib/auth-context";

export function ProjectsPage() {
  const { t } = useTranslation();
  const { activeWorkspaceId } = useAuth();
  const queryClient = useQueryClient();

  const [name, setName] = useState("FlowForgeCloud");
  const [rootPath, setRootPath] = useState("D:\\FlowForgeCloud");
  const [consentGranted, setConsentGranted] = useState(true);
  const [formError, setFormError] = useState<string | null>(null);
  const [testResult, setTestResult] = useState<string | null>(null);

  const extProjectsQuery = useQuery({
    queryKey: ["external-projects", activeWorkspaceId],
    queryFn: () => apiClient.listExternalProjects(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
    refetchInterval: 15000,
  });

  const connectorQuery = useQuery({
    queryKey: ["project-connector-status", activeWorkspaceId],
    queryFn: () => apiClient.getConnectorStatus(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
    refetchInterval: 15000,
  });

  const registerMut = useMutation({
    mutationFn: () =>
      apiClient.registerExternalProject(activeWorkspaceId!, {
        name,
        connection_type: "local_directory",
        root_path: rootPath,
        read_only: true,
        consent_granted: consentGranted,
      }),
    onSuccess: () => {
      setFormError(null);
      void queryClient.invalidateQueries({ queryKey: ["external-projects", activeWorkspaceId] });
    },
    onError: (err) => {
      setFormError(err instanceof ApiClientError ? `${err.code}: ${err.message}` : err.message);
    },
  });

  const testMut = useMutation({
    mutationFn: (projectId: string) => apiClient.testExternalProject(activeWorkspaceId!, projectId),
    onSuccess: (res) => {
      setTestResult(
        `Project: ${String(res.project_status)} | Host Connector: ${String(res.connector_status)}`,
      );
    },
  });

  const disconnectMut = useMutation({
    mutationFn: (projectId: string) =>
      apiClient.disconnectExternalProject(activeWorkspaceId!, projectId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["external-projects", activeWorkspaceId] });
    },
  });

  if (!activeWorkspaceId) {
    return <LoadingSkeleton rows={3} />;
  }

  const connectors = connectorQuery.data ?? [];
  const activeConnector = connectors[0];

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    registerMut.mutate();
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title={t("nav.projects")}
        subtitle="Connect local Windows project directories (read-only) for Multi-Agent code & architecture analysis."
      />

      {/* Host Connector Status */}
      <div className="opspilot-surface rounded-xl p-4 flex flex-wrap items-center justify-between gap-3 text-xs">
        <div className="flex items-center gap-3">
          <Plug className="h-5 w-5 text-[var(--accent-primary)]" />
          <div>
            <div className="font-semibold text-[var(--text-primary)]">
              Windows Local Project Connector
            </div>
            <div className="text-[var(--text-secondary)]">
              {activeConnector
                ? `Holder: ${activeConnector.holder_id} · Allowed roots: ${activeConnector.allowed_roots.join(", ")}`
                : "Run .\\scripts\\start-project-connector.ps1 -AllowDir D:\\YourProject on Windows host."}
            </div>
          </div>
        </div>
        <StatusBadge status={activeConnector ? activeConnector.status : "DISCONNECTED"} />
      </div>

      {/* Connect Project Form */}
      <form onSubmit={handleSubmit} className="opspilot-surface rounded-xl p-5 space-y-4 text-xs">
        <div className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
          <FolderGit2 className="h-4 w-4 text-[var(--accent-primary)]" />
          Connect Local Project
        </div>

        {formError && <FriendlyErrorState message={formError} />}
        {testResult && (
          <div className="rounded-lg bg-[var(--accent-soft)] px-3 py-2 text-[var(--accent-primary)]">
            {testResult}
          </div>
        )}

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <input
            type="text"
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Project Name (e.g. FlowForgeCloud)"
            className="opspilot-input rounded-lg px-3 py-2"
          />
          <input
            type="text"
            required
            value={rootPath}
            onChange={(e) => setRootPath(e.target.value)}
            placeholder="Windows Directory Path (e.g. D:\FlowForgeCloud)"
            className="opspilot-input rounded-lg px-3 py-2"
          />
        </div>

        <label className="flex items-start gap-2 text-[var(--text-secondary)] cursor-pointer">
          <input
            type="checkbox"
            checked={consentGranted}
            onChange={(e) => setConsentGranted(e.target.checked)}
            className="mt-0.5"
          />
          <span>
            <ShieldCheck className="inline h-3.5 w-3.5 text-emerald-500 mr-1" />
            Authorize <strong>read-only</strong> directory access (.env, keys, and secrets are
            excluded/redacted) and allow selected code excerpts to be processed by the configured AI
            runtime.
          </span>
        </label>

        <button
          type="submit"
          disabled={registerMut.isPending}
          className="rounded-lg bg-[var(--accent-primary)] px-4 py-2 font-medium text-white hover:bg-[var(--accent-hover)] disabled:opacity-50"
        >
          {registerMut.isPending ? "Connecting..." : "Connect Project"}
        </button>
      </form>

      {/* Registered External Projects */}
      {extProjectsQuery.isLoading ? (
        <LoadingSkeleton rows={3} />
      ) : (extProjectsQuery.data ?? []).length === 0 ? (
        <FriendlyEmptyState description="No external local projects connected yet." />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {(extProjectsQuery.data ?? []).map((p) => (
            <div key={p.id} className="opspilot-surface rounded-xl p-4 space-y-3 text-xs">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="text-sm font-semibold text-[var(--text-primary)]">{p.name}</div>
                  <div className="text-[11px] text-[var(--text-muted)] break-all">
                    {p.root_path}
                  </div>
                </div>
                <StatusBadge status={p.status} />
              </div>

              <div className="flex flex-wrap gap-1.5">
                {(p.detected_stack.languages ?? []).map((lang) => (
                  <span
                    key={lang}
                    className="rounded bg-[var(--bg-elevated)] border border-[var(--border-subtle)] px-2 py-0.5 text-[11px]"
                  >
                    {lang}
                  </span>
                ))}
                {(p.detected_stack.frameworks ?? []).map((fw) => (
                  <span
                    key={fw}
                    className="rounded bg-[var(--accent-soft)] text-[var(--accent-primary)] px-2 py-0.5 text-[11px]"
                  >
                    {fw}
                  </span>
                ))}
                {typeof p.detected_stack.file_count_indexed === "number" && (
                  <span className="text-[11px] text-[var(--text-muted)]">
                    · {p.detected_stack.file_count_indexed} files indexed
                  </span>
                )}
              </div>

              <div className="flex flex-wrap gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => testMut.mutate(p.id)}
                  className="inline-flex items-center gap-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-1.5 font-medium"
                >
                  <RefreshCw className="h-3 w-3" /> Test Connection
                </button>
                {p.status !== "REVOKED" && (
                  <button
                    type="button"
                    onClick={() => disconnectMut.mutate(p.id)}
                    className="inline-flex items-center gap-1 rounded-lg bg-rose-500/15 px-3 py-1.5 font-medium text-rose-500"
                  >
                    <Unplug className="h-3 w-3" /> Disconnect
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
