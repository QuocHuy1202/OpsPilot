import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { ErrorState, LoadingState } from "../components/StateViews";
import { PageHeader } from "../components/ui/PageHeader";
import { setAppLanguage } from "../i18n";
import { apiClient, type OptimizationPolicyConfig } from "../lib/api-client";
import { useAuth } from "../lib/auth-context";
import { useTheme } from "../lib/theme-context";

const STATUS_BADGE: Record<string, string> = {
  READY: "bg-emerald-500/20 text-emerald-300",
  INTERACTIVE_READY: "bg-emerald-500/20 text-emerald-300",
  AUTONOMOUS_READY: "bg-emerald-500/20 text-emerald-300",
  MCP_CONNECTED: "bg-sky-500/20 text-sky-300",
  INSTALLED: "bg-sky-500/20 text-sky-300",
  BUSY: "bg-sky-500/20 text-sky-300",
  WAITING_FOR_USER: "bg-amber-500/20 text-amber-300",
  AUTHENTICATION_REQUIRED: "bg-amber-500/20 text-amber-300",
  NOT_AUTHENTICATED: "bg-amber-500/20 text-amber-300",
  NOT_INSTALLED: "bg-slate-800 text-slate-400",
  UNSUPPORTED: "bg-slate-800 text-slate-400",
  QUOTA_EXHAUSTED: "bg-rose-500/20 text-rose-300",
  DISCONNECTED: "bg-rose-500/20 text-rose-300",
};

export function SettingsPage() {
  const { t, i18n } = useTranslation();
  const { theme, toggleTheme } = useTheme();
  const { activeWorkspaceId } = useAuth();
  const queryClient = useQueryClient();
  const [optError, setOptError] = useState<string | null>(null);

  const settingsQuery = useQuery({
    queryKey: ["policy-settings"],
    queryFn: apiClient.getPolicySettings,
  });

  const runtimesQuery = useQuery({
    queryKey: ["workspace-runtimes", activeWorkspaceId],
    queryFn: () => apiClient.listRuntimes(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
  });

  const optPolicyQuery = useQuery({
    queryKey: ["optimization-policy", activeWorkspaceId],
    queryFn: () => apiClient.getOptimizationPolicy(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
  });

  const updateOptMutation = useMutation({
    mutationFn: (nextPolicy: OptimizationPolicyConfig) =>
      apiClient.updateOptimizationPolicy(activeWorkspaceId!, nextPolicy),
    onSuccess: () => {
      setOptError(null);
      void queryClient.invalidateQueries({ queryKey: ["optimization-policy", activeWorkspaceId] });
    },
    onError: (err) => setOptError(err instanceof Error ? err.message : "Failed to update policy"),
  });

  if (settingsQuery.isLoading) {
    return <LoadingState label="Loading policy settings..." />;
  }
  if (settingsQuery.isError) {
    return <ErrorState message={settingsQuery.error.message} />;
  }

  const s = settingsQuery.data!;
  const rows = [
    { label: "Environment", value: s.app_env },
    { label: "ALLOW_SELF_APPROVAL", value: String(s.allow_self_approval) },
    { label: "REQUIRE_APPROVAL_FOR_MUTATIONS", value: String(s.require_approval_for_mutations) },
    { label: "ALLOW_PRODUCTION_MUTATIONS", value: String(s.allow_production_mutations) },
    { label: "LLM Provider", value: s.llm_provider },
    { label: "LLM Model (Dev)", value: s.llm_model || "(not configured)" },
    { label: "LLM Model (Eval)", value: s.eval_llm_model || "(not configured)" },
    { label: "LLM Credentials Configured", value: s.llm_configured ? "Yes" : "No (safe fallback)" },
    { label: "Max Tool Calls / Iterations", value: `${s.max_tool_calls} / ${s.max_iterations}` },
    {
      label: "Run Token / Cost Budget",
      value: `${s.max_run_tokens} tokens / $${s.max_run_cost_usd}`,
    },
    { label: "Langfuse Profile Enabled", value: String(s.langfuse_enabled) },
  ];

  return (
    <div className="space-y-6">
      <PageHeader title={t("settings.title")} subtitle={t("settings.subtitle")} />

      <div className="opspilot-surface rounded-xl p-4 flex flex-wrap items-center justify-between gap-4 text-xs">
        <div>
          <div className="text-sm font-semibold text-[var(--text-primary)]">
            {t("settings.general")}
          </div>
          <div className="text-[var(--text-secondary)]">
            {t("topbar.language")} &amp;{" "}
            {theme === "dark" ? t("topbar.themeDark") : t("topbar.themeLight")}
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setAppLanguage("vi")}
            className={`rounded-lg px-3 py-1.5 font-medium ${
              i18n.language.startsWith("vi")
                ? "bg-[var(--accent-primary)] text-white"
                : "border border-[var(--border-subtle)] text-[var(--text-secondary)]"
            }`}
          >
            Tiếng Việt
          </button>
          <button
            type="button"
            onClick={() => setAppLanguage("en")}
            className={`rounded-lg px-3 py-1.5 font-medium ${
              i18n.language.startsWith("en")
                ? "bg-[var(--accent-primary)] text-white"
                : "border border-[var(--border-subtle)] text-[var(--text-secondary)]"
            }`}
          >
            English
          </button>
          <button
            type="button"
            onClick={toggleTheme}
            className="rounded-lg border border-[var(--border-subtle)] px-3 py-1.5 font-medium text-[var(--text-primary)]"
          >
            {theme === "dark" ? t("topbar.themeLight") : t("topbar.themeDark")}
          </button>
        </div>
      </div>

      <div className="space-y-3">
        <h2 className="text-sm font-semibold">AI Agent Runtimes</h2>
        {runtimesQuery.isLoading ? (
          <LoadingState label="Probing AI runtimes..." />
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
            {(runtimesQuery.data ?? []).map((rt) => (
              <div
                key={rt.mode}
                className="opspilot-card rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-2"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-sm">{rt.display_name}</span>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                      STATUS_BADGE[rt.status] ?? "bg-slate-800 text-slate-300"
                    }`}
                  >
                    {rt.status}
                  </span>
                </div>
                <div className="text-slate-400 font-mono">
                  mode={rt.mode} | autonomous={String(rt.autonomous_supported)} | active=
                  {rt.active_tasks} | pending={rt.pending_tasks}
                </div>
                {rt.selected_model && (
                  <div className="text-slate-300">Model: {rt.selected_model}</div>
                )}
                {rt.error_message && <div className="text-amber-300">{rt.error_message}</div>}
                {rt.setup_instructions && (
                  <div className="text-slate-400">{rt.setup_instructions}</div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="space-y-2">
        <h2 className="text-sm font-semibold">Multi-Agent Optimization Policy (Phase 12)</h2>
        {optError && (
          <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-2 text-xs text-rose-200">
            {optError}
          </div>
        )}
        {optPolicyQuery.data && (
          <div className="opspilot-card rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-3 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="text-slate-400">Policy Mode:</span>
                {(["baseline", "optimized", "experimental"] as const).map((m) => (
                  <button
                    key={m}
                    type="button"
                    disabled={updateOptMutation.isPending}
                    onClick={() =>
                      updateOptMutation.mutate({
                        ...optPolicyQuery.data!,
                        mode: m,
                        adaptive_routing_enabled: m !== "baseline",
                        task_deduplication_enabled: m !== "baseline",
                        evidence_caching_enabled: m !== "baseline",
                        context_compression_enabled: m !== "baseline",
                        early_stopping_enabled: m !== "baseline",
                      })
                    }
                    className={`rounded-md px-2.5 py-1 font-medium ${
                      optPolicyQuery.data!.mode === m
                        ? "bg-emerald-500 text-slate-950"
                        : "bg-slate-800 text-slate-300"
                    }`}
                  >
                    {m}
                  </button>
                ))}
              </div>
              <span className="rounded bg-emerald-500/15 px-2 py-0.5 text-[10px] text-emerald-300">
                Safety Controls Locked: {String(optPolicyQuery.data.safety_controls_locked)}
              </span>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 text-[11px] text-slate-300">
              <div>Routing: {String(optPolicyQuery.data.adaptive_routing_enabled)}</div>
              <div>Dedup: {String(optPolicyQuery.data.task_deduplication_enabled)}</div>
              <div>Cache: {String(optPolicyQuery.data.evidence_caching_enabled)}</div>
              <div>Compress: {String(optPolicyQuery.data.context_compression_enabled)}</div>
              <div>Early Stop: {String(optPolicyQuery.data.early_stopping_enabled)}</div>
            </div>
          </div>
        )}
      </div>

      <div className="space-y-2">
        <h2 className="text-sm font-semibold">Security & Budget Guardrails</h2>
        <div className="opspilot-card rounded-xl border border-slate-800 bg-slate-900 divide-y divide-slate-800">
          {rows.map((row) => (
            <div key={row.label} className="flex items-center justify-between px-5 py-3 text-sm">
              <span className="text-slate-400">{row.label}</span>
              <span className="font-mono text-xs text-slate-200">{row.value}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
